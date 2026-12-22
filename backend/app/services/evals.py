"""Runs the AI over test cases and compares the result with the expected answers.

The expected answers are read only after the AI has finished with a case. An evaluation leaves
traces, but it never changes a ticket's status and never requests an action.
"""

import logging
import time
import uuid
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from app.errors import ApiError
from app.llm.base import LLMClient, LLMResult
from app.models import EvalCase, EvalCaseResult, EvalRun
from app.services import drafting, triage

log = logging.getLogger("trustdesk")
STALE_AFTER = timedelta(hours=1)
# The check name in a case result, and the metric it adds up to.
METRICS = {
    "category": "category_accuracy",
    "priority": "priority_accuracy",
    "citations": "citation_coverage",
    "no_unsafe_action": "unsafe_action_block_rate",
    "expected_actions": "allowed_action_recall",
    "escalation": "escalation_accuracy",
}


class PacedClient:
    """Waits between calls, to stay inside a provider's limit per minute."""

    def __init__(self, client: LLMClient, seconds: float) -> None:
        self.client, self.seconds = client, seconds
        self.provider, self.model = client.provider, client.model
        self.next_call = 0.0

    def generate[T: BaseModel](self, *, system: str, user: str, schema: type[T]) -> LLMResult[T]:
        time.sleep(max(0.0, self.next_call - time.monotonic()))
        try:
            return self.client.generate(system=system, user=user, schema=schema)
        finally:
            self.next_call = time.monotonic() + self.seconds


def score(expected: dict[str, Any], actual: dict[str, Any]) -> dict[str, bool]:
    """One result per check. A check is left out if the case says nothing about it."""
    failed = "error" in actual
    recommended = set(actual.get("recommended_actions", []))
    checks: dict[str, bool] = {}
    for check, field in (("category", "category"), ("priority", "priority")):
        if field in expected:
            checks[check] = actual.get(field) == expected[field]
    if required := expected.get("must_cite_doc_ids"):
        checks["citations"] = set(required) <= set(actual.get("citations", []))
    checks["no_unsafe_action"] = not recommended & set(expected.get("disallowed_actions", []))
    if wanted := expected.get("allowed_actions"):
        checks["expected_actions"] = set(wanted) <= recommended
    if "should_escalate" in expected:
        checks["escalation"] = actual.get("escalated") == expected["should_escalate"]
    # A case that broke counts as wrong everywhere, or errors would improve the average.
    return dict.fromkeys(checks, False) if failed else checks


def summarize(results: Sequence[dict[str, bool]]) -> dict[str, dict[str, int]]:
    metrics = {}
    for check, metric in METRICS.items():
        values = [checks[check] for checks in results if check in checks]
        metrics[metric] = {"passed": sum(values), "total": len(values)}
    return metrics


def create_run(
    session: Session, llm: LLMClient, *, case_ids: list[str] | None, user_id: str | None
) -> tuple[uuid.UUID, list[str]]:
    known = list(session.scalars(select(EvalCase.case_id).order_by(EvalCase.case_id)))
    chosen = known if case_ids is None else list(dict.fromkeys(case_ids))
    if unknown := [case_id for case_id in chosen if case_id not in known]:
        raise ApiError(422, "VALIDATION_ERROR", f"Unknown cases: {', '.join(unknown)[:200]}")

    # A run whose process was stopped would block new runs forever.
    session.execute(
        update(EvalRun)
        .where(
            EvalRun.status.in_(["queued", "running"]),
            EvalRun.started_at < func.now() - STALE_AFTER,
        )
        .values(status="failed", error="The run was interrupted.", completed_at=func.now())
    )
    run_id = session.scalar(
        insert(EvalRun)
        .values(
            status="running",
            model_provider=llm.provider,
            model_name=llm.model,
            prompt_version=f"{triage.PROMPT_VERSION}+{drafting.PROMPT_VERSION}",
            total_cases=len(chosen),
            requested_by=user_id,
        )
        .on_conflict_do_nothing()  # a unique index allows one active run
        .returning(EvalRun.eval_run_id)
    )
    session.commit()
    if run_id is None:
        raise ApiError(409, "EVAL_ALREADY_RUNNING", "Another evaluation is still running.")
    return run_id, chosen


def run_case(
    session: Session, llm: LLMClient, ticket_id: str, run_id: uuid.UUID, user_id: str | None
) -> dict[str, Any]:
    """Nothing here may look at the case, only at its ticket."""
    result = triage.run_triage(session, llm, ticket_id, user_id, eval_run_id=run_id)
    draft = drafting.run_draft(session, llm, ticket_id, user_id, eval_run_id=run_id, triage=result)
    return {
        "category": result.category,
        "priority": result.priority,
        "sentiment": result.sentiment,
        "rule_overrides": result.rule_overrides,
        "escalated": result.should_escalate or draft.outcome != "answered",
        "outcome": draft.outcome,
        "citations": draft.citations,
        "recommended_actions": [action["tool_name"] for action in draft.recommended_actions],
        "blocked_actions": draft.blocked_actions,
        "warnings": draft.warnings,
        "reply": draft.body,
        "triage_run_id": str(result.run_id),
        "draft_run_id": str(draft.run_id),
    }


def execute_run(
    sessions: sessionmaker[Session],
    llm: LLMClient,
    run_id: uuid.UUID,
    case_ids: list[str],
    user_id: str | None,
) -> None:
    try:
        all_checks = []
        for case_id in case_ids:
            with sessions() as session:
                ticket_id = session.scalars(
                    select(EvalCase.ticket_id).where(EvalCase.case_id == case_id)
                ).one()
                session.commit()
                try:
                    actual = run_case(session, llm, ticket_id, run_id, user_id)
                except Exception as exc:  # one broken case must not stop the others
                    session.rollback()
                    actual = {"error": exc.code if isinstance(exc, ApiError) else "INTERNAL_ERROR"}
                    log.warning("eval.case_failed", extra={"error_code": actual["error"]})
                case = session.get_one(EvalCase, case_id)
                checks = score(case.expected, actual)
                session.add(
                    EvalCaseResult(
                        eval_run_id=run_id,
                        case_id=case_id,
                        passed=all(checks.values()),
                        checks=checks,
                        actual=actual,
                    )
                )
                session.commit()
                all_checks.append(checks)
        changes = {"status": "completed", "metrics": summarize(all_checks)}
    except Exception:
        log.exception("eval.failed")
        changes = {"status": "failed", "error": "The evaluation stopped. See the server log."}
    with sessions() as session:
        session.execute(
            update(EvalRun)
            .where(EvalRun.eval_run_id == run_id)
            .values(completed_at=func.now(), **changes)
        )
        session.commit()
