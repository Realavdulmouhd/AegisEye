"""The migration chain must build the schema the models describe."""

from __future__ import annotations

from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from alembic import command
from app.database import models  # noqa: F401
from app.database.base import Base

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _config(connection) -> Config:  # type: ignore[no-untyped-def]
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "alembic"))
    config.attributes["connection"] = connection
    return config


def test_migrations_upgrade_match_models_and_downgrade(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'migrations.db'}")

    with engine.begin() as connection:
        command.upgrade(_config(connection), "head")

        # SQLite reports UUID columns with NUMERIC affinity, so column types are
        # not comparable here. Tables, columns, nullability and indexes are.
        context = MigrationContext.configure(connection, opts={"compare_type": False})
        diff = compare_metadata(context, Base.metadata)
        assert diff == []

        indexes = {
            index["name"]: index
            for index in inspect(connection).get_indexes("biometric_templates")
        }
        assert indexes["uq_biometric_templates_active_reference_hash"]["unique"]

        command.downgrade(_config(connection), "base")

        assert set(inspect(connection).get_table_names()) == {"alembic_version"}

    engine.dispose()
