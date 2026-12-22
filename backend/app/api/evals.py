import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.db import SessionDep, SessionsDep
from app.errors import ApiError
from app.llm.factory import LLMDep
from app.models import EvalRun, User
from app.schemas import EvalRunIn, EvalRunOut, EvalRunSummary
from app.security import current_user, require_role
from app.services.evals import PacedClient, create_run, execute_run

router = APIRouter(prefix="/eval-runs", tags=["evaluation"], dependencies=[Depends(current_user)])
Admin = Annotated[User, Depends(require_role("admin"))]


@router.post("", response_model=EvalRunSummary, status_code=202)
def start_run(
    request: EvalRunIn,
    user: Admin,
    session: SessionDep,
    sessions: SessionsDep,
    llm: LLMDep,
    background: BackgroundTasks,
) -> EvalRun:
    run_id, case_ids = create_run(session, llm, case_ids=request.case_ids, user_id=user.user_id)
    pause = 0 if llm.provider == "mock" else get_settings().eval_min_interval_seconds
    client = PacedClient(llm, pause)
    background.add_task(execute_run, sessions, client, run_id, case_ids, user.user_id)
    return session.get_one(EvalRun, run_id)


@router.get("", response_model=list[EvalRunSummary])
def list_runs(
    session: SessionDep, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[EvalRun]:
    query = select(EvalRun)
    return list(session.scalars(query.order_by(EvalRun.started_at.desc()).limit(limit)))


@router.get("/{eval_run_id}", response_model=EvalRunOut)
def get_run(eval_run_id: uuid.UUID, session: SessionDep) -> EvalRun:
    run = session.get(EvalRun, eval_run_id, options=[selectinload(EvalRun.results)])
    if run is None:
        raise ApiError(404, "NOT_FOUND", "This evaluation doesn't exist.")
    return run
