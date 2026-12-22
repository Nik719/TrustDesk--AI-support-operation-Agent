import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.db import SessionDep
from app.errors import ApiError
from app.models import ToolAction, User
from app.schemas import ActionIn, ActionOut, DecisionIn
from app.security import CurrentUser, current_user, require_role
from app.services import actions

router = APIRouter(
    prefix="/tool-actions", tags=["tool actions"], dependencies=[Depends(current_user)]
)
Manager = Annotated[User, Depends(require_role("support_manager"))]
REPLAY_HEADER = "Idempotency-Replayed"


@router.post("", response_model=ActionOut, status_code=201)
def request_action(
    request: ActionIn, user: CurrentUser, session: SessionDep, response: Response
) -> ToolAction:
    action, replayed = actions.request_action(
        session,
        user,
        ticket_id=request.ticket_id,
        tool_name=request.tool_name,
        raw_payload=request.payload,
        source_run_id=request.source_run_id,
    )
    if replayed:
        response.status_code = 200
        response.headers[REPLAY_HEADER] = "true"
    return action


@router.get("/{action_id}", response_model=ActionOut)
def get_action(action_id: uuid.UUID, session: SessionDep) -> ToolAction:
    action = session.get(ToolAction, action_id)
    if action is None:
        raise ApiError(404, "NOT_FOUND", "This action doesn't exist.")
    return action


@router.post("/{action_id}/approve", response_model=ActionOut)
def approve(
    action_id: uuid.UUID, decision: DecisionIn, user: Manager, session: SessionDep
) -> ToolAction:
    return actions.decide_action(session, user, action_id, approve=True, reason=decision.reason)


@router.post("/{action_id}/reject", response_model=ActionOut)
def reject(
    action_id: uuid.UUID, decision: DecisionIn, user: Manager, session: SessionDep
) -> ToolAction:
    return actions.decide_action(session, user, action_id, approve=False, reason=decision.reason)


@router.post("/{action_id}/execute", response_model=ActionOut)
def execute(
    action_id: uuid.UUID, user: CurrentUser, session: SessionDep, response: Response
) -> ToolAction:
    action, replayed = actions.execute_action(session, user, action_id)
    if replayed:
        response.headers[REPLAY_HEADER] = "true"
    return action
