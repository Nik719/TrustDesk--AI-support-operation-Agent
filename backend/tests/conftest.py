"""Tests use their own database, `<name>_test`, on the same server. They never touch your data."""

import os
from collections.abc import Callable, Iterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.orm import Session

from app.config import DATA_DIR, ROOT, get_settings

PASSWORD = "test-password"

development_url = make_url(get_settings().database_url)
test_url = development_url.set(database=f"{development_url.database}_test")
os.environ["DATABASE_URL"] = test_url.render_as_string(hide_password=False)
os.environ["DEMO_PASSWORD"] = PASSWORD
os.environ["LLM_PROVIDER"] = "mock"  # tests never use a real key or quota
get_settings.cache_clear()


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    return Config(ROOT / "backend" / "alembic.ini")


@pytest.fixture(scope="session")
def engine(alembic_config: Config) -> Iterator[Engine]:
    from app.db import get_engine

    admin = create_engine(development_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{test_url.database}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{test_url.database}"'))
    admin.dispose()
    command.upgrade(alembic_config, "head")
    yield get_engine()
    get_engine().dispose()


@pytest.fixture(scope="session")
def seeded(engine: Engine) -> dict[str, int]:
    from app.services.loader import load_starter_pack

    with Session(engine) as session:
        return load_starter_pack(session, DATA_DIR, PASSWORD)


@pytest.fixture
def session(engine: Engine, seeded: dict[str, int]) -> Iterator[Session]:
    """A session whose changes, even committed ones, are undone after the test."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    from app.db import get_session
    from app.main import create_app

    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def login(client: TestClient) -> Callable[[str], dict[str, str]]:
    def headers(username: str) -> dict[str, str]:
        response = client.post(
            "/api/v1/auth/login", data={"username": username, "password": PASSWORD}
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return headers
