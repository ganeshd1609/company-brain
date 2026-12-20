from concurrent.futures import ThreadPoolExecutor
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.audit import reviews, store
from app.core.identity import issue, revoke
from app.main import app
from app.services import techmart_service
from app.policies import refund_evidence


REQUEST = dict(customer_id="CUST-1001", order_id="ORD-18291", refund_amount="75000",
               refund_reason="private reason", demo=True)


def login(name, role):
    return TestClient(app, headers={"Authorization": "Bearer " + issue(name, role)})


def submit(client, **changes):
    response = client.post("/api/plans/refund", json={**REQUEST, **changes})
    assert response.status_code == 200
    return "/api/plans/" + response.json()["plan_id"]


def decide(client, path, action="approve"):
    return client.post(path + "/decision", json={"action": action})


def test_access():
    anon = TestClient(app)
    for url in ("/api/skills", "/api/knowledge/documents", "/api/plans", "/api/me"):
        assert anon.get(url).status_code == 401
    assert anon.post("/api/plans/refund", json=REQUEST).status_code == 401
    assert anon.get("/api/me", headers={"Authorization": "Bearer forged"}).status_code == 401
    viewer = login("reader", "viewer")
    assert viewer.get("/api/skills").status_code == 200
    assert viewer.post("/api/plans/refund", json=REQUEST).status_code == 403
    agent = login("bot", "agent")
    path = submit(agent)
    assert agent.post("/api/skills/process_refund/compile").status_code == 403
    assert decide(agent, path).status_code == 403
    other = login("other", "requester")
    assert other.get(path).status_code == 404
    assert other.get("/api/plans").json()["plans"] == []
    revoke("bot")
    assert agent.get(path).status_code == 401


def test_self_approval_forgery_and_race():
    owner = login("first", "manager")
    path = submit(owner)
    assert decide(owner, path).status_code == 403
    managers = [login("second", "manager"), login("third", "manager")]
    assert managers[0].post(path + "/decision", json={
        "action": "approve", "actor": "someone", "refund_amount": 1
    }).status_code == 422
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda mgr: decide(mgr, path).status_code, managers))
    assert sorted(results) == [200, 409]
    assert decide(managers[0], path, "reject").status_code == 409
    assert owner.get(path).json()["state"] == "approved"


def test_reopen_append_only_and_redaction(caplog):
    owner = login("user", "requester")
    manager = login("reviewer", "manager")
    path = submit(owner)
    assert decide(manager, path, "reject").status_code == 200
    store.initialize.cache_clear()
    reopened = TestClient(app, headers=dict(owner.headers))
    plan = reopened.get(path).json()
    assert plan["snapshot"]["policy"]["version"] == "2.1"
    assert plan["snapshot"]["steps"][-1]["status"] == "awaiting_approval"
    assert plan["steps"][-1]["status"] == "declined"
    assert [e["state"] for e in plan["history"]] == ["pending_approval", "declined"]
    assert [e["actor"] for e in plan["history"]] == ["user", "reviewer"]
    for secret in (REQUEST["refund_reason"], owner.headers["authorization"]):
        assert secret not in str(plan["history"]) and secret not in caplog.text
    for sql in ("DELETE FROM events", "UPDATE plans SET snapshot='{}'"):
        with pytest.raises(sqlite3.IntegrityError), store.transaction(True) as db:
            db.execute(sql)


def test_versions_and_timeouts(monkeypatch):
    owner = login("owner", "requester")
    mgr = login("mgr", "manager")
    first = submit(owner)
    assert decide(mgr, first).status_code == 200
    second = submit(owner, refund_reason="new proposal")
    assert owner.get(first).json()["state"] == "superseded"
    assert owner.get(second).json()["plan_version"] == 2
    expires = owner.get(second).json()["expires_at"]
    monkeypatch.setattr(reviews, "now", lambda: expires)
    assert decide(mgr, second).status_code == 409
    assert owner.get(second).json()["state"] == "expired"
    third = submit(owner)
    assert decide(mgr, third, "expire").json()["state"] == "expired"
    assert mgr.get("/api/plans?pending=true").json()["plans"] == []


@pytest.mark.parametrize("field", ["amount", "customer_id", "order_id", "skill", "policy"])
def test_evidence_drift(field, monkeypatch):
    owner = login("user", "requester")
    manager = login("mgr", "manager")
    path = submit(owner)
    assert decide(manager, path).json()["state"] == "approved"
    if field == "policy":
        monkeypatch.setattr(refund_evidence, "POLICY_DIGEST", "changed")
    elif field == "skill":
        from app.services import refund_workflow
        skill = refund_workflow.load_skill("process_refund")
        monkeypatch.setattr(refund_workflow, "load_skill", lambda _: {**skill, "version": "2.0"})
    else:
        order = techmart_service.get_order(REQUEST["order_id"])
        order[field] = 90000 if field == "amount" else "changed"
        monkeypatch.setattr(techmart_service, "get_order", lambda _: order)
    result = owner.get(path).json()
    assert result["state"] == "invalidated"
    assert result["history"][-1]["actor"] == "system"
    assert not result["snapshot"]["execution_allowed"]


def test_access_redaction():
    import logging
    from app.audit.access import AccessFilter

    log = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, "%s %s %s %s %s",
                            ("local", "GET", "/api/knowledge/orders/ORD-18291?key=secret", "1.1", 401), None)
    assert AccessFilter().filter(log)
    assert "secret" not in log.getMessage()
    assert "ORD-" not in log.getMessage()


def test_approval_after_process_restart():
    import os
    import subprocess
    import sys
    from app.core.config import settings

    owner = login("owner", "requester")
    path = submit(owner)
    assert decide(login("reviewer", "manager"), path).status_code == 200
    program = """
import sys
from fastapi.testclient import TestClient
from app.main import app
authorization, path = sys.stdin.read().splitlines()
with TestClient(app) as client:
    response = client.get(path, headers={"Authorization": authorization})
    assert response.status_code == 200
    result = response.json()
    assert result["state"] == "approved"
    assert result["history"][-1]["actor"] == "reviewer"
    assert result["snapshot"]["execution_started"] is False
"""
    subprocess.run(
        [sys.executable, "-c", program], check=True, timeout=90,
        env={**os.environ, "REVIEW_DB": str(settings.REVIEW_DB)},
        input=owner.headers["authorization"] + "\n" + path, text=True,
    )
