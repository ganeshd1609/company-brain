"""Readiness probes and aggregate diagnostics without customer identifiers."""

import sqlite3
import time

from alembic.script import ScriptDirectory
from fastapi import APIRouter, Depends, Response
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from app.audit.store import transaction
from app.core.config import PROJECT_ROOT, settings
from app.core.database import SessionLocal
from app.core.identity import manager
from app.graph.connection import get_driver
from app.models.database_models import IngestionRun

router = APIRouter(tags=["Operations"])
HEAD = ScriptDirectory(str(PROJECT_ROOT / "backend/alembic")).get_current_head()


def postgres():
    with SessionLocal() as db:
        if db.scalar(text("SELECT version_num FROM alembic_version")) != HEAD:
            return False, None
        run = db.scalar(select(IngestionRun).order_by(IngestionRun.id.desc()).limit(1))
        return True, len(run.failures) if run and run.finished_at else None


def graph():
    with get_driver() as driver:
        driver.verify_connectivity()


def ledger():
    now = int(time.time())
    with transaction(write=True) as db:
        db.execute("UPDATE identities SET role=role WHERE 0")
        pending = db.execute("""
            SELECT count(*) FROM plans p WHERE created <= ? AND expires > ?
            AND (SELECT state FROM events WHERE plan_id=p.id ORDER BY id DESC LIMIT 1)
                ='pending_approval'
        """, (now - 43200, now)).fetchone()[0]
        states = dict(db.execute("""
            SELECT state,count(*) FROM sandbox_events s
            WHERE state IN ('failed','uncertain') AND revision=(
                SELECT max(revision) FROM sandbox_events WHERE plan_id=s.plan_id)
            GROUP BY state
        """))
        return {"stalled_approvals": pending, "failed_steps": states.get("failed", 0),
                "uncertain_steps": states.get("uncertain", 0)}


def report():
    services = {"postgres": False, "neo4j": False, "reviews": False}
    alerts = {"ingestion_failures": None}
    try:
        services["postgres"], alerts["ingestion_failures"] = postgres()
    except SQLAlchemyError:
        pass
    try:
        graph()
        services["neo4j"] = True
    except Exception:
        # Driver diagnostics can contain private connection details.
        pass
    try:
        alerts.update(ledger())
        services["reviews"] = True
    except (OSError, sqlite3.Error):
        pass
    return {"ready": all(services.values()), "services": services, "alerts": alerts,
            "workflows_enabled": settings.WORKFLOWS_ENABLED,
            "embeddings_configured": bool(settings.ALLOW_EXTERNAL_EMBEDDINGS and settings.GEMINI_API_KEY)}


@router.get("/ready")
def ready(response: Response):
    ok = report()["ready"]
    if not ok:
        response.status_code = 503
    return {"ready": ok}


@router.get("/api/operations", dependencies=[Depends(manager)])
def operations():
    return report()
