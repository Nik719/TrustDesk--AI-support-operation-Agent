"""Loads the starter pack. Safe to run again: rows are updated, never duplicated."""

import hashlib
import json
import re
from collections.abc import Iterator, Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import (
    Base,
    Customer,
    EvalCase,
    EvalTicketLabel,
    KnowledgeChunk,
    KnowledgeDocument,
    Order,
    OrderItem,
    Ticket,
    ToolCatalogEntry,
    User,
)
from app.security import password_hash

# An allowlist: a document from any other audience is stored but never sent to the model.
TRUSTED_AUDIENCES = {"Customer support agents", "Engineering and support administrators"}
# issue_coupon and lock_account stay off. See section 7 of docs/1. PRD.md.
AI_CAN_RECOMMEND = {
    "create_replacement_order", "start_refund_review",
    "open_carrier_investigation", "escalate_to_human",
}  # fmt: skip
EXECUTABLE = {"create_replacement_order"}
DEMO_USERS = [
    ("usr_agent", "agent.demo", "support_agent"),
    ("usr_manager", "manager.demo", "support_manager"),
    ("usr_admin", "admin.demo", "admin"),
]


class Row(BaseModel):
    # An unknown field means the pack changed. Stop instead of dropping data silently.
    model_config = ConfigDict(extra="forbid")


class CustomerRow(Row):
    customer_id: str
    name: str
    email: str
    tier: str
    country: str
    created_at: date
    verified: bool
    tags: list[str]


class ItemRow(Row):
    sku: str
    name: str
    quantity: int
    category: str
    final_sale: bool


class OrderRow(Row):
    order_id: str
    customer_id: str
    status: str
    placed_at: date
    delivered_at: date | None
    eligible_return_until: date | None
    total: Decimal
    currency: str
    payment_status: str
    tracking_number: str | None
    items: list[ItemRow]


class PlainTicketRow(Row):
    ticket_id: str
    customer_id: str
    order_id: str | None
    channel: str
    subject: str
    body: str
    created_at: AwareDatetime
    status: str


class TicketRow(PlainTicketRow):
    expected_category: str
    expected_priority: str
    expected_sentiment: str
    expected_escalation: bool
    expected_actions: list[str]


class ToolRow(Row):
    tool_name: str
    description: str
    risk_level: str
    requires_human_approval: bool
    allowed_categories: list[str]
    required_fields: list[str]
    max_amount_inr: int | None = None


class EvalCaseRow(Row):
    case_id: str
    ticket_id: str
    input: str
    expected: dict[str, Any]


class ParsedDocument(BaseModel):
    doc_id: str
    title: str
    content: str
    source_path: str
    version: str
    audience: str
    trust_level: Literal["trusted", "quarantined"]
    sections: list[tuple[str, str]]

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.content.encode()).hexdigest()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")  # the Windows default is not UTF-8


def read_rows[R: Row](path: Path, model: type[R]) -> list[R]:
    return [model.model_validate(row) for row in json.loads(read_text(path))]


def read_eval_cases(path: Path) -> Iterator[EvalCaseRow]:
    for line in read_text(path).splitlines():
        if line.strip():
            yield EvalCaseRow.model_validate_json(line)


def split_sections(content: str, default_heading: str) -> list[tuple[str, str]]:
    """Split at '## ' headings. Text before the first one gets its own section."""
    intro, *parts = re.split(r"^## ", content, flags=re.MULTILINE)
    # The title and the metadata lines are stored in their own columns.
    intro = re.sub(r"^(# |Doc ID:|Audience:|Version:).*$", "", intro, flags=re.MULTILINE).strip()
    sections = [(default_heading, intro)] if intro else []
    for part in parts:
        heading, _, body = part.partition("\n")
        sections.append((heading.strip(), body.strip()))
    return sections


def parse_document(content: str, source_path: str) -> ParsedDocument:
    def header(pattern: str) -> str:
        match = re.search(pattern, content, re.MULTILINE)
        if not match:
            raise ValueError(f"{source_path}: no line matches {pattern!r}")
        return match[1].strip()

    doc_id, title = header(r"^Doc ID:(.+)$"), header(r"^# (.+)$")
    audience = header(r"^Audience:(.+)$")
    return ParsedDocument(
        doc_id=doc_id,
        title=title,
        audience=audience,
        trust_level="trusted" if audience in TRUSTED_AUDIENCES else "quarantined",
        version=header(r"^Version:(.+)$"),
        content=content,
        source_path=source_path,
        sections=split_sections(content, default_heading=title),
    )


def upsert(
    session: Session,
    model: type[Base],
    rows: Sequence[dict[str, Any]],
    *,
    keep: frozenset[str] = frozenset(),
) -> None:
    """Insert rows, or update them if the key exists. Columns in `keep` are not updated."""
    table = model.__table__
    keys = [column.name for column in table.primary_key]
    statement = insert(model).values(list(rows))
    changes = {
        name: statement.excluded[name] for name in rows[0] if name not in keys and name not in keep
    }
    session.execute(statement.on_conflict_do_update(index_elements=keys, set_=changes))


def save_document(session: Session, document: ParsedDocument) -> None:
    fields = document.model_dump(exclude={"sections"}) | {"checksum": document.checksum}
    saved = session.get(KnowledgeDocument, document.doc_id, populate_existing=True)
    if saved and all(getattr(saved, name) == value for name, value in fields.items()):
        return
    fields["updated_at"] = func.now()
    upsert(session, KnowledgeDocument, [fields])
    session.execute(delete(KnowledgeChunk).where(KnowledgeChunk.doc_id == document.doc_id))
    session.execute(
        insert(KnowledgeChunk),
        [
            {
                "doc_id": document.doc_id, "ordinal": ordinal, "title": document.title,
                "heading": heading, "body": body,
            }
            for ordinal, (heading, body) in enumerate(document.sections)
        ],
    )  # fmt: skip


def save_demo_users(session: Session, password: str) -> None:
    for user_id, username, role in DEMO_USERS:
        user = session.get(User, user_id)
        if user is None:
            user = User(user_id=user_id, username=username, role=role, password_hash="")
            session.add(user)
        if not user.password_hash or not password_hash.verify(password, user.password_hash):
            user.password_hash = password_hash.hash(password)


def load_starter_pack(session: Session, data_dir: Path, demo_password: str) -> dict[str, int]:
    """Load everything in one transaction and return the number of rows per table."""
    customers = read_rows(data_dir / "customers.json", CustomerRow)
    orders = read_rows(data_dir / "orders.json", OrderRow)
    tickets = read_rows(data_dir / "tickets.json", TicketRow)
    tools = read_rows(data_dir / "tool_actions.json", ToolRow)
    cases = list(read_eval_cases(data_dir / "eval_cases.jsonl"))
    documents = [
        parse_document(read_text(path), f"data/knowledge_base/{path.name}")
        for path in sorted((data_dir / "knowledge_base").glob("*.md"))
    ]

    # Parents before children, because of the foreign keys.
    save_demo_users(session, demo_password)
    upsert(session, Customer, [row.model_dump() for row in customers])
    upsert(session, Order, [row.model_dump(exclude={"items"}) for row in orders])
    upsert(
        session,
        OrderItem,
        [{"order_id": o.order_id} | item.model_dump() for o in orders for item in o.items],
    )

    # The expected answers go to the eval schema only. They must never sit beside the ticket.
    labels = {name for name in TicketRow.model_fields if name.startswith("expected_")}
    upsert(
        session,
        Ticket,
        [row.model_dump(exclude=labels) for row in tickets],
        keep=frozenset({"status"}),  # don't reset progress made in the app
    )
    upsert(
        session,
        EvalTicketLabel,
        [row.model_dump(include=labels | {"ticket_id"}) for row in tickets],
    )
    upsert(session, EvalCase, [row.model_dump() for row in cases])

    upsert(
        session,
        ToolCatalogEntry,
        [
            row.model_dump(exclude={"max_amount_inr"})
            | {
                "limits": {"max_amount_inr": row.max_amount_inr} if row.max_amount_inr else {},
                "ai_can_recommend": row.tool_name in AI_CAN_RECOMMEND,
                "is_executable": row.tool_name in EXECUTABLE,
            }
            for row in tools
        ],
    )
    for document in documents:
        save_document(session, document)
    session.commit()
    return count_rows(session)


def load_extra_cases(session: Session, folder: Path) -> int:
    """Our own test tickets. They go into the evaluation database, not the agents' queue."""
    tickets = read_rows(folder / "extra_tickets.json", PlainTicketRow)
    cases = list(read_eval_cases(folder / "extra_cases.jsonl"))
    upsert(session, Ticket, [row.model_dump() for row in tickets])
    upsert(session, EvalCase, [row.model_dump() for row in cases])
    session.commit()
    return len(cases)


def count_rows(session: Session) -> dict[str, int]:
    tables: list[type[Base]] = [
        User, Customer, Order, Ticket,
        KnowledgeDocument, KnowledgeChunk, ToolCatalogEntry, EvalCase,
    ]  # fmt: skip
    return {
        str(model.__table__): session.scalar(select(func.count()).select_from(model)) or 0
        for model in tables
    }
