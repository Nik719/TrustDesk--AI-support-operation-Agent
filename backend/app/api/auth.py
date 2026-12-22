from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from app.db import SessionDep
from app.models import User
from app.schemas import Token, UserOut
from app.security import CurrentUser, check_login, create_token, unauthenticated

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=Token)
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], session: SessionDep) -> Token:
    if "\x00" in form.username:  # PostgreSQL refuses this character
        raise unauthenticated("Wrong username or password.")
    user = session.scalar(select(User).where(User.username == form.username))
    if not check_login(user, form.password) or user is None:
        raise unauthenticated("Wrong username or password.")
    return Token(access_token=create_token(user.user_id))


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user
