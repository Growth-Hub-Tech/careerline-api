"""The migration on a real Postgres: it creates exactly what the models describe, and it can be
undone and redone."""

from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import text

from app.models.models import Base

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_the_migrated_database_matches_the_models(database):
    with database.connect() as conn:
        context = MigrationContext.configure(
            conn, opts={"compare_type": True, "compare_server_default": True}
        )
        assert compare_metadata(context, Base.metadata) == []


def test_the_migration_can_be_undone_and_redone(database):
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(REPO_ROOT / "migrations"))
    try:
        command.downgrade(config, "base")
        with database.connect() as conn:
            tables = conn.execute(
                text(
                    "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
                )
            ).scalar_one()
            enum_types = conn.execute(
                text("SELECT count(*) FROM pg_type WHERE typtype = 'e'")
            ).scalar_one()
        assert (tables, enum_types) == (0, 0)
    finally:
        command.upgrade(config, "head")


def test_unique_organisation_names_stop_on_existing_clashes_and_backfill(database):
    """2c219a338d5b lists organisations that already share a name instead of renaming any."""
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(REPO_ROOT / "migrations"))
    try:
        command.downgrade(config, "860fc69a50bb")
        with database.begin() as conn:
            conn.execute(text("INSERT INTO organisations (name) VALUES ('Acme'), ('  ACME ')"))
            conn.execute(
                text(
                    "INSERT INTO learner (full_name, email, learner_status) "
                    "VALUES ('Olu', 'olu@example.com', 'ACTIVE')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO organisation_members (organisation_id, learner_id, role) "
                    "SELECT 1, learner_id, 'owner' FROM learner"
                )
            )
        with pytest.raises(RuntimeError, match="Rename them"):
            command.upgrade(config, "head")
        with database.begin() as conn:
            conn.execute(text("UPDATE organisations SET name = 'Globex' WHERE id = 2"))
        command.upgrade(config, "head")
        with database.connect() as conn:
            names = conn.execute(
                text("SELECT name_normalized FROM organisations ORDER BY id")
            ).scalars()
            assert list(names) == ["acme", "globex"]
            kind = conn.execute(text("SELECT account_kind FROM learner")).scalar_one()
            assert kind == "organisation"
    finally:
        command.upgrade(config, "head")
