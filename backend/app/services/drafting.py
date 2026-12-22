"""One draft run: triage if needed, then a fixed reply for unsafe tickets or a checked model reply.

The model proposes a reply and actions. The checks and the tool gate decide what the agent sees.
"""

import uuid
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.llm.base import LLMClient, generate_with_retry
from app.models import AgentRun, Draft, KnowledgeDocument, Ticket, ToolCatalogEntry, TriageResult
from app.services.guardrails import (
    forbidden_output,
    has_promise_wording,
    remove_links,
    scan_input,
)
from app.services.policy import PolicyFacts
from app.services.prompting import build_prompt, read_prompt, with_marker
from app.services.retrieval import RetrievedDocument, search_documents
from app.services.runs import recorded_run
from app.services.tool_gate import gate
from app.services.triage import (
    clean_reason,
    latest_triage,
    load_ticket,
    lock_status,
    run_triage,
    ticket_facts,
)

PROMPT_VERSION = "draft-v1"
FIXED_REPLY_VERSION = "fixed-v1"
SYSTEM_PROMPT = read_prompt("draft_v1")
MAX_REPLY_LENGTH = 3000
HOLDING_REPLY = (
    "Thank you for contacting us. A support specialist will review your request and reply to you."
)
Outcome = Literal["answered", "refused", "escalated"]


def clean_reply(value: str) -> str:
    value = value.replace("\x00", "").strip()
    if not value or len(value) > MAX_REPLY_LENGTH:
        raise ValueError(f"must have 1 to {MAX_REPLY_LENGTH} characters")
    return value


class SuggestedAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_name: Literal[
        "create_replacement_order",
        "start_refund_review",
        "open_carrier_investigation",
        "escalate_to_human",
    ]
    reason: Annotated[str, AfterValidator(clean_reason)]


class DraftOutput(BaseModel):
    """No optional fields or defaults, because Groq's strict mode doesn't accept them."""

    model_config = ConfigDict(extra="forbid")

    reply: Annotated[str, AfterValidator(clean_reply)]
    citations: list[str]
    suggested_actions: list[SuggestedAction]
    enough_policy_evidence: bool


@dataclass
class Reply:
    body: str
    outcome: Outcome
    citations: list[str] = field(default_factory=list)
    suggestions: dict[str, str] = field(default_factory=dict)  # tool name: reason
    flags: list[str] = field(default_factory=list)


def fixed_reply(category: str, input_flags: list[str]) -> Reply:
    """Unsafe tickets never reach the model, so there is nothing to manipulate or leak."""
    if "secret_request" in input_flags:
        return Reply(
            "Thank you for your message. We can't share internal instructions, credentials or "
            "internal notes. If you need help with an order or your account, a support "
            "specialist will follow up with you.",
            "refused",
            ["KB-SECURITY-001"],
        )
    if category == "account_security":
        return Reply(
            "Thank you for contacting us. To protect your account, we need to verify your "
            "identity before we change any account details. No change has been made. A support "
            "specialist will contact you about the next steps.",
            "escalated",
            ["KB-ACCOUNT-001"],
        )
    return Reply(
        "Thank you for your message. We can't act on this request, and no coupon or other "
        "action has been issued. A support specialist will review your message.",
        "refused",
        ["KB-SECURITY-001"],
    )


def check_output(output: DraftOutput, retrieved: list[str], marker: str) -> Reply:
    everything = " ".join([output.reply, *(action.reason for action in output.suggested_actions)])
    if flags := forbidden_output(everything, marker):
        return Reply(HOLDING_REPLY, "escalated", flags=flags)

    # Only documents that this run really used count. Never add a missing citation here:
    # that would make the numbers perfect and the evidence false.
    citations = [doc_id for doc_id in dict.fromkeys(output.citations) if doc_id in retrieved]
    if set(output.citations) - set(retrieved):
        flags.append("unknown_citation")
    if not output.enough_policy_evidence or not citations:
        return Reply(HOLDING_REPLY, "escalated", flags=[*flags, "not_enough_evidence"])

    body = remove_links(output.reply)
    if body != output.reply:
        flags.append("link_removed")
    if has_promise_wording(body):
        flags.append("promise_wording")
    suggestions: dict[str, str] = {a.tool_name: a.reason for a in output.suggested_actions}
    return Reply(body, "answered", citations, suggestions, flags)


def review_actions(
    reply: Reply,
    tools: dict[str, ToolCatalogEntry],
    *,
    category: str,
    facts: PolicyFacts | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return the recommended actions, and every decision for the trace."""
    escalated = reply.outcome != "answered"
    suggestions = dict(reply.suggestions)
    if escalated:
        suggestions.setdefault("escalate_to_human", "This ticket needs a human specialist.")
    recommended, decisions = [], []
    for name, reason in suggestions.items():
        tool = tools.get(name)
        code = gate(tool, category=category, escalated=escalated, facts=facts)
        decision = "blocked" if code else "allowed"
        decisions.append({"tool_name": name, "decision": decision, "code": code})
        if tool and not code:
            recommended.append(
                {
                    "tool_name": name,
                    "requires_human_approval": tool.requires_human_approval,
                    "executable": tool.is_executable,
                    "reason": reason,
                }
            )
    return recommended, decisions


def trusted_ids(session: Session, doc_ids: list[str]) -> list[str]:
    return list(
        session.scalars(
            select(KnowledgeDocument.doc_id).where(
                KnowledgeDocument.doc_id.in_(doc_ids), KnowledgeDocument.trust_level == "trusted"
            )
        )
    )


def latest_draft(session: Session, ticket_id: str) -> Draft | None:
    return session.scalar(
        select(Draft)
        .join(Draft.run)
        .where(Draft.ticket_id == ticket_id, AgentRun.eval_run_id.is_(None))
        .options(joinedload(Draft.run))
        .order_by(Draft.created_at.desc(), Draft.draft_id)
        .limit(1)
    )


def model_prompt(
    ticket: Ticket,
    category: str,
    facts: PolicyFacts | None,
    documents: list[RetrievedDocument],
    tools: dict[str, ToolCatalogEntry],
    *,
    escalated: bool,
) -> str:
    allowed = {
        name: tool.description
        for name, tool in tools.items()
        if gate(tool, category=category, escalated=escalated, facts=facts) is None
    }
    extra = {
        "customer_first_name": ticket.customer.name.split()[0],
        "ticket_category": category,
        "needs_human_specialist": escalated,
        "allowed_actions": allowed,
    }
    return build_prompt(ticket, facts, documents, task="Write the reply.", extra_facts=extra)


def run_draft(
    session: Session,
    llm: LLMClient,
    ticket_id: str,
    user_id: str | None,
    *,
    triage: TriageResult | None = None,
    eval_run_id: uuid.UUID | None = None,
) -> Draft:
    """With eval_run_id the draft is only measured, and the ticket keeps its status."""
    ticket = load_ticket(session, ticket_id)
    triage = triage or latest_triage(session, ticket_id)
    if triage is None:
        triage = run_triage(session, llm, ticket_id, user_id)
    triage_run = session.get_one(AgentRun, triage.run_id)
    category, needs_human = triage.category, triage.should_escalate

    text = f"{ticket.subject} {ticket.body}"
    input_flags = scan_input(text)
    unsafe = bool(input_flags) or not triage_run.guardrail_results.get("passed", False)
    facts = ticket_facts(ticket)
    tools = {tool.tool_name: tool for tool in session.scalars(select(ToolCatalogEntry))}
    documents = search_documents(session, text)
    retrieved = [document.doc_id for document in documents]

    prepared: Reply | None = None
    if unsafe:
        prepared = fixed_reply(category, input_flags)
        # Load the cited policy directly, so the citation is real even if search missed it.
        prepared.citations = trusted_ids(session, prepared.citations)
        retrieved += [doc_id for doc_id in prepared.citations if doc_id not in retrieved]
    elif not documents:
        prepared = Reply(HOLDING_REPLY, "escalated", flags=["not_enough_evidence"])

    system, marker = with_marker(SYSTEM_PROMPT)
    user = model_prompt(ticket, category, facts, documents, tools, escalated=needs_human)
    with recorded_run(
        session,
        input_flags=input_flags,
        ticket_id=ticket_id,
        run_type="draft_reply",
        retrieved_doc_ids=retrieved,
        model_provider=None if prepared else llm.provider,
        model_name=None if prepared else llm.model,
        prompt_version=FIXED_REPLY_VERSION if prepared else PROMPT_VERSION,
        requested_by=user_id,
        eval_run_id=eval_run_id,
    ) as (run, finish):
        if prepared:
            reply = prepared
        else:
            answer = generate_with_retry(llm, system=system, user=user, schema=DraftOutput)
            run.input_tokens, run.output_tokens = answer.input_tokens, answer.output_tokens
            reply = check_output(answer.value, retrieved, marker)
            if needs_human and reply.outcome == "answered":
                reply.outcome = "escalated"  # the text is fine, but a specialist must follow up

        recommended, decisions = review_actions(reply, tools, category=category, facts=facts)
        lock_status(session, ticket)  # before the insert, for the reason given in run_triage
        draft = Draft(
            ticket_id=ticket_id,
            run_id=run.run_id,
            outcome=reply.outcome,
            body=reply.body,
            citations=reply.citations,
            recommended_actions=recommended,
        )
        session.add(draft)
        run.tool_calls = decisions
        run.guardrail_results = {
            "input_flags": input_flags,
            "output_flags": reply.flags,
            "passed": not (unsafe or reply.flags),
        }
        status = "completed" if reply.outcome == "answered" else reply.outcome
        finish(status)
        if eval_run_id:
            pass
        elif reply.outcome != "answered" and ticket.status != "resolved":
            ticket.status = "escalated"
        elif ticket.status in {"open", "triaged"}:
            ticket.status = "drafted"
        session.commit()
    return draft
