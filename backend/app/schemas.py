"""API responses. Every field is listed on purpose, so new columns never leak by accident."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict

from app.config import BUSINESS_TZ

TicketStatus = Literal["open", "triaged", "drafted", "escalated", "resolved"]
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


class TicketDetail(TicketSummary):
    body: str
    order: OrderOut | None


class TicketList(Response):
    items: list[TicketSummary]
    total: int
