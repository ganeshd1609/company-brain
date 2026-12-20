import sqlite3

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.api import operations
from app.audit.store import transaction
from app.core.config import Settings, settings
from app.core.identity import issue, revoke
from app.main import app
from app.retrieval.embeddings import get_client


def test_status_and_redaction(monkeypatch, capsys):
    monkeypatch.setattr(operations, "postgres", lambda: (True, 2))
    monkeypatch.setattr(operations, "graph", lambda: None)
    client = TestClient(app)
    assert client.get("/ready").json() == {"ready": True}
    assert client.get("/api/operations").status_code == 401
    client.headers["Authorization"] = "Bearer " + issue("reader", "viewer")
    assert client.get("/api/operations").status_code == 403
    key = issue("operator", "manager")
    client.headers["Authorization"] = "Bearer " + key
    assert client.get("/api/operations").json()["alerts"]["ingestion_failures"] == 2

    def down():
        raise SQLAlchemyError("secret-marker")

    monkeypatch.setattr(operations, "postgres", down)
    monkeypatch.setattr(operations, "graph", down)
    response = client.get("/api/operations?query=secret-marker")
    assert response.json()["services"] == {"postgres": False, "reviews": True, "neo4j": False}
    assert client.get("/ready").status_code == 503
    assert client.get("/health").status_code == 200
    assert client.get("/api/skills/secret-marker").status_code == 404
    revoke("operator")
    assert client.get("/api/operations").status_code == 401
    output = capsys.readouterr().out + response.text
    assert "secret-marker" not in output and key not in output


def test_pause_and_alerts(monkeypatch):
    client = TestClient(app, headers={"Authorization": "Bearer " + issue("owner", "manager")})
    body = dict(customer_id="CUST-1001", order_id="ORD-18291", refund_amount=75000,
                refund_reason="test", demo=True)
    proposal = client.post("/api/plans/refund", json=body).json()
    path = "/api/plans/" + proposal["plan_id"]
    monkeypatch.setattr(operations.time, "time", lambda: proposal["expires_at"] - 43200)
    assert operations.ledger()["stalled_approvals"] == 1
    monkeypatch.setattr(settings, "WORKFLOWS_ENABLED", False)
    for url, data in [(path + "/sandbox", {"action": "advance", "revision": 0}),
                      (path + "/decision", {"action": "approve"}),
                      ("/api/workflows/process_refund", {"action": "retire", "revision": 0}),
                      ("/api/workflows/simulate", {"percent": 12, "proposed_route": "Sales Manager"}),
                      ("/api/skills/process_refund/compile", {}), ("/api/plans/refund", body)]:
        assert client.post(url, json=data).status_code == 503
    assert client.get(path + "/sandbox").json()["revision"] == 0
    assert client.get("/api/skills").is_success
    monkeypatch.setattr(settings, "WORKFLOWS_ENABLED", True)
    body.update(customer_id="CUST-1002", order_id="ORD-18292", refund_amount=42000)
    plan = client.post("/api/plans/refund", json=body).json()
    url = "/api/plans/" + plan["plan_id"] + "/sandbox"
    for revision, scenario in enumerate(("fail", "timeout")):
        assert client.post(url, json=dict(action="advance", revision=revision, scenario=scenario)).is_success
        assert operations.ledger()["failed_steps"] == 1 - revision
        assert operations.ledger()["uncertain_steps"] == revision
    with transaction() as db, sqlite3.connect(":memory:") as restored:
        db.backup(restored)
        for table in ("plans", "events", "sandbox_events", "identities"):
            sql = f"SELECT * FROM {table} ORDER BY rowid"
            assert restored.execute(sql).fetchall() == list(map(tuple, db.execute(sql)))


def test_staging_defaults(monkeypatch):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, APP_ENV="staging", POSTGRES_PASSWORD="company_brain_dev")
    monkeypatch.setattr(settings, "ALLOW_EXTERNAL_EMBEDDINGS", False)
    with pytest.raises(RuntimeError, match="disabled"):
        get_client()


def test_pilot_keys_are_private_and_single_use(tmp_path):
    import json
    from app.pilot import provision

    target = tmp_path / "keys.json"
    provision(target)
    keys = json.loads(target.read_text())
    assert len(set(keys.values())) == 5
    with pytest.raises(ValueError):
        provision(tmp_path / "other.json")
    with transaction() as db:
        assert db.execute("SELECT count(*) FROM identities WHERE role='manager'").fetchone()[0] == 3
        assert not set(keys.values()).intersection(row[0] for row in db.execute("SELECT digest FROM identities"))
