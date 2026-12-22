"""Alembic entry point. The database URL comes from the app settings, not alembic.ini."""

from alembic import context

from app.config import get_settings
from app.db import make_engine

if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported. Connect to a database.")

url = context.config.attributes.get("database_url") or get_settings().database_url

with make_engine(url).connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
