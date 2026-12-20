import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.audit import reviews, store
from app.core.identity import issue, revoke
from app.main import app
from app.services import techmart_service
from app.tools import sandbox as tools


def login(name, role):
    return TestClient(app, headers={"Authorization": "Bearer " + issue(name, role)})


def plan(client, laptop=True):
    result = client.post("/api/plans/refund", json={
        "customer_id": "CUST-1001" if laptop else "CUST-1002",
        "order_id": "ORD-18291" if laptop else "ORD-18292",
        "refund_amount": 75000 if laptop else 42000,
        "refund_reason": "sensitive text", "demo": True,
    })
    return "/api/plans/" + result.json()["plan_id"]


def step(client, path, revision, action="advance", **fields):
    return client.post(path + "/sandbox", json={"revision": revision, "action": action, **fields})


def approve(manager, path):
    assert manager.post(path + "/decision", json={"action": "approve"}).status_code == 200


def test_blocked_approval_retry_and_completion():
    owner, manager = login("bot", "agent"), login("sam", "manager")
    path = plan(owner)
    assert step(owner, path, 0).json()["state"] == "blocked"
    approve(manager, path)
    assert step(owner, path, 1).json()["next_tool"] == "ticket_service"
    for rev in (2, 3):
        failure = step(owner, path, rev, scenario="fail").json()
        assert failure["state"] == "failed" and len(failure["receipts"]) == 1
    assert step(owner, path, 4).json()["next_tool"] == "notification_service"
    done = step(owner, path, 5).json()
    assert done["state"] == "completed" and done["next_tool"] is None
    assert [e["state"] for e in done["history"]] == [
        "blocked", "ready", "failed", "failed", "ready", "completed"]
    assert [r["tool"] for r in done["receipts"]] == list(tools.TOOLS)
    assert all(r["simulated"] for r in done["receipts"])
    assert "sensitive text" not in str(done)
    assert step(owner, path, 6).status_code == 409
    assert manager.get(path + "/sandbox").json() == done
    assert techmart_service.get_order("ORD-18291")["refund_status"] == "none"
    with pytest.raises(sqlite3.IntegrityError), store.transaction(True) as db:
        db.execute("DELETE FROM sandbox_events")


def test_cancel_resume_and_revalidate(monkeypatch):
    owner = login("requester", "requester")
    path = plan(owner, False)
    assert step(owner, path, 0).json()["state"] == "ready"
    assert step(owner, path, 1, "cancel").json()["state"] == "cancelled"
    assert step(owner, path, 2).status_code == 409
    store.initialize.cache_clear()
    resumed = step(owner, path, 2, "resume").json()
    assert len(resumed["receipts"]) == 2
    order = techmart_service.get_order("ORD-18292")
    monkeypatch.setattr(techmart_service, "get_order", lambda _: {**order, "refund_status": "refunded"})
    assert step(owner, path, 3).json()["state"] == "blocked"
    assert owner.get(path).json()["state"] == "invalidated"


def test_race_and_duplicate_order():
    owner = login("requester", "requester")
    path = plan(owner, False)
    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda _: step(owner, path, 0), range(2)))
    assert sorted(r.status_code for r in responses) == [200, 409]
    other = login("bot", "agent")
    duplicate = step(other, plan(other, False), 0).json()
    assert duplicate["state"] == "blocked" and duplicate["receipts"] == []
    with store.transaction() as db:
        assert db.execute("SELECT count(*) FROM sandbox_receipts").fetchone()[0] == 1


@pytest.mark.parametrize("scenario,confirmed", [("timeout", False), ("lost_response", True)])
def test_uncertain_outcome_requires_independent_reconciliation(scenario, confirmed):
    owner, other = login("alex", "manager"), login("sam", "manager")
    path = plan(owner, False)
    uncertain = step(owner, path, 0, scenario=scenario).json()
    assert uncertain["state"] == "uncertain" and not uncertain["receipts"]
    assert step(owner, path, 1).status_code == 409
    assert step(owner, path, 1, "cancel").status_code == 409
    assert step(owner, path, 1, "reconcile").status_code == 403
    run = step(other, path, 1, "reconcile").json()
    assert run["history"][-1]["actor"] == "sam"
    assert len(run["receipts"]) == int(confirmed)
    assert run["next_tool"] == ("ticket_service" if confirmed else "refund_service")
    assert step(owner, path, 2).json()["state"] == "ready"


def test_authorization_and_schema(monkeypatch):
    owner, manager = login("bot", "agent"), login("reviewer", "manager")
    path = plan(owner, False)
    assert step(manager, path, 0).status_code == 403
    assert step(login("other", "requester"), path, 0).status_code == 404
    assert step(login("read", "viewer"), path, 0).status_code == 403
    assert step(TestClient(app), path, 0).status_code == 401
    for extra in ({"tool": "refund_service"}, {"live": True}, {"amount": 1}, {"scenario": "execute"}):
        assert step(owner, path, 0, **extra).status_code == 422
    preview = owner.post("/api/plans", json={"skill_id": "employee_onboarding"}).json()
    assert step(owner, "/api/plans/" + preview["plan_id"], 0).json()["state"] == "blocked"
    monkeypatch.setitem(tools.PERMISSIONS, "agent", frozenset())
    assert step(owner, path, 0).json()["state"] == "blocked"


@pytest.mark.parametrize("change", ["revoked", "expired"])
def test_approval_rechecked_after_refund(change, monkeypatch):
    owner, mgr = login("bot", "agent"), login("sam", "manager")
    path = plan(owner)
    approve(mgr, path)
    assert step(owner, path, 0).json()["state"] == "ready"
    if change == "revoked":
        revoke("sam")
    else:
        expiry = owner.get(path).json()["expires_at"]
        monkeypatch.setattr(reviews, "now", lambda: expiry)
    assert step(owner, path, 1).json()["state"] == "blocked"


@pytest.mark.parametrize("slow", [True, False])
def test_bounded_invalid_or_late_adapter(monkeypatch, slow):
    def adapter(data):
        if slow:
            time.sleep(0.1)
            return tools.refund(data)
        return {"simulated": False}

    monkeypatch.setattr(tools, "TIMEOUT_SECONDS", 0.01)
    monkeypatch.setitem(tools.ADAPTERS, "refund_service", (adapter, "refund_simulated"))
    owner = login("bot", "agent")
    run = step(owner, plan(owner, False), 0).json()
    assert run["state"] == "uncertain"
    assert ("Deadline" in run["history"][-1]["detail"]) == slow
    assert not run["receipts"]
