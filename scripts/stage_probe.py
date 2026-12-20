"""Run via compose exec -T web python - before and after restoring a cold snapshot."""

import hashlib
import json
import os

import httpx
from sqlalchemy import text

from app.audit.store import transaction
from app.core.database import SessionLocal
from app.graph.connection import get_driver


def fingerprint(rows):
    values = sorted(json.dumps(list(row), default=str, sort_keys=True) for row in rows)
    assert values
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


with httpx.Client(base_url="http://127.0.0.1:8000", timeout=15) as client:
    assert "Company Brain" in client.get("/").raise_for_status().text
    assert client.get("/ready").raise_for_status().json()["ready"]
    assert client.get("/api/operations").status_code == 401
    client.headers["Authorization"] = "Bearer " + os.environ["PROBE_KEY"]
    status = client.get("/api/operations").raise_for_status().json()
    assert not status["embeddings_configured"] and status["alerts"]["ingestion_failures"] == 0
    assert client.get("/api/knowledge/orders/ORD-18291").raise_for_status().json()["policy_id"] == "TM-REFUND-001"
    assert len(client.get("/api/knowledge/documents").raise_for_status().json()["documents"]) == 4
    if os.environ.get("SEED_PROBE"):
        proposal = client.post("/api/plans/refund", json={
            "customer_id": "CUST-1002", "order_id": "ORD-18292", "refund_reason": "Pilot",
            "refund_amount": 42000, "demo": True}).raise_for_status().json()
        url = "/api/plans/" + proposal["plan_id"] + "/sandbox"
        result = client.post(url, json={"action": "advance", "revision": 0}).raise_for_status().json()
        assert len(result["receipts"]) == 1
        client.post("/api/workflows/discount_approval", json={
            "action": "propose", "revision": 0, "step": "Check demo route"}).raise_for_status()
        client.post("/api/workflows/simulate", json={
            "percent": 15, "proposed_route": "Sales Manager"}).raise_for_status()

summary = {}
with transaction() as db:
    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    for table in ("plans", "events", "identities", "sandbox_events", "sandbox_receipts",
                  "skill_changes", "workflow_records"):
        summary[table] = fingerprint(db.execute(f"SELECT * FROM {table}"))
with SessionLocal() as db:
    for table in ("documents", "document_chunks", "ingestion_runs", "alembic_version"):
        summary[table] = fingerprint(db.execute(text(f"SELECT * FROM {table}")))
with get_driver() as driver, driver.session() as session:
    summary["nodes"] = fingerprint(session.run("MATCH (n) RETURN labels(n), properties(n)"))
    summary["edges"] = fingerprint(session.run(
        "MATCH (n)-[r]->(m) RETURN n.id, type(r), properties(r), m.id"))
print(json.dumps(summary, sort_keys=True))
