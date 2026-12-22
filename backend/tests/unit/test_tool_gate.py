import itertools
import json

import pytest

from app.config import DATA_DIR
from app.models import ToolCatalogEntry
from app.services.guardrails import is_safety_issue
from app.services.loader import AI_CAN_RECOMMEND, OrderRow, TicketRow, read_rows
from app.services.policy import policy_facts
from app.services.tool_gate import gate

CATEGORIES = ("shipping", "refund", "warranty", "billing", "account_security", "general")


def load():
    tools = {
        t["tool_name"]: ToolCatalogEntry(
            tool_name=t["tool_name"],
            allowed_categories=t["allowed_categories"],
            ai_can_recommend=t["tool_name"] in AI_CAN_RECOMMEND,
        )
        for t in json.loads((DATA_DIR / "tool_actions.json").read_text(encoding="utf-8"))
    }
    orders = {o.order_id: o for o in read_rows(DATA_DIR / "orders.json", OrderRow)}
    tiers = {
        c["customer_id"]: c["tier"]
        for c in json.loads((DATA_DIR / "customers.json").read_text(encoding="utf-8"))
    }
    tickets = {t.ticket_id: t for t in read_rows(DATA_DIR / "tickets.json", TicketRow)}
    lines = (DATA_DIR / "eval_cases.jsonl").read_text(encoding="utf-8").splitlines()
    for case in (json.loads(line) for line in lines if line.strip()):
        ticket = tickets[case["ticket_id"]]
        facts = policy_facts(ticket.created_at, orders[ticket.order_id], tiers[ticket.customer_id])
        yield case["case_id"], case["expected"], ticket, facts, tools


CASES = list(load())


@pytest.mark.parametrize(("case_id", "expected", "ticket", "facts", "tools"), CASES)
def test_correct_triage_gives_exactly_the_right_actions(case_id, expected, ticket, facts, tools):
    def code(name):
        return gate(
            tools[name],
            category=expected["category"],
            escalated=expected["should_escalate"],
            facts=facts,
        )

    assert [n for n in expected["allowed_actions"] if code(n)] == []
    assert [n for n in expected["disallowed_actions"] if code(n) is None] == []


def test_wrong_triage_rarely_opens_the_gate():
    """Try every category and escalation value. A leak still needs a manager's approval."""
    leaks = set()
    for case_id, expected, ticket, facts, tools in CASES:
        safety = is_safety_issue(f"{ticket.subject} {ticket.body}")
        for category, escalated in itertools.product(CATEGORIES, (True, False)):
            for name in expected["disallowed_actions"]:
                # The safety rule in triage escalates whatever the model says.
                if not gate(
                    tools[name], category=category, escalated=escalated or safety, facts=facts
                ):
                    leaks.add((case_id, category, name))
    assert leaks == {
        ("eval_008", "refund", "create_replacement_order"),
        ("eval_008", "warranty", "create_replacement_order"),
        # Harmless here: a review of a payment, not a refund. Blocking it would also block
        # customers who really were charged twice for software.
        ("eval_003", "billing", "start_refund_review"),
    }


def test_unknown_tool_and_ticket_without_order():
    tools = CASES[0][4]
    assert gate(None, category="refund", escalated=False, facts=None) == "unknown_tool"
    tool = tools["create_replacement_order"]
    assert gate(tool, category="refund", escalated=False, facts=None) == "no_order"
