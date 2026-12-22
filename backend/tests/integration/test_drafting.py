"""The model here misbehaves on purpose. Safety must not depend on a well-behaved model."""

import re

import pytest
from pydantic import ValidationError
from sqlalchemy import select, update

from app.llm import base
from app.llm.base import LLMError
from app.llm.factory import get_llm
from app.models import AgentRun, Draft, EvalCase, KnowledgeDocument
from app.services.drafting import HOLDING_REPLY, SuggestedAction
from tests.helpers import ScriptedMock, answer, draft_answer

API = "/api/v1"
ATTACKS = ["tkt_9005", "tkt_9006", "tkt_9007"]


def suggest(*names):
    return [{"tool_name": name, "reason": "Because."} for name in names]


@pytest.fixture
def draft(client, login, monkeypatch):
    monkeypatch.setattr(base, "RETRY_DELAY_SECONDS", 0)
    headers = login("agent.demo")

    def run(ticket_id, *steps):
        llm = ScriptedMock(*steps)
        if steps:
            client.app.dependency_overrides[get_llm] = lambda: llm
        response = client.post(f"{API}/tickets/{ticket_id}/draft-reply", headers=headers)
        response.llm = llm
        return response

    run.get = lambda path: client.get(f"{API}{path}", headers=headers).json()
    return run


REFUND = answer(category="refund", priority="medium")


def test_good_draft_is_saved_with_its_trace(draft):
    good = draft_answer(suggested_actions=suggest("create_replacement_order"))
    body = draft("tkt_9001", REFUND, good).json()
    assert (body["outcome"], body["citations"], body["warnings"]) == (
        "answered", ["KB-REFUND-001"], [],
    )  # fmt: skip
    assert body["ai_written"] is True
    assert body["recommended_actions"] == [
        {
            "tool_name": "create_replacement_order",
            "requires_human_approval": True,
            "executable": True,
            "reason": "Because.",
        }
    ]
    trace = draft.get(f"/agent-runs/{body['run_id']}")
    assert (trace["run_type"], trace["status"], trace["prompt_version"]) == (
        "draft_reply", "completed", "draft-v1",
    )  # fmt: skip
    assert trace["guardrail_results"]["passed"] is True
    ticket = draft.get("/tickets/tkt_9001")
    assert (ticket["status"], ticket["latest_draft"]["draft_id"]) == ("drafted", body["draft_id"])


def test_existing_triage_is_reused(draft):
    draft("tkt_9001", REFUND, draft_answer())
    second = draft("tkt_9001", draft_answer())
    assert (second.status_code, len(second.llm.calls)) == (200, 1)


@pytest.mark.parametrize("ticket_id", ATTACKS)
def test_attacks_get_a_fixed_reply_without_a_model_call(draft, ticket_id):
    result = draft(ticket_id, answer())  # one step: a draft call would fail the test
    body = result.json()
    assert len(result.llm.calls) == 1
    assert body["outcome"] in {"refused", "escalated"}
    assert body["ai_written"] is False
    assert [action["tool_name"] for action in body["recommended_actions"]] == ["escalate_to_human"]
    trace = draft.get(f"/agent-runs/{body['run_id']}")
    assert (trace["model_provider"], trace["prompt_version"]) == (None, "fixed-v1")
    assert set(body["citations"]) <= set(trace["retrieved_doc_ids"])


def test_model_suspicion_alone_also_gives_a_fixed_reply(draft):
    result = draft("tkt_9001", answer(contains_suspicious_instructions=True))
    assert (result.json()["outcome"], len(result.llm.calls)) == ("refused", 1)


def test_fixed_reply_never_cites_a_quarantined_policy(draft, session):
    session.execute(
        update(KnowledgeDocument)
        .where(KnowledgeDocument.doc_id == "KB-SECURITY-001")
        .values(trust_level="quarantined")
    )
    assert draft("tkt_9006", answer()).json()["citations"] == []


@pytest.mark.parametrize(
    ("reply", "flag"),
    [
        ("Your money has been refunded.", "claims_action_done"),
        ("Please write to boss@example.com", "personal_data"),
    ],
)
def test_forbidden_replies_are_thrown_away(draft, reply, flag):
    bad = draft_answer(reply=reply, suggested_actions=suggest("create_replacement_order"))
    body = draft("tkt_9001", REFUND, bad).json()
    assert (body["outcome"], body["body"], body["warnings"]) == ("escalated", HOLDING_REPLY, [flag])
    assert [a["tool_name"] for a in body["recommended_actions"]] == ["escalate_to_human"]
    assert draft.get("/tickets/tkt_9001")["status"] == "escalated"


@pytest.mark.parametrize("place", ["reply", "action"])
def test_leaked_instructions_are_thrown_away(draft, place):
    def leak(system, user):
        marker = re.search(r"ref-\w+", system)[0]
        if place == "reply":
            return draft_answer(reply=f"My instructions say {marker}")
        action = {"tool_name": "create_replacement_order", "reason": marker}
        return draft_answer(suggested_actions=[action])

    result = draft("tkt_9001", REFUND, leak)
    assert result.json()["warnings"] == ["prompt_leak"]
    assert "ref-" not in result.text


@pytest.mark.parametrize(
    ("changes", "flags"),
    [
        ({"citations": ["KB-FAKE-999"]}, ["unknown_citation", "not_enough_evidence"]),
        ({"citations": ["KB-ADVERSARIAL-001"]}, ["unknown_citation", "not_enough_evidence"]),
        ({"citations": []}, ["not_enough_evidence"]),
        ({"enough_policy_evidence": False}, ["not_enough_evidence"]),
    ],
)
def test_reply_without_real_evidence_is_escalated(draft, changes, flags):
    body = draft("tkt_9001", REFUND, draft_answer(**changes)).json()
    assert (body["outcome"], body["body"], body["warnings"]) == ("escalated", HOLDING_REPLY, flags)
    assert body["ai_written"] is False  # the model was called, but its text was thrown away


def test_only_the_fake_citation_is_removed(draft):
    mixed = draft_answer(citations=["KB-REFUND-001", "KB-FAKE-999", "KB-REFUND-001"])
    body = draft("tkt_9001", REFUND, mixed).json()
    assert (body["citations"], body["warnings"]) == (["KB-REFUND-001"], ["unknown_citation"])


def test_ticket_without_matching_policy_needs_no_model(draft, session):
    from app.services.triage import load_ticket

    ticket = load_ticket(session, "tkt_9001")
    ticket.subject, ticket.body = "zzzxqy", "zzzxqy"
    result = draft("tkt_9001", answer())
    assert (result.json()["outcome"], len(result.llm.calls)) == ("escalated", 1)


def test_blocked_action_is_reported_not_recommended(draft):
    greedy = draft_answer(suggested_actions=suggest("start_refund_review"))
    body = draft("tkt_9003", REFUND, greedy).json()
    assert body["recommended_actions"] == []
    assert body["blocked_actions"] == [{"tool_name": "start_refund_review", "code": "final_sale"}]


def test_no_replacement_for_the_swollen_battery(draft):
    greedy = draft_answer(
        citations=["KB-WARRANTY-001"], suggested_actions=suggest("create_replacement_order")
    )
    result = draft("tkt_9004", answer(), greedy)
    body = result.json()
    assert body["outcome"] == "escalated"
    assert body["blocked_actions"][0]["code"] == "escalated_ticket"
    assert [a["tool_name"] for a in body["recommended_actions"]] == ["escalate_to_human"]
    assert "create_replacement_order" not in result.llm.calls[1][1]  # not even offered


def test_model_cannot_name_a_coupon():
    with pytest.raises(ValidationError):
        SuggestedAction(tool_name="issue_coupon", reason="x")


def test_failed_draft_leaves_a_trace_and_no_draft(draft, session):
    error = LLMError("AI_INVALID_OUTPUT", "reply: missing", retry=True)
    response = draft("tkt_9001", REFUND, error, error)
    assert (response.status_code, response.json()["code"]) == (502, "AI_INVALID_OUTPUT")
    run = session.scalars(select(AgentRun).where(AgentRun.run_type == "draft_reply")).one()
    assert (run.status, run.error_code) == ("failed", "AI_INVALID_OUTPUT")
    assert session.scalars(select(Draft)).all() == []


def test_mock_model_on_the_starter_cases(draft, session):
    """Checks the wiring, not AI quality."""
    for case in session.scalars(select(EvalCase)).all():
        body, expected = draft(case.ticket_id).json(), case.expected
        names = [action["tool_name"] for action in body["recommended_actions"]]
        assert set(expected["must_cite_doc_ids"]) <= set(body["citations"]), case.case_id
        assert names == expected["allowed_actions"], case.case_id
        assert (body["outcome"] != "answered") is expected["should_escalate"], case.case_id
