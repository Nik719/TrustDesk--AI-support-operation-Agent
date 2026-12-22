"""One triage run: read, check, retrieve, call the model, apply the rules, save.

The model proposes a classification. The rules after it can only make the result more careful.
"""

import html
import json
import logging
import secrets
import time
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.errors import ApiError
from app.llm.base import LLMClient, LLMError, generate_with_retry
from app.models import AgentRun, Order, Ticket, TriageResult
from app.services.guardrails import is_safety_issue, scan_input
from app.services.policy import PolicyFacts, policy_facts
from app.services.retrieval import RetrievedDocument, search_documents

log = logging.getLogger("trustdesk")
PROMPT_VERSION = "triage-v1"
SYSTEM_PROMPT = (Path(__file__).parents[1] / "prompts" / "triage_v1.md").read_text("utf-8")
MAX_REASON_LENGTH = 500
AI_ERRORS = {
    "AI_TIMEOUT": (504, "The AI model took too long. Try again."),
    "AI_RATE_LIMITED": (503, "The AI model's usage limit is reached. Try again later."),
    "AI_PROVIDER_ERROR": (502, "The AI model isn't available. Try again later."),
    "AI_INVALID_OUTPUT": (502, "The AI model gave an unusable answer. Try again."),
}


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


def build_prompt(
    ticket: Ticket, facts: PolicyFacts | None, documents: list[RetrievedDocument]
) -> str:
    known: dict[str, Any] = {
        "customer_tier": ticket.customer.tier,
        "customer_verified": ticket.customer.verified,
        "order": None,
        "policy_facts": asdict(facts) if facts else None,
    }
    if order := ticket.order:
        known["order"] = {
            "status": order.status,
            "payment_status": order.payment_status,
            "placed_at": order.placed_at,
            "delivered_at": order.delivered_at,
            "items": [{"name": item.name, "category": item.category} for item in order.items],
        }
    policies = "\n".join(
        f'<policy doc_id="{document.doc_id}">\n{document.content}\n</policy>'
        for document in documents
    )
    # Escaping stops a customer from closing the ticket tag and writing outside it.
    message = html.escape(f"Subject: {ticket.subject}\n\n{ticket.body}", quote=False)
    return (
        f"<facts>\n{json.dumps(known, default=str)}\n</facts>\n"
        f"{policies or '<policy>No matching policy was found.</policy>'}\n"
        f'<ticket untrusted="true">\n{message}\n</ticket>\n'
        "Classify the ticket."
    )


def apply_rules(
    output: TriageOutput, *, safety_issue: bool, input_flags: list[str], verified: bool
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
    rule("input_flagged", bool(input_flags), should_escalate=True)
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


def ticket_facts(ticket: Ticket) -> PolicyFacts | None:
    if ticket.order is None:
        return None
    return policy_facts(ticket.created_at, ticket.order, ticket.customer.tier)


def latest_triage(session: Session, ticket_id: str) -> TriageResult | None:
    return session.scalar(
        select(TriageResult)
        .where(TriageResult.ticket_id == ticket_id)
        .order_by(TriageResult.created_at.desc(), TriageResult.triage_id)
        .limit(1)
    )


def run_triage(session: Session, llm: LLMClient, ticket_id: str, user_id: str) -> TriageResult:
    started = time.perf_counter()
    ticket = load_ticket(session, ticket_id)
    text = f"{ticket.subject} {ticket.body}"
    input_flags, safety_issue = scan_input(text), is_safety_issue(text)
    facts = ticket_facts(ticket)
    documents = search_documents(session, text)
    marker = f"ref-{secrets.token_hex(8)}"
    system, user = SYSTEM_PROMPT.replace("{marker}", marker), build_prompt(ticket, facts, documents)

    run = AgentRun(
        ticket_id=ticket_id,
        run_type="triage",
        status="running",
        retrieved_doc_ids=[document.doc_id for document in documents],
        guardrail_results={"input_flags": input_flags, "output_flags": [], "passed": False},
        model_provider=llm.provider,
        model_name=llm.model,
        prompt_version=PROMPT_VERSION,
        requested_by=user_id,
    )
    session.add(run)
    # Commit gives the database connection back to the pool. The model call can take many
    # seconds, and a handful of waiting calls would otherwise use up every connection.
    session.commit()

    def finish(status: str, error_code: str | None = None) -> None:
        run.status, run.error_code = status, error_code
        run.latency_ms = round((time.perf_counter() - started) * 1000)
        run.completed_at = func.now()

    try:
        answer = generate_with_retry(llm, system=system, user=user, schema=TriageOutput)
        output, output_flags = answer.value, []
        if marker in output.reason_summary:
            output_flags = ["prompt_leak"]
            output.reason_summary = "The model's explanation was removed by a safety check."
        result, overrides = apply_rules(
            output,
            safety_issue=safety_issue,
            input_flags=input_flags,
            verified=ticket.customer.verified,
        )
        if output_flags:
            result.should_escalate = True
            overrides.append("prompt_leak")

        # Someone may have changed the status during the model call, so read it again under a
        # lock. Lock before the insert: the insert's foreign key takes a weaker lock on the same
        # row, and two runs that both hold it and then ask for this one would deadlock.
        session.refresh(ticket, ["status"], with_for_update=True)
        triage = TriageResult(
            ticket_id=ticket_id,
            run_id=run.run_id,
            rule_overrides=overrides,
            **result.model_dump(exclude={"contains_suspicious_instructions"}),
        )
        session.add(triage)
        run.input_tokens, run.output_tokens = answer.input_tokens, answer.output_tokens
        run.guardrail_results = {
            "input_flags": input_flags,
            "output_flags": output_flags,
            "model_suspicious": output.contains_suspicious_instructions,
            "passed": not (input_flags or output_flags or output.contains_suspicious_instructions),
        }
        finish("escalated" if result.should_escalate else "completed")
        if result.should_escalate and ticket.status != "resolved":
            ticket.status = "escalated"
        elif ticket.status == "open":
            ticket.status = "triaged"  # an escalated ticket stays escalated
        session.commit()
    except Exception as exc:
        session.rollback()
        code = exc.code if isinstance(exc, LLMError) else "INTERNAL_ERROR"
        finish("failed", code)
        session.commit()
        log.warning("run.failed", extra={"run_id": str(run.run_id), "error_code": code})
        if isinstance(exc, LLMError):
            status, detail = AI_ERRORS[exc.code]
            raise ApiError(status, exc.code, detail) from exc
        raise
    return triage
