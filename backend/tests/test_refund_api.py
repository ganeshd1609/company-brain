import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.policies import refund_evidence, rule_engine
from app.services import techmart_service, refund_workflow
from app.tools import registry


pytestmark = pytest.mark.usefixtures("signed_in")
client = TestClient(app)
body = dict(customer_id="CUST-1001", order_id="ORD-18291",
            refund_amount="75000.00", refund_reason="Defect", demo=True)


def check(**changes):
    response = client.post("/api/plans/refund", json={**body, **changes})
    assert response.status_code == 200
    plan = response.json()
    assert not plan["execution_allowed"] and not plan["execution_started"]
    assert "execute_refund" not in [s["name"] for s in plan["steps"]]
    return plan


def test_high_value_order():
    plan = check()
    assert plan["status"] == plan["decision"] == "pending_approval"
    assert plan["approval_required"] and plan["eligible"]
    assert plan["steps"][-1]["name"] == plan["stop_at"] == "request_manager_approval"
    assert plan["policy"]["version"] == "2.1"
    assert plan["policy"]["id"] == "TM-REFUND-001"
    assert plan["evidence"] == ["refund_policy_v2.1.md", "customers.json#CUST-1001", "orders.json#ORD-18291"]
    assert "email" not in str(plan)


def test_full_refund_only():
    assert check(refund_amount="74999.99")["status"] == "blocked"
    assert check(refund_amount="75000.01")["status"] == "rejected"
    plan = check(customer_id="CUST-1002", order_id="ORD-18292", refund_amount=42000)
    assert plan["status"] == "eligible" and plan["approval_required"] is False
    assert plan["steps"][-1]["name"] == "evaluate_policy"


def test_invalid_records():
    assert check(customer_id="CUST-1002")["recorded_amount"] is None
    assert check(order_id="ORD-999")["status"] == "blocked"
    plan = check(customer_id="CUST-1005", order_id="ORD-18295", refund_amount=36000)
    assert plan["status"] == "rejected" and plan["steps"] == []


@pytest.mark.parametrize("changes", [
    {"refund_amount": -1}, {"refund_amount": "5.012"}, {"refund_amount": True},
    {"refund_reason": "  "}, {"order_id": "123"}, {"customer_id": 123},
    {"manager_approved": True}, {"available_tools": ["refund_service"]},
    {"as_of_date": "2026-09-20"}, {"demo": "true"},
])
def test_reject_invalid_inputs_and_overrides(changes):
    assert client.post("/api/plans/refund", json={**body, **changes}).status_code == 422


def test_policy_rule_conflict(monkeypatch):
    monkeypatch.setattr(rule_engine, "REFUND_THRESHOLD", 100000)
    assert check()["status"] == "blocked"


def test_missing_or_altered_policy(tmp_path, monkeypatch):
    path = tmp_path / "policy.md"
    monkeypatch.setattr(refund_evidence, "POLICY", path)
    assert check()["stop_at"] == "policy"
    path.write_text("Changed refund threshold")
    assert check()["status"] == "blocked"


def test_draft_and_missing_tool(monkeypatch):
    monkeypatch.setattr(registry, "PLANNING_TOOLS", frozenset())
    assert check()["stop_at"] == "tools"
    monkeypatch.setattr(refund_workflow, "load_skill", lambda _: {"status": "draft"})
    assert check()["stop_at"] == "skill"
    preview = client.post("/api/plans", json={"skill_id": "employee_onboarding"}).json()
    assert preview["mode"] == "preview" and not preview["execution_allowed"]


def test_duplicate_order_and_missing_status(monkeypatch):
    order = techmart_service.get_order("ORD-18291")
    original = techmart_service._load_json
    monkeypatch.setattr(techmart_service, "_load_json", lambda name:
                        [order, order] if name == "orders.json" else original(name))
    assert check()["status"] == "blocked"
    order.pop("refund_status")
    monkeypatch.setattr(techmart_service, "get_order", lambda _: order)
    assert check()["status"] == "blocked"
