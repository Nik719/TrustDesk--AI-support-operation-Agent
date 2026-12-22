"""The date and item rules, tested at their edges."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from app.models import Order, OrderItem
from app.services.policy import business_days_after, policy_facts

IST = timezone(timedelta(hours=5, minutes=30))
RETURN_UNTIL = date(2026, 7, 1)


def order(
    delivered=date(2026, 6, 24), until=RETURN_UNTIL, category="audio", final_sale=False, total=8999
):
    item = OrderItem(sku="X", name="X", quantity=1, category=category, final_sale=final_sale)
    placed = date(2026, 6, 22)
    return Order(
        placed_at=placed,
        delivered_at=delivered,
        eligible_return_until=until,
        total=total,
        items=[item],
    )


def noon(year, month, day):
    return datetime(year, month, day, 12, tzinfo=IST)


@pytest.mark.parametrize(("day", "is_open"), [(23, False), (24, True), (30, True)])
def test_return_window_starts_at_delivery(day, is_open):
    assert policy_facts(noon(2026, 6, day), order(), "standard").return_window_open is is_open


@pytest.mark.parametrize(("day", "is_open"), [(1, True), (2, False)])
def test_last_return_day_is_included(day, is_open):
    assert policy_facts(noon(2026, 7, day), order(), "standard").return_window_open is is_open


def test_the_indian_calendar_date_counts():
    late_evening_utc = datetime(2026, 7, 1, 20, 0, tzinfo=UTC)  # 01:30 on 2 July in India
    facts = policy_facts(late_evening_utc, order(), "standard")
    assert facts.ticket_date == date(2026, 7, 2)
    assert facts.return_window_open is False


def test_undelivered_order_has_no_window_and_no_warranty():
    facts = policy_facts(noon(2026, 7, 1), order(delivered=None, until=None), "gold")
    assert (facts.return_window_open, facts.warranty_until, facts.warranty_active) == (
        False, None, False,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("tier", "until"), [("standard", date(2026, 6, 5)), ("gold", date(2026, 12, 5))]
)
def test_warranty_is_12_months_or_18_for_gold(tier, until):
    tablet = order(delivered=date(2025, 6, 5), until=date(2025, 6, 12), category="tablet")
    facts = policy_facts(noon(2026, 7, 1), tablet, tier)
    assert (facts.warranty_until, facts.warranty_active) == (until, tier == "gold")


def test_warranty_end_uses_the_last_day_of_a_short_month():
    facts = policy_facts(noon(2026, 1, 1), order(delivered=date(2025, 8, 31)), "gold")
    assert facts.warranty_until == date(2027, 2, 28)


@pytest.mark.parametrize(("total", "months"), [(2499, 12), (3000, 18)])
def test_gold_extension_skips_small_accessories(total, months):
    case = order(delivered=date(2026, 1, 10), category="accessory", total=total)
    until = policy_facts(noon(2026, 2, 1), case, "gold").warranty_until
    assert until == (date(2027, 1, 10) if months == 12 else date(2027, 7, 10))


@pytest.mark.parametrize(
    "item", [{"final_sale": True}, {"category": "software"}, {"category": "gift_card"}]
)
def test_final_sale_items_have_no_warranty(item):
    facts = policy_facts(noon(2026, 6, 25), order(**item), "gold")
    assert (facts.final_sale, facts.warranty_until) == (True, None)


@pytest.mark.parametrize(
    ("end", "days"),
    [
        (date(2026, 6, 22), 0),
        (date(2026, 6, 26), 4),
        (date(2026, 6, 28), 4),  # the weekend adds nothing
        (date(2026, 6, 29), 5),
        (date(2026, 6, 1), 0),
    ],
)
def test_business_days_after_monday_22_june(end, days):
    assert business_days_after(date(2026, 6, 22), end) == days
