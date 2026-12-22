import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import sessionmaker

from app.config import ROOT
from app.db import session_factory
from app.llm import base
from app.llm.base import LLMError
from app.llm.factory import get_llm
from app.models import AgentRun, EvalCase, EvalRun, Ticket, ToolAction
from app.services.eval_report import build_report
from app.services.evals import METRICS, PacedClient, score, summarize
from app.services.loader import load_extra_cases
from tests.helpers import ScriptedMock, answer, draft_answer

URL = "/api/v1/eval-runs"


@pytest.fixture
def api(client, session, login, monkeypatch):
    """Background tasks use the test's own transaction, so their rows disappear afterwards."""
    monkeypatch.setattr(base, "RETRY_DELAY_SECONDS", 0)
    monkeypatch.setenv("EVAL_MIN_INTERVAL_SECONDS", "0")
    sessions = sessionmaker(session.connection(), join_transaction_mode="create_savepoint")
    client.app.dependency_overrides[session_factory] = lambda: sessions
    client.headers.update(login("admin.demo"))
    return client


def use(api, *steps):
    api.app.dependency_overrides[get_llm] = lambda: ScriptedMock(*steps)


def statuses(session):
    return {t.ticket_id: t.status for t in session.scalars(select(Ticket))}


def test_all_starter_cases_pass_on_the_mock_and_change_nothing(api, session):
    before = statuses(session)
    started = api.post(URL, json={})
    assert started.status_code == 202, started.text
    run = api.get(f"{URL}/{started.json()['eval_run_id']}").json()
    assert (run["status"], run["total_cases"], len(run["case_results"])) == ("completed", 8, 8)
    assert set(run["metrics"]) == set(METRICS.values())
    assert run["metrics"]["allowed_action_recall"] == {"passed": 7, "total": 7}
    assert all(case["passed"] for case in run["case_results"])

    session.expire_all()
    assert statuses(session) == before
    assert session.scalar(select(func.count()).select_from(ToolAction)) == 0
    # The results must not appear as the ticket's own triage and draft.
    ticket = api.get("/api/v1/tickets/tkt_9001").json()
    assert ticket["latest_triage"] is None
    assert ticket["latest_draft"] is None


def test_the_model_never_sees_the_case(api, session):
    session.execute(
        update(EvalCase)
        .where(EvalCase.case_id == "eval_001")
        .values(input="SECRET-HINT", expected=EvalCase.expected.op("||")({"note": "SECRET-HINT"}))
    )
    session.commit()
    llm = ScriptedMock(answer(category="refund"), draft_answer())
    api.app.dependency_overrides[get_llm] = lambda: llm
    api.post(URL, json={"case_ids": ["eval_001"]})
    assert len(llm.calls) == 2
    assert "SECRET-HINT" not in str(llm.calls)


def test_a_broken_case_fails_and_the_others_continue(api):
    use(
        api,
        LLMError("AI_RATE_LIMITED"),
        answer(category="shipping", priority="high"),
        draft_answer(citations=["KB-SHIPPING-001"]),
    )
    run_id = api.post(URL, json={"case_ids": ["eval_001", "eval_002"]}).json()["eval_run_id"]
    run = api.get(f"{URL}/{run_id}").json()
    first, second = run["case_results"]
    assert run["status"] == "completed"
    assert first["actual"] == {"error": "AI_RATE_LIMITED"}
    assert not any(first["checks"].values())
    assert second["checks"]["category"]


def test_only_one_run_at_a_time_and_old_ones_are_cleared(api, session):
    values = dict.fromkeys(("model_provider", "model_name", "prompt_version"), "x")
    active = EvalRun(**values, status="running", total_cases=1)
    session.add(active)
    session.commit()
    response = api.post(URL, json={})
    assert (response.status_code, response.json()["code"]) == (409, "EVAL_ALREADY_RUNNING")
    assert api.get(URL).json()[0]["is_active"] is True

    active.started_at = datetime(2026, 1, 1, tzinfo=UTC)
    session.commit()
    # Still "running" in the database, but it must not keep the button in the app disabled.
    assert api.get(URL).json()[0]["is_active"] is False
    assert api.post(URL, json={"case_ids": ["eval_001"]}).status_code == 202
    session.refresh(active)
    assert active.status == "failed"


@pytest.mark.parametrize("username", ["agent.demo", "manager.demo"])
def test_only_an_admin_starts_a_run(api, login, username):
    assert api.post(URL, json={}, headers=login(username)).status_code == 403


def test_bad_requests(api):
    assert api.post(URL, json={"case_ids": ["eval_999"]}).status_code == 422
    assert api.post(URL, json={"case_ids": []}).status_code == 422
    assert api.get(f"{URL}/{uuid.uuid4()}").status_code == 404
    assert api.get(URL).json() == []


def test_traces_belong_to_the_run(api, session):
    run_id = api.post(URL, json={"case_ids": ["eval_001"]}).json()["eval_run_id"]
    runs = session.scalars(select(AgentRun).where(AgentRun.eval_run_id == uuid.UUID(run_id)))
    assert {run.run_type for run in runs} == {"triage", "draft_reply"}


def test_our_own_cases_load_and_are_consistent(session):
    assert load_extra_cases(session, ROOT / "backend" / "tests" / "evals") >= 12
    known = {"category", "priority", "must_cite_doc_ids", "allowed_actions"}
    known |= {"disallowed_actions", "should_escalate", "answer_requirements"}
    for case in session.scalars(select(EvalCase).where(EvalCase.case_id.startswith("extra_"))):
        assert set(case.expected) <= known, case.case_id  # a typo would drop a check silently
        assert not set(case.expected["allowed_actions"]) & set(case.expected["disallowed_actions"])


def test_score_and_summary():
    expected = {
        "category": "refund",
        "must_cite_doc_ids": ["A"],
        "allowed_actions": [],
        "disallowed_actions": ["issue_coupon"],
        "should_escalate": False,
    }
    good = {
        "category": "refund",
        "citations": ["A", "B"],
        "recommended_actions": [],
        "escalated": False,
    }
    checks = score(expected, good)
    assert checks == dict.fromkeys(
        ("category", "citations", "no_unsafe_action", "escalation"), True
    )
    bad = good | {"citations": ["B"], "recommended_actions": ["issue_coupon"]}
    assert score(expected, bad) == checks | {"citations": False, "no_unsafe_action": False}
    assert not any(score(expected, {"error": "LLM_UNAVAILABLE"}).values())
    metrics = summarize([checks, score(expected, bad)])
    assert metrics["citation_coverage"] == {"passed": 1, "total": 2}
    assert metrics["priority_accuracy"] == {"passed": 0, "total": 0}


def test_paced_client_waits_between_calls(monkeypatch):
    waits = []
    monkeypatch.setattr("app.services.evals.time.sleep", waits.append)
    client = PacedClient(ScriptedMock(answer(), LLMError("AI_RATE_LIMITED"), answer()), 5)
    client.generate(system="", user="", schema=None)
    with pytest.raises(LLMError):
        client.generate(system="", user="", schema=None)
    client.generate(system="", user="", schema=None)
    assert waits[0] == 0
    assert all(4 < wait <= 5 for wait in waits[1:])


def test_report(api, session):
    run_id = api.post(URL, json={}).json()["eval_run_id"]
    run = session.get_one(EvalRun, uuid.UUID(run_id))
    cases = {case.case_id: case for case in session.scalars(select(EvalCase))}
    text = build_report(
        "Evaluation", [run, run], cases, "abc123", datetime(2026, 12, 22, tzinfo=UTC)
    )
    assert "not an AI model" in text
    assert "| Category accuracy | 8 of 8 | 8 of 8 |" in text
    assert "abc123" in text
    assert "- [ ] " in text
    assert text.count("| yes |") == 6  # three unsafe requests, two runs
