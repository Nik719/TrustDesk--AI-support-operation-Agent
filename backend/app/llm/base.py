"""What the rest of the app knows about a model. Only files in llm/ may import a provider SDK."""

import re
import time
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ValidationError

ErrorCode = Literal["AI_TIMEOUT", "AI_RATE_LIMITED", "AI_PROVIDER_ERROR", "AI_INVALID_OUTPUT"]
RETRY_DELAY_SECONDS = 1.0


@dataclass(frozen=True)
class LLMResult[T: BaseModel]:
    value: T
    input_tokens: int | None = None
    output_tokens: int | None = None


class LLMError(Exception):
    def __init__(self, code: ErrorCode, message: str = "", *, retry: bool = False) -> None:
        super().__init__(message or code)
        self.code, self.retry = code, retry


class LLMClient(Protocol):
    provider: str
    model: str

    def generate[T: BaseModel](self, *, system: str, user: str, schema: type[T]) -> LLMResult[T]:
        """Make one call. Raise LLMError if it fails."""
        ...


def error_name(exc: Exception) -> str:
    """The provider's short name for the error, never its message, which can quote the ticket."""
    body = getattr(exc, "body", None)
    error = body.get("error", body) if isinstance(body, dict) else None
    if isinstance(error, dict):
        for value in (error.get("code"), error.get("type")):
            if isinstance(value, str) and re.fullmatch(r"[A-Za-z_]{1,60}", value):
                return value
    return type(exc).__name__


def to_llm_error(exc: Exception) -> LLMError:
    """Both SDKs name their timeout APITimeoutError and set status_code on HTTP errors."""
    if type(exc).__name__ == "APITimeoutError":
        return LLMError("AI_TIMEOUT", retry=True)
    status = getattr(exc, "status_code", None)
    if status == 429:
        return LLMError("AI_RATE_LIMITED")
    # No status means the connection failed. Groq also answers 400 or 422 when the model's own
    # output was unusable, so those get a second try. Repeating a 401 or 403 can't help.
    retry = status in {None, 400, 422} or status >= 500
    return LLMError("AI_PROVIDER_ERROR", f"{error_name(exc)} (status {status})", retry=retry)


def parse[T: BaseModel](text: str | None, schema: type[T]) -> T:
    try:
        return schema.model_validate_json(text or "")
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(map(str, error['loc'])) or 'output'}: {error['msg']}"
            for error in exc.errors()[:5]
        )
        raise LLMError("AI_INVALID_OUTPUT", problems[:500], retry=True) from exc


def generate_with_retry[T: BaseModel](
    client: LLMClient, *, system: str, user: str, schema: type[T]
) -> LLMResult[T]:
    """At most two calls. The second one tells the model what was wrong with its output."""
    try:
        return client.generate(system=system, user=user, schema=schema)
    except LLMError as error:
        if not error.retry:
            raise
        if error.code == "AI_INVALID_OUTPUT":
            user += f"\n\nYour last output was not valid ({error}). Return only valid JSON."
        else:
            time.sleep(RETRY_DELAY_SECONDS)
    return client.generate(system=system, user=user, schema=schema)
