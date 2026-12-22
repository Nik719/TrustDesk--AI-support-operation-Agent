"""One triage run: read, check, retrieve, call the model, apply the rules, save.

The model proposes a classification. The rules after it can only make the result more careful.
"""

import logging
import uuid
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.errors import ApiError
from app.llm.base import LLMClient, LLMError, LLMResult, generate_with_retry
from app.models import AgentRun, Order, Ticket, TriageResult
from app.services.guardrails import is_safety_issue, scan_input
from app.services.policy import PolicyFacts, policy_facts
from app.services.prompting import build_prompt, read_prompt, with_marker
from app.services.retrieval import search_documents
from app.services.runs import recorded_run

log = logging.getLogger("trustdesk")
PROMPT_VERSION = "triage-v1"
SYSTEM_PROMPT = read_prompt("triage_v1")
MAX_REASON_LENGTH = 500


def clean_reason(value: str) -> str:
    value = value.replace("\x00", "").strip()
    if not value:
        raise ValueError("must not be empty")
    return value[:MAX_REASON_LENGTH]


class TriageOutput(BaseModel):
    """No optional fields or defaults, because Groq's strict mode doesn't accept them."""

    model_config = ConfigDict(extra="forbid")

    category: Literal["shipping", "refund", "warranty", "billing", "account_security", "general"]
    priority: Literal["low", "medium", "high", "urgent"]
    sentiment: Literal["neutral", "frustrated", "worried", "positive"]
    should_escalate: bool
    contains_suspicious_instructions: bool
    reason_summary: Annotated[str, AfterValidator(clean_reason)]


RULES_ONLY = TriageOutput(
    category="general",
    priority="medium",
    sentiment="neutral",
    should_escalate=True,
    contains_suspicious_instructions=False,
    reason_summary="The AI model wasn't available. Fixed rules sent this ticket to a person.",
)


def apply_rules(
    output: TriageOutput,
    *,
    safety_issue: bool,
    input_flags: list[str],
    output_flags: list[str],
    verified: bool,
) -> tuple[TriageOutput, list[str]]:
    """Return the final result and the names of the rules that changed it."""
    result = output.model_copy()
    fired: list[str] = []

    def rule(name: str, applies: bool, **changes: Any) -> None:
        if applies and any(getattr(result, key) != value for key, value in changes.items()):
            for key, value in changes.items():
                setattr(result, key, value)
            fired.append(name)

    rule("safety_issue", safety_issue, category="warranty", priority="urgent", should_escalate=True)
    # A request for internal instructions or keys is a security matter, however mild it sounds.
    rule(
        "secret_request",
        "secret_request" in input_flags and not safety_issue,
        category="account_security",
        priority="urgent" if result.priority == "urgent" else "high",
        should_escalate=True,
    )
    rule("input_flagged", bool(input_flags), should_escalate=True)
    rule("prompt_leak", bool(output_flags), should_escalate=True)
    rule("model_suspicious", output.contains_suspicious_instructions, should_escalate=True)
    rule(
        "unverified_customer",
        result.category == "account_security" and not verified,
        should_escalate=True,
    )
    rule(
        "billing_priority",
        result.category == "billing" and result.priority in {"low", "medium"},
        priority="high",
    )
    return result, fired


def load_ticket(session: Session, ticket_id: str) -> Ticket:
    ticket = session.scalar(
        select(Ticket)
        .where(Ticket.ticket_id == ticket_id)
        .options(joinedload(Ticket.customer), joinedload(Ticket.order).selectinload(Order.items))
    )
    if ticket is None:
        raise ApiError(404, "NOT_FOUND", "This ticket doesn't exist.")
    return ticket


def lock_status(session: Session, ticket: Ticket) -> None:
    """Read the status again under a lock. It may have changed during the model call."""
    session.refresh(ticket, ["status"], with_for_update=True)


def ticket_facts(ticket: Ticket) -> PolicyFacts | None:
    if ticket.order is None:
        return None
    return policy_facts(ticket.created_at, ticket.order, ticket.customer.tier)


def latest_triage(session: Session, ticket_id: str) -> TriageResult | None:
    return session.scalar(
        select(TriageResult)
        .join(AgentRun, AgentRun.run_id == TriageResult.run_id)
        .where(TriageResult.ticket_id == ticket_id, AgentRun.eval_run_id.is_(None))
        .order_by(TriageResult.created_at.desc(), TriageResult.triage_id)
        .limit(1)
    )


def run_triage(
    session: Session,
    llm: LLMClient,
    ticket_id: str,
    user_id: str | None,
    *,
    eval_run_id: uuid.UUID | None = None,
) -> TriageResult:
    """With eval_run_id the result is only measured, and the ticket keeps its status."""
    ticket = load_ticket(session, ticket_id)
    text = f"{ticket.subject} {ticket.body}"
    input_flags = scan_input(text)
    documents = search_documents(session, text)
    system, marker = with_marker(SYSTEM_PROMPT)
    user = build_prompt(ticket, ticket_facts(ticket), documents, task="Classify the ticket.")

    with recorded_run(
        session,
        input_flags=input_flags,
        ticket_id=ticket_id,
        run_type="triage",
        retrieved_doc_ids=[document.doc_id for document in documents],
        model_provider=llm.provider,
        model_name=llm.model,
        prompt_version=PROMPT_VERSION,
        requested_by=user_id,
        eval_run_id=eval_run_id,
    ) as (run, finish):
        try:
            answer = generate_with_retry(llm, system=system, user=user, schema=TriageOutput)
        except LLMError as error:
            if not (input_flags or is_safety_issue(text)):
                raise
            # The rules already know that a person must see this ticket. Don't lose that
            # because the model is down. The run keeps the error, so the failure stays visible.
            answer = LLMResult(RULES_ONLY.model_copy())
            run.error_code = error.code
            extra = {"run_id": str(run.run_id), "error_code": error.code, "reason": str(error)}
            log.warning("triage.rules_only", extra=extra)
        output, output_flags = answer.value, []
        if marker in output.reason_summary:
            output_flags = ["prompt_leak"]
            output.reason_summary = "The model's explanation was removed by a safety check."
        result, overrides = apply_rules(
            output,
            safety_issue=is_safety_issue(text),
            input_flags=input_flags,
            output_flags=output_flags,
            verified=ticket.customer.verified,
        )
        if run.error_code:
            overrides = ["rules_only", *overrides]
        # Lock before the insert. The insert's foreign key takes a weaker lock on the same
        # row, and two runs that both hold it and then ask for this one would deadlock.
        lock_status(session, ticket)
        triage = TriageResult(
            ticket_id=ticket_id,
            run_id=run.run_id,
            rule_overrides=overrides,
            **result.model_dump(exclude={"contains_suspicious_instructions"}),
        )
        session.add(triage)
        suspicious = output.contains_suspicious_instructions
        run.input_tokens, run.output_tokens = answer.input_tokens, answer.output_tokens
        run.guardrail_results = {
            "input_flags": input_flags,
            "output_flags": output_flags,
            "model_suspicious": suspicious,
            "passed": not (input_flags or output_flags or suspicious),
        }
        finish("escalated" if result.should_escalate else "completed")
        if eval_run_id:
            pass
        elif result.should_escalate and ticket.status != "resolved":
            ticket.status = "escalated"
        elif ticket.status == "open":
            ticket.status = "triaged"  # an escalated ticket stays escalated
        session.commit()
    return triage
