import logging

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.api import actions, auth, documents, evals, runs, tickets
from app.config import get_settings
from app.db import SessionDep
from app.errors import ApiError, install_error_handlers
from app.logs import RequestLogMiddleware, configure_logging
from app.schemas import Health

log = logging.getLogger("trustdesk")


def create_app() -> FastAPI:
    settings = get_settings()  # stop here, with a clear message, if .env is wrong
    configure_logging()

    app = FastAPI(title="TrustDesk API", version="0.1.0")
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.web_origin],
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Request-ID", actions.REPLAY_HEADER],
    )
    app.add_middleware(RequestLogMiddleware)

    api = APIRouter(prefix="/api/v1")

    @api.get("/health", response_model=Health, tags=["health"])
    def health(session: SessionDep) -> Health:
        try:
            session.execute(text("SELECT 1"))
        except OperationalError as exc:
            raise ApiError(
                503, "DATABASE_UNAVAILABLE", "The database isn't reachable. Is Docker running?"
            ) from exc
        return Health()

    api.include_router(auth.router)
    api.include_router(documents.router)
    api.include_router(tickets.router)
    api.include_router(runs.router)
    api.include_router(actions.router)
    api.include_router(evals.router)
    app.include_router(api)
    return app


app = create_app()
