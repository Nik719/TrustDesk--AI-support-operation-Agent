from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.db import SessionDep
from app.errors import ApiError
from app.models import Order, Ticket
from app.schemas import TicketDetail, TicketList, TicketStatus
from app.security import current_user

router = APIRouter(prefix="/tickets", tags=["tickets"], dependencies=[Depends(current_user)])


@router.get("", response_model=TicketList)
def list_tickets(
    session: SessionDep,
    status: TicketStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    query = select(Ticket)
    if status:
        query = query.where(Ticket.status == status)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    page = (
        # joinedload avoids one extra customer query per ticket
        query.options(joinedload(Ticket.customer))
        .order_by(Ticket.created_at.desc(), Ticket.ticket_id)
        .limit(limit)
        .offset(offset)
    )
    return {"items": session.scalars(page).all(), "total": total}


@router.get("/{ticket_id}", response_model=TicketDetail)
def get_ticket(ticket_id: str, session: SessionDep) -> Ticket:
    ticket = session.scalar(
        select(Ticket)
        .where(Ticket.ticket_id == ticket_id)
        .options(joinedload(Ticket.customer), joinedload(Ticket.order).selectinload(Order.items))
    )
    if ticket is None:
        raise ApiError(404, "NOT_FOUND", "This ticket doesn't exist.")
    return ticket
