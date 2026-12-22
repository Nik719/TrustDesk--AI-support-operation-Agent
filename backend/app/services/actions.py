"""Request, approve and execute an action. Three separate steps, and only a person starts them.

The database decides every race: unique indexes stop duplicate requests, a row lock stops a
second execution, and triggers refuse an execution without a matching approval.
"""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi.exceptions import RequestValidationError
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import (
    AgentRun,
    Approval,
    ReplacementOrder,
    Ticket,
    ToolAction,
    ToolCatalogEntry,
    User,
)
from app.services.tool_gate import gate
from app.services.triage import clean_reason, latest_triage, load_ticket, ticket_facts


class ReplacementPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    order_id: str = Field(min_length=1, max_length=64)
    sku: str = Field(min_length=1, max_length=64)
    reason: Annotated[str, AfterValidator(clean_reason)] = Field(max_length=500)
    # Printable characters only, so the key can go into headers and logs.
    idempotency_key: str = Field(min_length=8, max_length=255, pattern=r"^[!-~]+$")


def not_allowed(reason_code: str, detail: str) -> ApiError:
    return ApiError(422, "TOOL_NOT_ALLOWED", detail, extra={"reason_code": reason_code})


def payload_hash(payload: dict[str, Any]) -> str:
    # One fixed form, so the same content always gives the same hash.
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def parse_payload(payload: dict[str, Any]) -> ReplacementPayload:
    try:
        return ReplacementPayload.model_validate(payload)
    except ValidationError as exc:
        errors = [e | {"loc": ("body", "payload", *e["loc"])} for e in exc.errors()]
        raise RequestValidationError(errors) from exc


def find_replay(
    session: Session, key: str, ticket_id: str, tool_name: str, digest: str
) -> ToolAction | None:
    """The same key with the same content is a repeat. With other content it is a mistake."""
    action = session.scalar(select(ToolAction).where(ToolAction.idempotency_key == key))
    if action is None:
        return None
    if (action.ticket_id, action.tool_name, action.payload_hash) != (ticket_id, tool_name, digest):
        raise ApiError(
            409, "IDEMPOTENCY_CONFLICT", "This idempotency key was used for a different request."
        )
    return action


def check_allowed(
    session: Session, ticket: Ticket, tool: ToolCatalogEntry, payload: ReplacementPayload
) -> None:
    """The browser can send anything, so nothing from the draft is trusted here."""
    if ticket.order is None or ticket.order_id != payload.order_id:
        raise not_allowed("order_not_on_ticket", "This order doesn't belong to the ticket.")
    if payload.sku not in {item.sku for item in ticket.order.items}:
        raise not_allowed("item_not_in_order", "This item isn't part of the order.")
    triage = latest_triage(session, ticket.ticket_id)
    if triage is None:
        raise ApiError(409, "TRIAGE_REQUIRED", "Run triage before you request an action.")
    code = gate(
        tool,
        category=triage.category,
        escalated=triage.should_escalate,
        facts=ticket_facts(ticket),
    )
    if code:
        raise not_allowed(code, "The policy checks don't allow this action for this ticket.")


def request_action(
    session: Session,
    user: User,
    *,
    ticket_id: str,
    tool_name: str,
    raw_payload: dict[str, Any],
    source_run_id: uuid.UUID | None,
) -> tuple[ToolAction, bool]:
    """Return the action, and whether it already existed."""
    tool = session.get(ToolCatalogEntry, tool_name)
    if tool is None:
        raise not_allowed("unknown_tool", "This action doesn't exist.")
    if not tool.is_executable:
        raise not_allowed("not_executable", "TrustDesk can't run this action.")
    payload = parse_payload(raw_payload)
    content = payload.model_dump(exclude={"idempotency_key"})
    key, digest = payload.idempotency_key, payload_hash(content)
    ticket = load_ticket(session, ticket_id)

    if replay := find_replay(session, key, ticket_id, tool_name, digest):
        return replay, True
    check_allowed(session, ticket, tool, payload)
    if source_run_id:
        run = session.get(AgentRun, source_run_id)
        if run is None or run.ticket_id != ticket_id:
            raise not_allowed("unknown_run", "This AI run doesn't belong to the ticket.")

    # Don't check first and insert afterwards: another request fits in between.
    # Insert, and let the two unique indexes decide who was first.
    action_id = session.scalar(
        insert(ToolAction)
        .values(
            ticket_id=ticket_id,
            tool_name=tool_name,
            payload=content,
            payload_hash=digest,
            risk_level=tool.risk_level,
            requires_human_approval=tool.requires_human_approval,
            status="approval_required" if tool.requires_human_approval else "requested",
            idempotency_key=key,
            business_key=f"{tool_name}:{payload.order_id}:{payload.sku}",
            requested_by=user.user_id,
            source_run_id=source_run_id,
        )
        .on_conflict_do_nothing()
        .returning(ToolAction.action_id)
    )
    if action_id is None:
        if replay := find_replay(session, key, ticket_id, tool_name, digest):
            return replay, True
        raise ApiError(
            409, "DUPLICATE_ACTION", "This item already has an open or finished request."
        )
    session.commit()
    return session.get_one(ToolAction, action_id), False


def lock_action(session: Session, action_id: uuid.UUID) -> ToolAction:
    action = session.scalar(
        select(ToolAction)
        .where(ToolAction.action_id == action_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if action is None:
        raise ApiError(404, "NOT_FOUND", "This action doesn't exist.")
    return action


def decide_action(
    session: Session, user: User, action_id: uuid.UUID, *, approve: bool, reason: str
) -> ToolAction:
    action = lock_action(session, action_id)
    if action.status != "approval_required":
        raise ApiError(409, "ACTION_FINAL", f"This action is already {action.status}.")
    if action.requested_by == user.user_id:
        raise ApiError(403, "SELF_APPROVAL", "Someone else must review an action you requested.")
    decision = "approved" if approve else "rejected"
    action.approval = Approval(
        reviewer_id=user.user_id,
        decision=decision,
        reason=reason,
        payload_hash=action.payload_hash,  # what exactly was approved
    )
    session.flush()
    action.status = decision
    session.commit()
    return action


def create_replacement(session: Session, action: ToolAction) -> dict[str, Any]:
    """The mock order system. It is a table here, so it shares the action's transaction."""
    replacement_id = f"rpl_{action.action_id.hex[:12]}"
    session.add(
        ReplacementOrder(
            replacement_id=replacement_id,
            action_id=action.action_id,
            order_id=action.payload["order_id"],
            sku=action.payload["sku"],
        )
    )
    session.flush()
    return {"replacement_id": replacement_id}


def execute_action(session: Session, user: User, action_id: uuid.UUID) -> tuple[ToolAction, bool]:
    """Return the action, and whether it had already run."""
    action = lock_action(session, action_id)  # a second caller waits here, then sees "executed"
    if action.status == "executed":
        return action, True
    if action.status == "approval_required":
        raise ApiError(
            409, "APPROVAL_REQUIRED", "This action needs a manager's approval before it can run."
        )
    if action.status != "approved":
        raise ApiError(409, "ACTION_FINAL", f"This action is already {action.status}.")
    try:
        result = create_replacement(session, action)
        action.result = result | {"executed_by": user.user_id}
        action.status, action.executed_at = "executed", datetime.now(UTC)
        session.commit()
    except SQLAlchemyError as exc:
        # Everything is undone together, so the action is still approved and can be tried again.
        session.rollback()
        raise ApiError(
            500, "TOOL_EXECUTION_FAILED", "The action failed and nothing was changed. Try again."
        ) from exc
    return action, False


def ticket_actions(session: Session, ticket_id: str) -> list[ToolAction]:
    query = select(ToolAction).where(ToolAction.ticket_id == ticket_id)
    return list(session.scalars(query.order_by(ToolAction.created_at.desc())))
