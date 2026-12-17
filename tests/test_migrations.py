"""Миграции Alembic: применяются и откатываются, схема совпадает с моделями, ограничения работают."""
from pathlib import Path

import pytest

pytest.importorskip("alembic")

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import create_engine, inspect, text  # noqa: E402
from sqlalchemy.exc import IntegrityError  # noqa: E402

from app import models  # noqa: E402,F401
from app.database import Base  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.migration


def _config(db_file: Path) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_file}")
    return cfg


def test_upgrade_creates_all_model_tables_and_downgrade_removes_them(tmp_path):
    db_file = tmp_path / "migrations.db"
    cfg = _config(db_file)
    engine = create_engine(f"sqlite:///{db_file}")

    command.upgrade(cfg, "head")
    tables = set(inspect(engine).get_table_names()) - {"alembic_version"}
    assert tables == set(Base.metadata.tables)

    with engine.connect() as connection:
        codes = {row[0] for row in connection.execute(text("SELECT code FROM equipment_statuses"))}
    assert codes == {"available", "maintenance", "out_of_service"}

    command.downgrade(cfg, "0003")
    after_0003 = set(inspect(engine).get_table_names())
    assert "service_requests" not in after_0003 and "approvals" not in after_0003 and "maintenance" in after_0003

    command.downgrade(cfg, "0001")
    assert "maintenance" not in set(inspect(engine).get_table_names())

    command.downgrade(cfg, "base")
    assert set(inspect(engine).get_table_names()) - {"alembic_version"} == set()
    engine.dispose()


def test_migrated_schema_enforces_check_constraints(tmp_path):
    db_file = tmp_path / "constraints.db"
    command.upgrade(_config(db_file), "head")
    engine = create_engine(f"sqlite:///{db_file}")
    insert = text(
        "INSERT INTO reservations (user_id, equipment_id, start_time, end_time, status, created_at) "
        "VALUES (1, 1, :start, :end, :status, '2030-01-01 00:00:00')"
    )
    with engine.begin() as connection:
        connection.execute(insert, {"start": "2030-01-01 10:00:00", "end": "2030-01-01 12:00:00", "status": "pending"})
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(insert, {"start": "2030-01-01 12:00:00", "end": "2030-01-01 10:00:00", "status": "pending"})
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(insert, {"start": "2030-01-01 10:00:00", "end": "2030-01-01 12:00:00", "status": "weird"})
    engine.dispose()


def test_migration_0004_allows_new_status_and_role_and_keeps_data_on_downgrade(tmp_path):
    db_file = tmp_path / "approval.db"
    cfg = _config(db_file)
    command.upgrade(cfg, "head")
    engine = create_engine(f"sqlite:///{db_file}")
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO users (email, password_hash, role, created_at) VALUES ('vr@x.kz', 'h', 'vice_rector', '2030-01-01 00:00:00')"))
        connection.execute(text(
            "INSERT INTO reservations (user_id, equipment_id, start_time, end_time, status, created_at) "
            "VALUES (1, 1, '2030-01-01 10:00:00', '2030-01-01 12:00:00', 'admin_approved', '2030-01-01 00:00:00')"
        ))
    command.downgrade(cfg, "0003")  # данные приводятся к старым значениям, откат не падает
    with engine.connect() as connection:
        assert connection.execute(text("SELECT status FROM reservations")).scalar() == "pending"
        assert connection.execute(text("SELECT role FROM users")).scalar() == "teacher"
    engine.dispose()
