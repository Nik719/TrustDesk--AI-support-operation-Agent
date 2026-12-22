"""The real adapters talk to a local fake server here. No key is used and nothing is sent out."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Literal

import pytest
from pydantic import BaseModel, ConfigDict, ValidationError

from app.config import Settings
from app.llm import base
from app.llm.base import LLMError, LLMResult, generate_with_retry, to_llm_error
from app.llm.gemini import GeminiClient
from app.llm.groq import GroqClient
from app.services.triage import TriageOutput


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Literal["refund", "shipping"]


GOOD = '{"category": "refund"}'


@pytest.fixture
def server():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            self.server.requests.append(body)
            if self.server.delay.wait(self.server.wait_seconds):
                return
            if "messages" in body:
                message = {"role": "assistant", "content": self.server.text}
                reply = {
                    "id": "x", "object": "chat.completion", "created": 1, "model": "m",
                    "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
                }  # fmt: skip
            else:
                content = [{"type": "text", "text": self.server.text}]
                now = "2026-12-22T00:00:00Z"
                reply = {
                    "id": "x", "status": "completed", "model": "m", "created": now, "updated": now,
                    "steps": [{"type": "model_output", "content": content}],
                    "usage": {
                        "total_input_tokens": 5, "total_output_tokens": 2, "total_tokens": 7,
                    },
                }  # fmt: skip
            if self.server.empty:
                reply |= {"choices": []} if "messages" in body else {"steps": []}
            data = json.dumps(reply if self.server.status == 200 else {"error": {"message": "no"}})
            self.send_response(self.server.status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data.encode())

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.requests, server.status, server.text = [], 200, GOOD
    server.empty = False
    server.delay, server.wait_seconds = threading.Event(), 0
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.delay.set()
    server.shutdown()
    server.server_close()


@pytest.fixture(params=[GeminiClient, GroqClient])
def client(request, server):
    return request.param("fake-key", "m", 5, f"http://127.0.0.1:{server.server_port}")


def call(client):
    return client.generate(system="s", user="u", schema=Answer)


def test_adapter_returns_the_parsed_answer(client, server):
    result = call(client)
    assert (result.value.category, result.input_tokens, result.output_tokens) == ("refund", 5, 2)
    if isinstance(client, GeminiClient):
        assert server.requests[0]["store"] is False


@pytest.mark.parametrize(
    ("status", "code", "retry"),
    [
        (429, "AI_RATE_LIMITED", False),
        (401, "AI_PROVIDER_ERROR", False),
        (400, "AI_PROVIDER_ERROR", True),
        (422, "AI_PROVIDER_ERROR", True),
        (500, "AI_PROVIDER_ERROR", True),
    ],
)
def test_http_errors_are_translated_and_sent_once(client, server, status, code, retry):
    server.status = status
    with pytest.raises(LLMError) as caught:
        call(client)
    assert (caught.value.code, caught.value.retry) == (code, retry)
    assert len(server.requests) == 1  # the SDK's own retries are off


@pytest.mark.parametrize("text", ["", "not json", '{"category": "coupon"}'])
def test_invalid_answers(client, server, text):
    server.text = text
    with pytest.raises(LLMError) as caught:
        call(client)
    assert caught.value.code == "AI_INVALID_OUTPUT"


def test_a_reply_without_any_answer(client, server):
    server.empty = True
    with pytest.raises(LLMError) as caught:
        call(client)
    assert caught.value.code == "AI_INVALID_OUTPUT"


@pytest.mark.parametrize("kind", [GeminiClient, GroqClient])
def test_timeout(server, kind):
    server.wait_seconds = 5
    with pytest.raises(LLMError) as caught:
        call(kind("fake-key", "m", 0.3, f"http://127.0.0.1:{server.server_port}"))
    assert caught.value.code == "AI_TIMEOUT"


class Script:
    provider = model = "script"

    def __init__(self, *steps):
        self.steps, self.prompts = list(steps), []

    def generate(self, *, system, user, schema):
        self.prompts.append(user)
        step = self.steps.pop(0)
        if isinstance(step, LLMError):
            raise step
        return LLMResult(step)


def test_retry_explains_the_mistake(monkeypatch):
    client = Script(
        LLMError("AI_INVALID_OUTPUT", "category: wrong", retry=True), Answer(category="refund")
    )
    assert generate_with_retry(client, system="s", user="u", schema=Answer).value.category
    assert "category: wrong" in client.prompts[1]


def test_never_more_than_two_calls_and_none_after_a_rate_limit(monkeypatch):
    monkeypatch.setattr(base, "RETRY_DELAY_SECONDS", 0)
    timeouts = Script(*[LLMError("AI_TIMEOUT", retry=True)] * 3)
    limited = Script(*[LLMError("AI_RATE_LIMITED")] * 3)
    for client, calls in ((timeouts, 2), (limited, 1)):
        with pytest.raises(LLMError):
            generate_with_retry(client, system="s", user="u", schema=Answer)
        assert len(client.prompts) == calls


def test_schema_suits_groq_strict_mode():
    schema = TriageOutput.model_json_schema()
    assert set(schema["required"]) == set(schema["properties"])
    assert schema["additionalProperties"] is False


def test_provider_without_a_key_stops_at_startup(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "a-private-key")
    with pytest.raises(ValidationError, match=r"GEMINI_API_KEY in \.env") as caught:
        Settings()
    assert "private" not in str(caught.value)


@pytest.mark.parametrize(
    ("body", "name"),
    [
        (
            {"error": {"code": "json_validate_failed", "message": "my card 4111"}},
            "json_validate_failed",
        ),
        ({"type": "invalid_request_error", "message": "my card 4111"}, "invalid_request_error"),
        ({"error": {"code": "my card 4111"}}, "BadRequest"),
        (None, "BadRequest"),
    ],
)
def test_provider_errors_keep_their_name_but_not_their_text(body, name):
    class BadRequest(Exception):
        status_code = 400

    exc = BadRequest()
    exc.body = body
    assert str(to_llm_error(exc)) == f"{name} (status 400)"
