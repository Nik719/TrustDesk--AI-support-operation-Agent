"""API responses. Every field is listed on purpose, so new columns never leak by accident."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from app.config import BUSINESS_TZ

TicketStatus = Literal["open", "triaged", "drafted", "escalated", "resolved"]
ActionStatus = Literal[
    "requested", "approval_required", "approved", "rejected", "executed", "failed", "cancelled"
]
BusinessTime = Annotated[datetime, AfterValidator(lambda value: value.astimezone(BUSINESS_TZ))]


class Response(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Token(Response):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105


class UserOut(Response):
    user_id: str
    username: str
    role: str


class Health(Response):
    status: Literal["ok"] = "ok"


class CustomerOut(Response):
    customer_id: str
    name: str
    tier: str
    verified: bool


class OrderItemOut(Response):
    sku: str
    name: str
    quantity: int
    category: str
    final_sale: bool


class OrderOut(Response):
    order_id: str
    status: str
    placed_at: date
    delivered_at: date | None
    eligible_return_until: date | None
    total: Decimal
    currency: str
    payment_status: str
    tracking_number: str | None
    items: list[OrderItemOut]


class TicketSummary(Response):
    ticket_id: str
    subject: str
    channel: str
    status: TicketStatus
    created_at: BusinessTime
    customer: CustomerOut


class TicketListItem(TicketSummary):
    # The newest action, so a manager sees in the list what waits for a decision.
    action_status: ActionStatus | None


class TriageOut(Response):
    ticket_id: str
    category: str
    priority: str
    sentiment: str
    should_escalate: bool
    reason_summary: str
    rule_overrides: list[str]
    run_id: uuid.UUID
    created_at: BusinessTime


class RecommendedAction(Response):
    tool_name: str
    requires_human_approval: bool
    executable: bool
    reason: str


class BlockedAction(Response):
    tool_name: str
    code: str


class DraftOut(Response):
    draft_id: uuid.UUID
    ticket_id: str
    status: str
    outcome: Literal["answered", "refused", "escalated"]
    ai_written: bool
    body: str
    citations: list[str]
    recommended_actions: list[RecommendedAction]
    blocked_actions: list[BlockedAction]
    warnings: list[str]
    run_id: uuid.UUID
    created_at: BusinessTime


class ApprovalOut(Response):
    decision: Literal["approved", "rejected"]
    reviewer_id: str
    reason: str
    created_at: BusinessTime


class ActionOut(Response):
    action_id: uuid.UUID
    ticket_id: str
    tool_name: str
    payload: dict[str, Any]
    risk_level: str
    requires_human_approval: bool
    status: ActionStatus
    requested_by: str
    source_run_id: uuid.UUID | None
    approval: ApprovalOut | None
    result: dict[str, Any] | None
    created_at: BusinessTime
    executed_at: BusinessTime | None


class Metric(Response):
    passed: int
    total: int


class EvalCaseResultOut(Response):
    case_id: str
    passed: bool
    checks: dict[str, bool]
    actual: dict[str, Any]


class EvalRunSummary(Response):
    eval_run_id: uuid.UUID
    status: Literal["queued", "running", "completed", "failed"]
    model_provider: str
    model_name: str
    prompt_version: str
    total_cases: int
    metrics: dict[str, Metric] | None
    error: str | None
    is_active: bool
    started_at: BusinessTime
    completed_at: BusinessTime | None


class EvalRunOut(EvalRunSummary):
    case_results: list[EvalCaseResultOut] = Field(validation_alias="results")


class PolicyFactsOut(Response):
    ticket_date: date
    final_sale: bool
    return_window_open: bool
    warranty_until: date | None
    warranty_active: bool
    investigation_possible: bool


class TicketDetail(TicketSummary):
    body: str
    order: OrderOut | None
    # Rules that found a manipulation attempt. The agent sees this before any AI run.
    input_flags: list[str] = []
    policy_facts: PolicyFactsOut | None = None
    latest_triage: TriageOut | None = None
    latest_draft: DraftOut | None = None
    actions: list[ActionOut] = []


class AgentRunOut(Response):
    run_id: uuid.UUID
    ticket_id: str
    run_type: str
    status: str
    retrieved_doc_ids: list[str]
    tool_calls: list[Any]
    guardrail_results: dict[str, Any]
    model_provider: str | None
    model_name: str | None
    prompt_version: str | None
    latency_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    error_code: str | None
    created_at: BusinessTime


class TicketList(Response):
    items: list[TicketListItem]
    total: int


class DocumentOut(Response):
    doc_id: str
    title: str
    version: str
    trust_level: str
    content: str


class SearchResult(Response):
    doc_id: str
    title: str
    heading: str
    snippet: str
    score: float
    trust_level: str


class SearchResponse(Response):
    query: str
    results: list[SearchResult]


class Request(BaseModel):
    # Refuse unknown fields, so a typo or an attempt to set "trust_level" is noticed.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def without_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("NUL characters can't be stored")
    return value


Text = Annotated[str, AfterValidator(without_nul)]


class DocumentIn(Request):
    doc_id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9-]{2,63}$")
    title: Text = Field(min_length=1, max_length=200)
    content: Text = Field(min_length=1, max_length=100_000)
    source_path: Text = Field(min_length=1, max_length=500)
    version: Text = Field(default="unversioned", max_length=50)
    audience: Text = Field(default="Unspecified", max_length=200)
    trusted: bool = False


class IngestRequest(Request):
    documents: list[DocumentIn] = Field(min_length=1, max_length=50)

    @field_validator("documents")
    @classmethod
    def ids_are_unique(cls, documents: list[DocumentIn]) -> list[DocumentIn]:
        if len({document.doc_id for document in documents}) < len(documents):
            raise ValueError("each doc_id may appear only once")
        return documents


class IngestResponse(Response):
    ingested: int
    document_ids: list[str]
    quarantined_ids: list[str]


class ActionIn(Request):
    ticket_id: Text = Field(min_length=1, max_length=64)
    tool_name: Text = Field(min_length=1, max_length=64)
    payload: dict[str, Any]
    source_run_id: uuid.UUID | None = None


class DecisionIn(Request):
    reason: Text = Field(min_length=3, max_length=500)


class EvalRunIn(Request):
    case_ids: list[Text] | None = Field(default=None, min_length=1, max_length=100)
