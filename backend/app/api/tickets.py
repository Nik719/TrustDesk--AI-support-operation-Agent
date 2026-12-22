from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.db import SessionDep
from app.llm.factory import LLMDep
from app.models import Draft, Ticket, ToolAction, TriageResult
from app.schemas import (
    ActionOut,
    DraftOut,
    PolicyFactsOut,
    Text,
    TicketDetail,
    TicketList,
    TicketListItem,
    TicketStatus,
    TicketSummary,
    TriageOut,
)
from app.security import CurrentUser, current_user
from app.services.actions import ticket_actions
from app.services.drafting import latest_draft, run_draft
from app.services.guardrails import scan_input
from app.services.triage import latest_triage, load_ticket, run_triage, ticket_facts

router = APIRouter(prefix="/tickets", tags=["tickets"], dependencies=[Depends(current_user)])


@router.get("", response_model=TicketList)
def list_tickets(
    session: SessionDep,
    status: TicketStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> TicketList:
    query = select(Ticket)
    if status:
        query = query.where(Ticket.status == status)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    # A subquery and joinedload, so the list never needs extra queries per ticket.
    newest_action = (
        select(ToolAction.status)
        .where(ToolAction.ticket_id == Ticket.ticket_id)
        .order_by(ToolAction.created_at.desc())
        .limit(1)
        .scalar_subquery()
    )
    page = (
        query.add_columns(newest_action)
        .options(joinedload(Ticket.customer))
        .order_by(Ticket.created_at.desc(), Ticket.ticket_id)
        .limit(limit)
        .offset(offset)
    )
    items = [
        TicketListItem(**dict(TicketSummary.model_validate(ticket)), action_status=action_status)
        for ticket, action_status in session.execute(page)
    ]
    return TicketList(items=items, total=total or 0)


@router.get("/{ticket_id}", response_model=TicketDetail)
def get_ticket(ticket_id: Text, session: SessionDep) -> TicketDetail:
    ticket = load_ticket(session, ticket_id)
    detail = TicketDetail.model_validate(ticket)
    detail.input_flags = scan_input(f"{ticket.subject} {ticket.body}")
    if facts := ticket_facts(ticket):
        detail.policy_facts = PolicyFactsOut.model_validate(facts)
    if triage := latest_triage(session, ticket_id):
        detail.latest_triage = TriageOut.model_validate(triage)
    if draft := latest_draft(session, ticket_id):
        detail.latest_draft = DraftOut.model_validate(draft)
    detail.actions = [ActionOut.model_validate(a) for a in ticket_actions(session, ticket_id)]
    return detail


@router.post("/{ticket_id}/triage", response_model=TriageOut)
def triage_ticket(
    ticket_id: Text, user: CurrentUser, session: SessionDep, llm: LLMDep
) -> TriageResult:
    return run_triage(session, llm, ticket_id, user.user_id)


@router.post("/{ticket_id}/draft-reply", response_model=DraftOut)
def draft_reply(ticket_id: Text, user: CurrentUser, session: SessionDep, llm: LLMDep) -> Draft:
    return run_draft(session, llm, ticket_id, user.user_id)
