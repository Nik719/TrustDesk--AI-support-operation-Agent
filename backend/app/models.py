"""Tables used so far. Migrations are the source of truth for the schema."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Computed,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Numeric,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TIMESTAMP, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    type_annotation_map = {  # noqa: RUF012
        str: Text,
        datetime: TIMESTAMP(timezone=True),
        Decimal: Numeric(12, 2),
        list[str]: ARRAY(Text),
        dict[str, Any]: JSONB,
    }


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(primary_key=True)
    username: Mapped[str]
    password_hash: Mapped[str]
    role: Mapped[str]
    is_active: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Customer(Base):
    __tablename__ = "customers"

    customer_id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    email: Mapped[str]
    tier: Mapped[str]
    country: Mapped[str]
    created_at: Mapped[date]
    verified: Mapped[bool]
    tags: Mapped[list[str]]


class Order(Base):
    __tablename__ = "orders"

    order_id: Mapped[str] = mapped_column(primary_key=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.customer_id"))
    status: Mapped[str]
    placed_at: Mapped[date]
    delivered_at: Mapped[date | None]
    eligible_return_until: Mapped[date | None]
    total: Mapped[Decimal]
    currency: Mapped[str]
    payment_status: Mapped[str]
    tracking_number: Mapped[str | None]

    items: Mapped[list[OrderItem]] = relationship(order_by="OrderItem.sku")


class OrderItem(Base):
    __tablename__ = "order_items"

    order_id: Mapped[str] = mapped_column(ForeignKey("orders.order_id"), primary_key=True)
    sku: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    quantity: Mapped[int]
    category: Mapped[str]
    final_sale: Mapped[bool]


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        # Both columns together, so a ticket can't point at another customer's order.
        ForeignKeyConstraint(
            ["order_id", "customer_id"], ["orders.order_id", "orders.customer_id"]
        ),
    )

    ticket_id: Mapped[str] = mapped_column(primary_key=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.customer_id"))
    order_id: Mapped[str | None]
    channel: Mapped[str]
    subject: Mapped[str]
    body: Mapped[str]
    created_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(server_default="open")

    customer: Mapped[Customer] = relationship(viewonly=True)
    order: Mapped[Order | None] = relationship(viewonly=True)


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    doc_id: Mapped[str] = mapped_column(primary_key=True)
    title: Mapped[str]
    content: Mapped[str]
    source_path: Mapped[str]
    version: Mapped[str]
    audience: Mapped[str]
    trust_level: Mapped[str]
    checksum: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    chunk_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    doc_id: Mapped[str] = mapped_column(ForeignKey("knowledge_documents.doc_id"))
    ordinal: Mapped[int]
    title: Mapped[str]
    heading: Mapped[str]
    body: Mapped[str]
    search: Mapped[Any | None] = mapped_column(TSVECTOR, Computed("see migration 0001"))


class ToolCatalogEntry(Base):
    __tablename__ = "tool_catalog"

    tool_name: Mapped[str] = mapped_column(primary_key=True)
    description: Mapped[str]
    risk_level: Mapped[str]
    requires_human_approval: Mapped[bool]
    allowed_categories: Mapped[list[str]]
    required_fields: Mapped[list[str]]
    limits: Mapped[dict[str, Any]]
    ai_can_recommend: Mapped[bool]
    is_executable: Mapped[bool]


class AgentRun(Base):
    __tablename__ = "agent_runs"

    run_id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.ticket_id"))
    run_type: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="running")
    retrieved_doc_ids: Mapped[list[str]] = mapped_column(server_default="{}")
    tool_calls: Mapped[list[Any]] = mapped_column(JSONB, server_default="[]")
    guardrail_results: Mapped[dict[str, Any]] = mapped_column(server_default="{}")
    model_provider: Mapped[str | None]
    model_name: Mapped[str | None]
    prompt_version: Mapped[str | None]
    latency_ms: Mapped[int | None]
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    error_code: Mapped[str | None]
    requested_by: Mapped[str | None] = mapped_column(ForeignKey("users.user_id"))
    eval_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("eval.runs.eval_run_id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None]


class TriageResult(Base):
    __tablename__ = "triage_results"

    triage_id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.ticket_id"))
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agent_runs.run_id"), unique=True)
    category: Mapped[str]
    priority: Mapped[str]
    sentiment: Mapped[str]
    should_escalate: Mapped[bool]
    reason_summary: Mapped[str]
    rule_overrides: Mapped[list[Any]] = mapped_column(JSONB, server_default="[]")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Draft(Base):
    __tablename__ = "drafts"

    draft_id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.ticket_id"))
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agent_runs.run_id"), unique=True)
    status: Mapped[str] = mapped_column(server_default="generated")
    outcome: Mapped[str]
    body: Mapped[str]
    citations: Mapped[list[str]] = mapped_column(server_default="{}")
    recommended_actions: Mapped[list[Any]] = mapped_column(JSONB, server_default="[]")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    run: Mapped[AgentRun] = relationship(viewonly=True)

    @property
    def ai_written(self) -> bool:
        """Is this the model's text? A model's reply without a citation is never kept, so a draft
        without one is a fixed text, even if the model was called."""
        return self.run.model_name is not None and bool(self.citations)

    @property
    def blocked_actions(self) -> list[dict[str, Any]]:
        return [call for call in self.run.tool_calls if call["decision"] == "blocked"]

    @property
    def warnings(self) -> list[str]:
        """What the checks found, so the agent knows what to look at."""
        results = self.run.guardrail_results
        return [*results["input_flags"], *results["output_flags"]]


class Approval(Base):
    __tablename__ = "approvals"

    approval_id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )
    action_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tool_actions.action_id"), unique=True)
    reviewer_id: Mapped[str] = mapped_column(ForeignKey("users.user_id"))
    decision: Mapped[str]
    reason: Mapped[str]
    payload_hash: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ToolAction(Base):
    __tablename__ = "tool_actions"

    action_id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.ticket_id"))
    tool_name: Mapped[str] = mapped_column(ForeignKey("tool_catalog.tool_name"))
    payload: Mapped[dict[str, Any]]
    payload_hash: Mapped[str]
    risk_level: Mapped[str]
    requires_human_approval: Mapped[bool]
    status: Mapped[str]
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    business_key: Mapped[str]
    requested_by: Mapped[str] = mapped_column(ForeignKey("users.user_id"))
    source_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.run_id"))
    result: Mapped[dict[str, Any] | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    executed_at: Mapped[datetime | None]

    approval: Mapped[Approval | None] = relationship()


class ReplacementOrder(Base):
    """The mock order system: what an execution creates."""

    __tablename__ = "replacement_orders"
    __table_args__ = (
        ForeignKeyConstraint(["order_id", "sku"], ["order_items.order_id", "order_items.sku"]),
    )

    replacement_id: Mapped[str] = mapped_column(primary_key=True)
    action_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tool_actions.action_id"), unique=True)
    order_id: Mapped[str]
    sku: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class EvalTicketLabel(Base):
    """Expected answers. Only the evaluation runner may read this table."""

    __tablename__ = "ticket_labels"
    __table_args__ = {"schema": "eval"}  # noqa: RUF012

    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.ticket_id"), primary_key=True)
    expected_category: Mapped[str]
    expected_priority: Mapped[str]
    expected_sentiment: Mapped[str]
    expected_escalation: Mapped[bool]
    expected_actions: Mapped[list[str]]


class EvalCase(Base):
    __tablename__ = "cases"
    __table_args__ = {"schema": "eval"}  # noqa: RUF012

    case_id: Mapped[str] = mapped_column(primary_key=True)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.ticket_id"))
    input: Mapped[str]
    expected: Mapped[dict[str, Any]]


class EvalCaseResult(Base):
    __tablename__ = "case_results"
    __table_args__ = {"schema": "eval"}  # noqa: RUF012

    eval_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("eval.runs.eval_run_id"), primary_key=True
    )
    case_id: Mapped[str] = mapped_column(ForeignKey("eval.cases.case_id"), primary_key=True)
    passed: Mapped[bool]
    checks: Mapped[dict[str, Any]]
    actual: Mapped[dict[str, Any]]


# No evaluation takes this long. An older one lost its process and will never finish.
EVAL_STALE_AFTER = timedelta(hours=1)


class EvalRun(Base):
    __tablename__ = "runs"
    __table_args__ = {"schema": "eval"}  # noqa: RUF012

    eval_run_id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )
    status: Mapped[str] = mapped_column(server_default="queued")
    model_provider: Mapped[str]
    model_name: Mapped[str]
    prompt_version: Mapped[str]
    total_cases: Mapped[int]
    metrics: Mapped[dict[str, Any] | None]
    error: Mapped[str | None]
    requested_by: Mapped[str | None] = mapped_column(ForeignKey("users.user_id"))
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None]

    results: Mapped[list[EvalCaseResult]] = relationship(order_by=EvalCaseResult.case_id)

    @property
    def is_active(self) -> bool:
        """Does this run block a new one? The same rule as in services/evals.py create_run."""
        started_recently = self.started_at >= datetime.now(UTC) - EVAL_STALE_AFTER
        return self.status in {"queued", "running"} and started_recently
