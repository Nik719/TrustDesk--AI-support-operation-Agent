from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash

from app.config import get_settings
from app.db import SessionDep
from app.errors import ApiError
from app.models import User

ALGORITHM = "HS256"
password_hash = PasswordHash.recommended()
DUMMY_HASH = password_hash.hash("not-a-real-password")
bearer = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def check_login(user: User | None, password: str) -> bool:
    # Verify against a dummy hash too, so timing doesn't reveal which usernames exist.
    matches = password_hash.verify(password, user.password_hash if user else DUMMY_HASH)
    return bool(user and user.is_active and matches)


def create_token(user_id: str) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    expires = now + timedelta(minutes=settings.access_token_minutes)
    return jwt.encode(
        {"sub": user_id, "iat": now, "exp": expires},
        settings.jwt_secret.get_secret_value(),
        algorithm=ALGORITHM,
    )


def unauthenticated(detail: str) -> ApiError:
    return ApiError(401, "UNAUTHENTICATED", detail, {"WWW-Authenticate": "Bearer"})


def current_user(token: Annotated[str, Depends(bearer)], session: SessionDep) -> User:
    try:
        claims = jwt.decode(
            token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.InvalidTokenError as exc:
        raise unauthenticated("Your session is not valid. Sign in again.") from exc
    # Read the user each time, so a changed role or a disabled account works at once.
    user = session.get(User, claims["sub"])
    if user is None or not user.is_active:
        raise unauthenticated("Your session is not valid. Sign in again.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_role(*roles: str) -> Callable[[User], User]:
    def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise ApiError(403, "FORBIDDEN", "Your role can't do this.")
        return user

    return check
