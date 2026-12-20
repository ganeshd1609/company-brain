"""Single-host review ledger. Snapshots and events are immutable."""

import sqlite3
from contextlib import closing, contextmanager
from functools import lru_cache
from pathlib import Path

from app.core.config import settings


@lru_cache
def initialize(path: Path):
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS identities (
                name TEXT PRIMARY KEY, role TEXT NOT NULL, digest TEXT UNIQUE
            );
            CREATE TABLE IF NOT EXISTS skill_changes (
                skill TEXT NOT NULL, revision INTEGER NOT NULL, actor TEXT NOT NULL,
                action TEXT NOT NULL, state TEXT NOT NULL, snapshot TEXT NOT NULL,
                source TEXT NOT NULL, at INTEGER NOT NULL, PRIMARY KEY(skill, revision)
            );
            CREATE TABLE IF NOT EXISTS workflow_records (
                id TEXT PRIMARY KEY, actor TEXT NOT NULL, kind TEXT NOT NULL,
                result TEXT NOT NULL, at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS plans (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES identities(name),
                series TEXT NOT NULL, version INTEGER NOT NULL, snapshot TEXT NOT NULL,
                created INTEGER NOT NULL, expires INTEGER,
                UNIQUE(owner, series, version)
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY, plan_id TEXT NOT NULL REFERENCES plans(id),
                state TEXT NOT NULL, actor TEXT NOT NULL, role TEXT NOT NULL,
                at INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS events_plan ON events(plan_id, id);
            CREATE TABLE IF NOT EXISTS sandbox_events (
                plan_id TEXT NOT NULL REFERENCES plans(id), revision INTEGER NOT NULL,
                tool TEXT NOT NULL, action TEXT NOT NULL, state TEXT NOT NULL,
                detail TEXT NOT NULL, actor TEXT NOT NULL, role TEXT NOT NULL,
                at INTEGER NOT NULL, PRIMARY KEY(plan_id, revision)
            );
            CREATE TABLE IF NOT EXISTS sandbox_receipts (
                order_id TEXT NOT NULL, tool TEXT NOT NULL,
                plan_id TEXT NOT NULL REFERENCES plans(id), receipt TEXT NOT NULL,
                PRIMARY KEY(order_id, tool)
            );
        """)
        for table in ("skill_changes", "workflow_records", "plans", "events", "sandbox_events", "sandbox_receipts"):
            for action in ("UPDATE", "DELETE"):
                db.execute(f"""
                    CREATE TRIGGER IF NOT EXISTS deny_{table}_{action}
                    BEFORE {action} ON {table}
                    BEGIN SELECT RAISE(ABORT, 'Immutable review record'); END
                """)


@contextmanager
def transaction(write=False):
    path = settings.REVIEW_DB
    initialize(path)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        if write:
            db.execute("BEGIN IMMEDIATE")
        with db:
            yield db
    finally:
        db.close()
