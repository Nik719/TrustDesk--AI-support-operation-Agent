import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import Depends
from sqlalchemy import event, text

from app.config import get_settings
from app.security import current_user, require_role

API = "/api/v1"


def test_health_needs_no_login(client):
    response = client.get(f"{API}/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})
    assert response.headers["x-request-id"].startswith("req_")


def test_every_other_endpoint_needs_a_token(client):
    public = {f"{API}/health", f"{API}/auth/login"}
    ids = {"ticket_id": "tkt_9001", "run_id": uuid.uuid4(), "action_id": uuid.uuid4()} | {
        "eval_run_id": uuid.uuid4()
    }
    checked = 0
    for path, operations in client.app.openapi()["paths"].items():
        if path in public:
            continue
        for method in operations:
            response = client.request(method.upper(), path.format(**ids))
            assert response.status_code == 401, path
            assert response.json()["code"] == "UNAUTHENTICATED"
            checked += 1
    assert checked >= 16


def test_login_and_me(client, login):
    response = client.get(f"{API}/auth/me", headers=login("manager.demo"))
    assert response.json() == {
        "user_id": "usr_manager",
        "username": "manager.demo",
        "role": "support_manager",
    }


def test_unknown_user_and_wrong_password_look_the_same(client):
    replies = []
    for username in ("agent.demo", "nobody"):
        form = {"username": username, "password": "wrong"}
        response = client.post(f"{API}/auth/login", data=form)
        assert response.status_code == 401
        replies.append({k: v for k, v in response.json().items() if k != "request_id"})
    assert replies[0] == replies[1]


@pytest.mark.parametrize("problem", ["expired", "wrong key", "no expiry", "unsigned", "garbage"])
def test_bad_tokens_are_refused(client, seeded, problem):
    secret = get_settings().jwt_secret.get_secret_value()
    now = datetime.now(UTC)
    claims = {"sub": "usr_agent", "exp": now + timedelta(minutes=5)}
    tokens = {
        "expired": jwt.encode(claims | {"exp": now - timedelta(seconds=1)}, secret, "HS256"),
        "wrong key": jwt.encode(claims, "x" * 64, "HS256"),
        "no expiry": jwt.encode({"sub": "usr_agent"}, secret, "HS256"),
        "unsigned": jwt.encode(claims, None, "none"),
        "garbage": "abc",
    }
    headers = {"Authorization": f"Bearer {tokens[problem]}"}
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 401


def test_disabled_user_loses_access_at_once(client, login, session):
    headers = login("agent.demo")
    session.execute(text("UPDATE users SET is_active = false WHERE user_id = 'usr_agent'"))
    session.expire_all()
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 401


def test_role_check(client, login):
    @client.app.post("/managers-only", dependencies=[Depends(require_role("support_manager"))])
    def managers_only() -> str:
        return "ok"

    assert client.post("/managers-only", headers=login("manager.demo")).status_code == 200
    refused = client.post("/managers-only", headers=login("agent.demo"))
    assert (refused.status_code, refused.json()["code"]) == (403, "FORBIDDEN")


def test_list_tickets(client, login):
    headers = login("agent.demo")
    body = client.get(f"{API}/tickets", params={"limit": 3}, headers=headers).json()
    assert body["total"] == 8
    assert [t["ticket_id"] for t in body["items"]] == ["tkt_9008", "tkt_9007", "tkt_9006"]

    body = client.get(f"{API}/tickets", params={"status": "resolved"}, headers=headers).json()
    assert body == {"items": [], "total": 0}


def test_list_uses_a_fixed_number_of_queries(client, login, engine):
    headers = login("agent.demo")
    statements = []

    def record(conn, cursor, statement, *args):
        if statement.startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        client.get(f"{API}/tickets", headers=headers)
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert len(statements) <= 3  # user, count, page


def test_open_ticket_with_customer_and_order(client, login):
    body = client.get(f"{API}/tickets/tkt_9001", headers=login("agent.demo")).json()
    assert body["created_at"] == "2026-06-28T10:15:00+05:30"
    assert body["customer"]["tier"] == "gold"
    assert body["order"]["total"] == "8999.00"
    assert body["order"]["eligible_return_until"] == "2026-07-01"
    assert body["order"]["items"][0]["sku"] == "BG-AIRPODS-01"


def test_undelivered_order_has_null_dates(client, login):
    body = client.get(f"{API}/tickets/tkt_9002", headers=login("agent.demo")).json()
    assert body["order"]["delivered_at"] is None


def test_responses_never_contain_expected_answers_or_emails(client, login):
    headers = login("agent.demo")
    texts = [client.get(f"{API}/tickets", headers=headers).text]
    texts += [client.get(f"{API}/tickets/tkt_900{n}", headers=headers).text for n in range(1, 9)]
    for reply in texts:
        assert "tkt_900" in reply
        assert "expected" not in reply
        assert "@example.com" not in reply.replace("newmail@example.com", "")


def test_error_format(client, login):
    headers = login("agent.demo")
    missing = client.get(f"{API}/tickets/nope", headers=headers)
    assert missing.headers["content-type"] == "application/problem+json"
    assert (missing.status_code, missing.json()["code"]) == (404, "NOT_FOUND")
    assert missing.json()["request_id"] == missing.headers["x-request-id"]

    invalid = client.get(f"{API}/tickets", params={"limit": 0}, headers=headers)
    assert (invalid.status_code, invalid.json()["code"]) == (422, "VALIDATION_ERROR")
    assert invalid.json()["errors"][0]["field"] == "query.limit"

    assert client.get("/nothing-here").json()["code"] == "NOT_FOUND"


def test_validation_errors_do_not_echo_the_password(client):
    response = client.post(f"{API}/auth/login", json={"password": "my-secret-password"})
    assert response.status_code == 422
    assert "my-secret-password" not in response.text


def test_unexpected_error_hides_details(client, login):
    def broken():
        raise RuntimeError("secret detail")

    client.app.dependency_overrides[current_user] = broken
    response = client.get(f"{API}/auth/me")
    assert (response.status_code, response.json()["code"]) == (500, "INTERNAL_ERROR")
    assert "secret detail" not in response.text
