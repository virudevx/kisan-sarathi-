"""Tests verifying Alembic initial migration runs cleanly and installs DB safeguards."""

from pathlib import Path

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError


def test_alembic_upgrade_and_downgrade_sqlite(tmp_path, monkeypatch) -> None:
    db_path = tmp_path / "alembic_test.db"
    db_url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "head")

    engine = create_engine(db_url, future=True)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    expected_tables = {
        "farmers",
        "conversations",
        "messages",
        "complaints",
        "evidence",
        "status_events",
        "notifications",
        "admin_users",
        "complaint_sequences",
        "alembic_version",
    }
    assert expected_tables.issubset(tables)

    # Confirm DB trigger installed by Alembic blocks direct official status insert
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO farmers (phone, preferred_lang, created_at) "
                "VALUES ('+919899999999', 'mr', CURRENT_TIMESTAMP)"
            )
        )
        with pytest.raises(IntegrityError):
            conn.execute(
                text(
                    "INSERT INTO complaints (code, farmer_id, category, description, slots, urgency, recommended_channels, status, created_at, updated_at) "
                    "VALUES ('KS-2026-000001', 1, 'PM_KISAN', 'test', '{}', 'LOW', '{}', 'SUBMITTED_OFFICIAL', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                )
            )
    engine.dispose()

    command.downgrade(cfg, "base")
    engine_after = create_engine(db_url, future=True)
    tables_after = set(inspect(engine_after).get_table_names())
    engine_after.dispose()
    assert "complaints" not in tables_after
