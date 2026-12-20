from datetime import date

import pytest
import yaml
from fastapi.testclient import TestClient

from app.main import app
from app.policies.rule_engine import evaluate_refund
from app.services.refund_workflow import plan_refund_from_company_data
from app.skills import skill_contract
from app.skills.skill_compiler import compile_skill

pytestmark = pytest.mark.usefixtures("signed_in")
client = TestClient(app)


def test_compiler_matches_api_and_refund_form(tmp_path):
    skill = client.get("/api/skills/process_refund").json()
    fields = skill["inputs"]
    assert fields == skill["input_schema"]["required"]
    assert "refund_reason" in fields
    body = {"skill_id": "process_refund", "inputs": {
        "customer_id": "CUST-1001", "order_id": "ORD-18291", "refund_amount": 75000,
    }}
    assert client.post("/api/plans", json=body).json()["missing_inputs"] == ["refund_reason"]
    body["inputs"]["refund_reason"] = "Defect"
    for tools, status in [(None, "ready_for_review"), ([], "blocked_missing_tools")]:
        plan = client.post("/api/plans", json={**body, "available_tools": tools}).json()
        assert plan["status"] == status
        assert plan["tools_checked"] is (tools is not None)
        assert plan["execution_started"] is False
    path = client.post("/api/skills/process_refund/compile").json()["artifact"]
    assert path == "skills/generated/process-refund/SKILL.md"
    content = (tmp_path / path).read_text(encoding="utf8")
    assert all(f"- `{field}`" in content for field in fields)


def test_invalid_skill_identity_and_collision(tmp_path, monkeypatch):
    skill = skill_contract.load_skill_definition("process_refund")
    monkeypatch.setattr(skill_contract, "SKILL_DIRECTORY", tmp_path)
    alias = tmp_path / "process-refund.yaml"
    alias.write_text(yaml.safe_dump(skill))
    with pytest.raises(ValueError, match="filename"):
        compile_skill("process-refund")
    (tmp_path / "process_refund.yaml").write_text(yaml.safe_dump(skill))
    alias.write_text(yaml.safe_dump({**skill, "skill_id": "process-refund"}))
    for name in ("process-refund", "process_refund"):
        with pytest.raises(ValueError, match="Duplicate"):
            compile_skill(name)
    assert not (tmp_path / "skills").exists()


@pytest.mark.parametrize("amount, required", [(50000, False), (50001, True)])
def test_threshold(amount, required):
    result = evaluate_refund(amount, customer_valid=True, order_valid=True, eligible=True)
    assert result["approval_required"] is required
    assert result["execute_refund"] is False


def test_refund_window_and_approval_stop():
    def plan(day):
        return plan_refund_from_company_data("CUST-1001", "ORD-18291", date(2026, 10, day))

    eligible = plan(10)
    assert eligible["validation"]["days_since_delivery"] == 30
    assert eligible["refund_amount"] == 75000
    assert eligible["status"] == "pending_approval"
    assert [step["name"] for step in eligible["steps"]] == [
        "validate_customer", "retrieve_order", "check_eligibility",
        "evaluate_policy", "request_manager_approval",
    ]
    expired = plan(11)
    assert expired["status"] == "rejected"
    assert expired["steps"] == []
