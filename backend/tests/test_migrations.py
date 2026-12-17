"""Exercise both upgrade paths in isolated schemas on an opt-in test server."""

import os
from uuid import uuid4

import pytest


@pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="requires disposable PostgreSQL")
@pytest.mark.parametrize("legacy", [False, True])
def test_upgrade(monkeypatch, legacy):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect, text
    from app.core.config import settings
    from app.core.database import Base
    from app.core import init_db

    schema = "test_" + uuid4().hex
    engine = create_engine(settings.DATABASE_URL)
    with engine.begin() as db:
        db.execute(text(f"CREATE SCHEMA {schema}"))
        db.execute(text(f"SET LOCAL search_path TO {schema}, public"))
        if legacy:
            db.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            db.execution_options(schema_translate_map={None: schema})
            monkeypatch.setattr(init_db, "engine", db)
            init_db.init_db()
            db.execute(text(
                "INSERT INTO entities (entity_type, name, created_at) "
                "VALUES ('customer', 'Existing customer', now())"
            ))
        config = Config("alembic.ini")
        config.attributes["connection"] = db
        config.attributes["version_table_schema"] = schema
        command.upgrade(config, "head")
        inspector = inspect(db)
        assert set(Base.metadata.tables) <= set(inspector.get_table_names(schema=schema))
        columns = inspector.get_multi_columns(schema=schema)
        for name, table in Base.metadata.tables.items():
            assert {c.name for c in table.columns} == {
                c["name"] for c in columns[(schema, name)]
            }
        assert db.scalar(text("SELECT '[1,2]'::vector <-> '[1,2]'::vector")) == 0
        if legacy:
            assert db.scalar(text("SELECT name FROM entities")) == "Existing customer"
        db.rollback()
    engine.dispose()
