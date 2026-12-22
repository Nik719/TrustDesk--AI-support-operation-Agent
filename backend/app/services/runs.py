"""The trace of one AI run. Every run ends as finished or failed, also when something breaks."""

import logging
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.llm.base import LLMError
from app.models import AgentRun

log = logging.getLogger("trustdesk")
AI_ERRORS = {
    "AI_TIMEOUT": (504, "The AI model took too long. Try again."),
    "AI_RATE_LIMITED": (503, "The AI model's usage limit is reached. Try again later."),
    "AI_PROVIDER_ERROR": (502, "The AI model isn't available. Try again later."),
    "AI_INVALID_OUTPUT": (502, "The AI model gave an unusable answer. Try again."),
}
type Finish = Callable[[str], None]


@contextmanager
def recorded_run(
    session: Session, *, input_flags: Sequence[str], **fields: Any
) -> Iterator[tuple[AgentRun, Finish]]:
    """Save the run first, then yield it with a function that marks it as finished.

    The first commit also gives the database connection back to the pool. A model call can take
    many seconds, and a handful of waiting calls would otherwise use up every connection.
    """
    started = time.perf_counter()
    guardrails = {"input_flags": list(input_flags), "output_flags": [], "passed": False}
    run = AgentRun(status="running", guardrail_results=guardrails, **fields)
    session.add(run)
    session.commit()

    def finish(status: str) -> None:
        run.status = status
        run.latency_ms = round((time.perf_counter() - started) * 1000)
        run.completed_at = func.now()

    try:
        yield run, finish
    except Exception as exc:
        session.rollback()
        run.error_code = exc.code if isinstance(exc, LLMError) else "INTERNAL_ERROR"
        finish("failed")
        session.commit()
        extra = {"run_id": str(run.run_id), "error_code": run.error_code}
        if isinstance(exc, LLMError):
            extra["reason"] = str(exc)
        log.warning("run.failed", extra=extra)
        if isinstance(exc, LLMError):
            status, detail = AI_ERRORS[exc.code]
            raise ApiError(status, exc.code, detail) from exc
        raise
