"""Facts that code calculates from dates and items, because models get dates wrong.

The rules come from the refund, warranty and shipping policies in data/knowledge_base.
An order is treated as one unit, which fits the starter data: each order has one item.
Work per item before adding orders with several.
"""

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.config import BUSINESS_TZ
from app.models import Order

WARRANTY_MONTHS = 12
GOLD_EXTRA_MONTHS = 6
SMALL_ACCESSORY_LIMIT = 3000  # INR. Cheaper accessories don't get the gold extension.
ALWAYS_FINAL_SALE = {"software", "gift_card"}
STALE_TRACKING_DAYS = 5  # business days without movement before an investigation


@dataclass(frozen=True)
class PolicyFacts:
    ticket_date: date  # the calendar date in India when the ticket was created
    final_sale: bool
    return_window_open: bool
    warranty_until: date | None  # None if the item has no warranty or isn't delivered yet
    warranty_active: bool
    # We have no tracking history. But an order placed 4 business days ago can't have been
    # without movement for 5, so this is False when an investigation is certainly too early.
    investigation_possible: bool


def add_months(day: date, months: int) -> date:
    """31 August plus 6 months is the last day of February, because 31 February doesn't exist."""
    extra_years, month_index = divmod(day.month - 1 + months, 12)
    year, month = day.year + extra_years, month_index + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def business_days_after(start: date, end: date) -> int:
    """Monday to Friday, without the start day. Public holidays aren't known here."""
    days = (start + timedelta(days=offset) for offset in range(1, (end - start).days + 1))
    return sum(day.weekday() < 5 for day in days)


def warranty_end(order: Order, tier: str, *, final_sale: bool) -> date | None:
    if order.delivered_at is None or final_sale:
        return None
    small_accessory = order.total < SMALL_ACCESSORY_LIMIT and any(
        item.category == "accessory" for item in order.items
    )
    extended = tier == "gold" and not small_accessory
    return add_months(order.delivered_at, WARRANTY_MONTHS + (GOLD_EXTRA_MONTHS if extended else 0))


def policy_facts(created_at: datetime, order: Order, tier: str) -> PolicyFacts:
    # The date the customer wrote, not today. A late answer must not cost them their return.
    # Convert to Indian time first: 20:00 UTC is already the next day there.
    ticket_date = created_at.astimezone(BUSINESS_TZ).date()
    final_sale = any(item.final_sale or item.category in ALWAYS_FINAL_SALE for item in order.items)
    delivered, until = order.delivered_at, order.eligible_return_until
    warranty_until = warranty_end(order, tier, final_sale=final_sale)
    return PolicyFacts(
        ticket_date=ticket_date,
        final_sale=final_sale,
        # Both ends count, so a ticket on the last return day is still in time.
        return_window_open=bool(delivered and until and delivered <= ticket_date <= until),
        warranty_until=warranty_until,
        warranty_active=warranty_until is not None and ticket_date <= warranty_until,
        investigation_possible=(
            business_days_after(order.placed_at, ticket_date) >= STALE_TRACKING_DAYS
        ),
    )
