import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.models import AgentRun, Approval, ReplacementOrder, Ticket, ToolAction, TriageResult
from app.services import actions

API = "/api/v1"
ORDER = {"order_id": "ord_5001", "sku": "BG-AIRPODS-01", "reason": "Damaged on arrival"}


def body(key="tkt_9001-replacement-1", ticket_id="tkt_9001", **payload):
    return {
        "ticket_id": ticket_id,
        "tool_name": "create_replacement_order",
        "payload": ORDER | {"idempotency_key": key} | payload,
    }


class Api:
    """Signed-in calls as the agent or the manager."""

    def __init__(self, client, login):
        self.client = client
        self.headers = {name: login(f"{name}.demo") for name in ("agent", "manager", "admin")}

    def post(self, path, json=None, user="agent"):
        return self.client.post(f"{API}{path}", json=json, headers=self.headers[user])

    def get(self, path, user="agent"):
        return self.client.get(f"{API}{path}", headers=self.headers[user])

    def triage(self, ticket_id="tkt_9001"):
        assert self.post(f"/tickets/{ticket_id}/triage").status_code == 200

    def request(self, **changes):
        return self.post("/tool-actions", body(**changes))

    def approve(self, action_id, user="manager"):
        return self.post(f"/tool-actions/{action_id}/approve", {"reason": "Photo checked"}, user)


@pytest.fixture
def api(client, login):
    return Api(client, login)


@pytest.fixture
def requested(api):
    api.triage()
    response = api.request()
    assert response.status_code == 201, response.text
    return response.json()["action_id"]


def count(session, model=ReplacementOrder):
    return session.scalar(select(func.count()).select_from(model))


def test_request_approve_execute(api, requested, session):
    action = api.get(f"/tool-actions/{requested}").json()
    assert (action["status"], action["requested_by"]) == ("approval_required", "usr_agent")
    assert api.approve(requested).json()["approval"]["reviewer_id"] == "usr_manager"
    done = api.post(f"/tool-actions/{requested}/execute").json()
    assert done["status"] == "executed"
    assert done["result"]["executed_by"] == "usr_agent"
    replacement = session.scalars(select(ReplacementOrder)).one()
    assert replacement.replacement_id == done["result"]["replacement_id"]
    assert [a["status"] for a in api.get("/tickets/tkt_9001").json()["actions"]] == ["executed"]


def test_the_ticket_list_shows_the_newest_action(api, requested, session):
    def states():
        items = api.get("/tickets", user="manager").json()["items"]
        return {item["ticket_id"]: item["action_status"] for item in items}

    assert states()["tkt_9001"] == "approval_required"
    assert states()["tkt_9002"] is None
    api.post(f"/tool-actions/{requested}/reject", {"reason": "No photo"}, "manager")
    assert states()["tkt_9001"] == "rejected"
    # The whole test is one transaction, so both requests would get the same time.
    earlier = ToolAction.created_at - timedelta(minutes=1)
    session.execute(update(ToolAction).values(created_at=earlier))
    second = api.request(key="tkt_9001-replacement-2").json()["action_id"]
    assert states()["tkt_9001"] == "approval_required"
    api.approve(second)
    assert states()["tkt_9001"] == "approved"
    api.post(f"/tool-actions/{second}/execute")
    assert states()["tkt_9001"] == "executed"


def test_nothing_runs_without_approval(api, requested, session):
    response = api.post(f"/tool-actions/{requested}/execute")
    assert (response.status_code, response.json()["code"]) == (409, "APPROVAL_REQUIRED")
    assert count(session) == 0


@pytest.mark.parametrize("user", ["agent", "admin"])
@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_only_a_manager_decides(api, requested, user, decision):
    path = f"/tool-actions/{requested}/{decision}"
    assert api.post(path, {"reason": "Because"}, user).status_code == 403


def test_nobody_approves_their_own_request(api):
    api.triage()
    action_id = api.post("/tool-actions", body(), "manager").json()["action_id"]
    response = api.approve(action_id)
    assert (response.status_code, response.json()["code"]) == (403, "SELF_APPROVAL")


def test_rejected_is_final_but_a_new_request_is_possible(api, requested, session):
    path = f"/tool-actions/{requested}"
    assert api.post(f"{path}/reject", {"reason": "No photo"}, "manager").status_code == 200
    for response in (api.approve(requested), api.post(f"{path}/execute")):
        assert (response.status_code, response.json()["code"]) == (409, "ACTION_FINAL")
    assert count(session) == 0
    assert api.request(key="second-try-1").status_code == 201


def test_a_decision_needs_a_reason(api, requested):
    path = f"/tool-actions/{requested}/approve"
    assert api.post(path, {"reason": "   "}, "manager").status_code == 422


def test_repeating_a_request_returns_the_same_action(api, requested):
    again = api.request()
    assert (again.status_code, again.json()["action_id"]) == (200, requested)
    assert again.headers["idempotency-replayed"] == "true"


def test_same_key_with_other_content_is_a_conflict(api, requested):
    response = api.request(reason="Something else")
    assert (response.status_code, response.json()["code"]) == (409, "IDEMPOTENCY_CONFLICT")


def test_new_key_for_the_same_item_is_a_duplicate(api, requested):
    api.approve(requested)
    api.post(f"/tool-actions/{requested}/execute")
    response = api.request(key="another-key-1")
    assert (response.status_code, response.json()["code"]) == (409, "DUPLICATE_ACTION")


def test_repeating_the_execution_returns_the_same_result(api, requested, session):
    api.approve(requested)
    first, second = (api.post(f"/tool-actions/{requested}/execute") for _ in range(2))
    assert first.json() == second.json()
    assert "idempotency-replayed" not in first.headers
    assert second.headers["idempotency-replayed"] == "true"
    assert count(session) == 1


def test_triage_comes_first(api):
    response = api.request()
    assert (response.status_code, response.json()["code"]) == (409, "TRIAGE_REQUIRED")


@pytest.mark.parametrize(
    ("ticket_id", "payload", "reason_code"),
    [
        ("tkt_9001", {"order_id": "ord_5006", "sku": "BG-WATCH-04"}, "order_not_on_ticket"),
        ("tkt_9001", {"sku": "BG-WATCH-04"}, "item_not_in_order"),
        ("tkt_9003", {"order_id": "ord_5004", "sku": "BG-SOFT-01"}, "final_sale"),
        ("tkt_9004", {"order_id": "ord_5005", "sku": "BG-TAB-10"}, "escalated_ticket"),
        ("tkt_9008", {"order_id": "ord_5006", "sku": "BG-WATCH-04"}, "category_not_allowed"),
    ],
)
def test_the_gate_runs_again_on_request(api, session, ticket_id, payload, reason_code):
    api.triage(ticket_id)
    response = api.request(ticket_id=ticket_id, **payload)
    assert (response.status_code, response.json()["code"]) == (422, "TOOL_NOT_ALLOWED")
    assert response.json()["reason_code"] == reason_code
    assert count(session, ToolAction) == 0


@pytest.mark.parametrize(
    ("tool_name", "reason_code"),
    [("issue_coupon", "not_executable"), ("lock_account", "not_executable"), ("x", "unknown_tool")],
)
def test_other_tools_cannot_be_requested(api, tool_name, reason_code):
    api.triage()
    response = api.post("/tool-actions", body() | {"tool_name": tool_name})
    assert (response.status_code, response.json()["reason_code"]) == (422, reason_code)


@pytest.mark.parametrize("payload", [{"key": "short"}, {"reason": " "}, {"amount": 5000}])
def test_bad_payloads_are_refused(api, payload):
    api.triage()
    response = api.request(**payload)
    assert (response.status_code, response.json()["code"]) == (422, "VALIDATION_ERROR")
    assert response.json()["errors"][0]["field"].startswith("body.payload.")


def test_source_run_must_belong_to_the_ticket(api):
    api.triage()
    other = api.post("/tickets/tkt_9002/triage").json()["run_id"]
    for run_id in (other, str(uuid.uuid4())):
        response = api.post("/tool-actions", body() | {"source_run_id": run_id})
        assert response.json()["reason_code"] == "unknown_run"


def test_failed_execution_changes_nothing_and_can_be_repeated(api, requested, session, monkeypatch):
    api.approve(requested)

    def broken(session, action):
        raise OperationalError("insert", {}, Exception("connection lost"))

    with monkeypatch.context() as patch:
        patch.setattr(actions, "create_replacement", broken)
        response = api.post(f"/tool-actions/{requested}/execute")
    assert (response.status_code, response.json()["code"]) == (500, "TOOL_EXECUTION_FAILED")
    assert count(session) == 0
    assert api.post(f"/tool-actions/{requested}/execute").json()["status"] == "executed"


def test_approved_content_cannot_be_changed(api, requested, session):
    api.approve(requested)
    with pytest.raises(IntegrityError, match="immutable"):
        session.execute(update(ToolAction).values(payload={"order_id": "ord_5006"}))


@pytest.fixture
def live(engine, seeded):
    """Real sessions and real commits, because one shared session can't show a race."""
    from app.main import create_app

    with TestClient(create_app()) as client:

        def login(username):
            form = {"username": username, "password": "test-password"}
            token = client.post(f"{API}/auth/login", data=form).json()["access_token"]
            return {"Authorization": f"Bearer {token}"}

        try:
            yield Api(client, login)
        finally:
            with engine.begin() as connection:
                for model in (ReplacementOrder, Approval, ToolAction, TriageResult, AgentRun):
                    connection.execute(delete(model))
                connection.execute(update(Ticket).values(status="open"))


def together(call, arguments):
    with ThreadPoolExecutor(20) as pool:
        return list(pool.map(call, arguments))


def test_20_requests_at_once_create_one_action(live, engine):
    live.triage()
    responses = together(lambda _: live.request(), range(20))
    assert sorted(r.status_code for r in responses) == [200] * 19 + [201]
    assert len({r.json()["action_id"] for r in responses}) == 1


def test_20_different_keys_at_once_create_one_action(live, engine):
    live.triage()
    responses = together(lambda n: live.request(key=f"different-{n}"), range(20))
    assert sorted(r.status_code for r in responses) == [201] + [409] * 19
    with Session(engine) as session:
        assert count(session, ToolAction) == 1


def test_20_executions_at_once_create_one_replacement(live, engine):
    live.triage()
    action_id = live.request().json()["action_id"]
    decisions = together(lambda _: live.approve(action_id), range(20))
    assert sorted(r.status_code for r in decisions) == [200] + [409] * 19
    responses = together(lambda _: live.post(f"/tool-actions/{action_id}/execute"), range(20))
    assert {r.status_code for r in responses} == {200}
    assert len({r.json()["result"]["replacement_id"] for r in responses}) == 1
    with Session(engine) as session:
        assert count(session) == 1
