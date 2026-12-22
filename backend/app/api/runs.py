import uuid

from fastapi import APIRouter, Depends

from app.db import SessionDep
from app.errors import ApiError
from app.models import AgentRun
from app.schemas import AgentRunOut
from app.security import current_user

router = APIRouter(prefix="/agent-runs", tags=["agent runs"], dependencies=[Depends(current_user)])


@router.get("/{run_id}", response_model=AgentRunOut)
def get_run(run_id: uuid.UUID, session: SessionDep) -> AgentRun:
    run = session.get(AgentRun, run_id)
    if run is None:
        raise ApiError(404, "NOT_FOUND", "This run doesn't exist.")
    return run
