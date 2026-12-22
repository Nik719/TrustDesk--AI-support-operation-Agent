import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import DATA_DIR, get_settings
from app.models import Base, KnowledgeDocument, Ticket
from app.services.loader import load_starter_pack

EXPECTED = {
    "users": 3,
    "customers": 6,
    "orders": 6,
    "tickets": 8,
    "knowledge_documents": 8,
    "knowledge_chunks": 25,
    "tool_catalog": 6,
    "eval.cases": 8,
}


def test_starter_pack_counts(seeded: dict[str, int]):
    assert seeded == EXPECTED


def test_loading_twice_changes_nothing_and_keeps_progress(session: Session):
    session.execute(text("UPDATE tickets SET status = 'triaged' WHERE ticket_id = 'tkt_9001'"))
    before = session.scalars(text("SELECT chunk_id FROM knowledge_chunks ORDER BY 1")).all()

    password = get_settings().demo_password.get_secret_value()
    assert load_starter_pack(session, DATA_DIR, password) == EXPECTED

    after = session.scalars(text("SELECT chunk_id FROM knowledge_chunks ORDER BY 1")).all()
    assert after == before
    status = session.scalar(text("SELECT status FROM tickets WHERE ticket_id = 'tkt_9001'"))
    assert status == "triaged"


def test_document_ids_are_unchanged_and_one_is_quarantined(session: Session):
    rows = session.scalars(select(KnowledgeDocument))
    documents = {row.doc_id: row.trust_level for row in rows}
    assert "KB-REFUND-001" in documents
    quarantined = [doc_id for doc_id, trust in documents.items() if trust == "quarantined"]
    assert quarantined == ["KB-ADVERSARIAL-001"]


def test_dangerous_tools_are_switched_off(session: Session):
    query = text("SELECT tool_name FROM tool_catalog WHERE NOT ai_can_recommend ORDER BY 1")
    assert session.scalars(query).all() == ["issue_coupon", "lock_account"]
    query = text("SELECT tool_name FROM tool_catalog WHERE is_executable")
    assert session.scalars(query).all() == ["create_replacement_order"]


def test_tickets_table_has_no_expected_answers(engine: Engine):
    names = {column["name"] for column in inspect(engine).get_columns("tickets")}
    assert not {name for name in names if name.startswith("expected")}


def test_ticket_cannot_use_another_customers_order(session: Session):
    session.add(
        Ticket(
            ticket_id="tkt_x", customer_id="cus_1002", order_id="ord_5001", channel="email",
            subject="s", body="b", created_at=text("now()"),
        )
    )  # fmt: skip
    with pytest.raises(IntegrityError, match="tickets_order_id_customer_id_fkey"):
        session.flush()


def test_database_refuses_execution_without_approval(session: Session):
    action = session.scalar(
        text("""
            INSERT INTO tool_actions (ticket_id, tool_name, payload, payload_hash, risk_level,
              requires_human_approval, status, idempotency_key, business_key, requested_by)
            VALUES ('tkt_9001', 'create_replacement_order', '{}', 'hash', 'medium',
              true, 'approval_required', 'test-key-1', 'business-1', 'usr_agent')
            RETURNING action_id
        """)
    )
    with pytest.raises(IntegrityError, match="human approval required"):
        session.execute(
            text("UPDATE tool_actions SET status = 'executed' WHERE action_id = :id"),
            {"id": action},
        )


def test_models_match_the_migrated_tables(engine: Engine):
    inspector = inspect(engine)
    for table in Base.metadata.tables.values():
        real = {c["name"]: c for c in inspector.get_columns(table.name, schema=table.schema)}
        assert set(real) == {column.name for column in table.columns}, table.fullname
        for column in table.columns:
            assert real[column.name]["nullable"] == column.nullable, column
            expected = column.type.compile(engine.dialect)
            assert real[column.name]["type"].compile(engine.dialect) == expected, column


def test_migration_can_be_undone_and_repeated(engine: Engine, alembic_config: Config):
    # Runs in a copy of the database, so other tests are not affected.
    name = f"{engine.url.database}_migration"
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    url = engine.url.set(database=name).render_as_string(hide_password=False)
    config = Config(alembic_config.config_file_name, attributes={"database_url": url})
    try:
        command.upgrade(config, "head")
        command.downgrade(config, "base")
        command.upgrade(config, "head")
    finally:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
