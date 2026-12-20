import pytest
from fastapi.testclient import TestClient

from app.policies import hr_demo
from app.core.identity import issue
from app.main import app


def client(name, role="manager"):
    return TestClient(app, headers={"Authorization": "Bearer " + issue(name, role)})


ROOT = "/api/workflows"
SIM = ROOT + "/simulate"
HR = dict(employee_id="EMP-001", department="Customer Operations", start_date="2027-01-15")


@pytest.mark.parametrize("role", ["requester", "viewer", "agent"])
def test_restricted(role):
    user = client("person", role)
    assert user.get(ROOT).status_code == 403
    assert user.post(SIM, json=HR).status_code == 403
    assert user.get(ROOT + "/process_refund").status_code == 403
    assert user.post(ROOT + "/process_refund", json={"revision": 0, "action": "retire"}).status_code == 403


def decide(user, action, policy=None):
    policy = policy or user.get(ROOT).json()["onboarding_policy"]
    return user.post(ROOT + "/onboarding/review", json={
        "action": action, "revision": policy["revision"], "digest": policy["digest"]})


def approve_demo(user):
    assert decide(user, "submit").is_success
    return decide(client("hr-reviewer"), "approve").raise_for_status().json()


def test_demo_review():
    user, reviewer = client("hr"), client("other")
    assert user.post(SIM, json=HR).status_code == 409
    draft = user.get(ROOT).json()["onboarding_policy"]
    assert draft["state"] == "draft"
    assert decide(user, "approve").status_code == 409
    assert decide(user, "submit").is_success
    assert decide(user, "approve").status_code == 403
    assert decide(reviewer, "approve", draft).status_code == 409
    assert decide(client("viewer", "viewer"), "approve", draft).status_code == 403
    assert decide(reviewer, "reject").is_success
    assert user.post(SIM, json=HR).status_code == 409
    event = approve_demo(user)
    assert event["state"] == "approved_for_demo" and event["simulated"]
    assert decide(user, "submit").status_code == 409
    assert user.post(SIM, json={**HR, "start_date": "2025-12-31"}).status_code == 409
    result = user.post(SIM, json={**HR, "start_date": "2026-01-01"}).json()
    assert result["demo_approval"] == event["reference"]
    assert result["tasks"] == [line[3:] for line in draft["document"].splitlines() if line[:1].isdigit()]
    assert len(user.get(ROOT).json()["onboarding_policy"]["history"]) == 4


def test_onboarding(monkeypatch):
    user = client("hr")
    approve_demo(user)
    for change in [{"department": "Sales"}, {"employee_id": "EMP-999"}]:
        assert user.post(SIM, json={**HR, **change}).status_code == 404
    result = user.post(SIM, json=HR).json()
    assert len(result["tasks"]) == 8 and result["simulated"]
    assert user.post(SIM, json=HR).json() == result
    recent = user.get(ROOT).json()["recent"]
    assert recent == [result] and "Priya" not in str(recent) and "EMP-001" not in str(recent)
    monkeypatch.setattr(hr_demo, "DIGEST", "0" * 64)
    assert user.post(SIM, json=HR).status_code == 409


@pytest.mark.parametrize("body,route", [
    ({"percent": 10}, "Sales Representative"),
    ({"percent": "10.01"}, "Sales Manager"),
    ({"percent": 20}, "Sales Manager"),
    ({"percent": "20.01"}, "Regional Sales Director"),
    ({"ticket_id": "TKT-5003", "severity": "low"}, "Tier 1 support"),
    ({"ticket_id": "TKT-5003", "severity": "medium"}, "Tier 2 support"),
    ({"ticket_id": "TKT-5003", "severity": "high"}, "Customer Operations Manager"),
])
def test_routes(body, route):
    user = client("reviewer")
    accepted = user.post(SIM, json={**body, "proposed_route": route}).json()
    assert accepted["state"] == "approved" and accepted["required_route"] == route
    wrong = "Sales Manager" if "percent" in body else "Tier 2 support"
    if wrong == route:
        wrong = "Sales Representative" if "percent" in body else "Tier 1 support"
    denied = user.post(SIM, json={**body, "proposed_route": wrong}).json()
    assert denied["state"] == "rejected" and denied["required_route"] == route
    assert user.get(ROOT).json()["recent"] == [denied, accepted]
    assert user.post(SIM, json={**body, "proposed_route": route, "approved": True}).status_code == 422


def test_review_cycle():
    author, reviewer = client("author"), client("second")
    suggestions = author.get(ROOT).json()["suggestions"]
    assert {s["ticket"] for s in suggestions} == {"TKT-5001", "TKT-5003"}
    suggestion = next(s for s in suggestions if s["skill"] == "process_refund")
    url = ROOT + "/process_refund"
    skill = "/api/skills/process_refund"
    baseline = author.get(skill).json()

    def change(user, action, revision, **extra):
        return user.post(url, json=dict(action=action, revision=revision, **extra))

    diff = change(author, "propose", 0, step=suggestion["step"], constraint="Review evidence").json()["diff"]
    assert "steps" in diff and "constraints" in diff
    assert author.get(skill).json() == baseline
    assert change(author, "publish", 1).status_code == 403
    assert change(reviewer, "publish", 0).status_code == 409
    assert change(reviewer, "publish", 1).is_success
    published = author.get(skill).json()
    assert published["steps"][-1]["name"] == suggestion["step"]
    refund = author.post("/api/plans/refund", json=dict(customer_id="CUST-1002", order_id="ORD-18292",
                         refund_amount=42000, refund_reason="Demo", demo=True)).json()
    assert refund["status"] == "eligible"
    assert change(author, "retire", 2).is_success
    assert change(reviewer, "reject", 3).is_success
    assert author.get(skill).json() == published
    assert change(author, "retire", 4).is_success
    assert change(reviewer, "publish", 5).is_success
    assert author.get(skill).status_code == 404
    assert "process_refund" not in author.get("/api/skills").text
    assert author.get("/api/plans/" + refund["plan_id"]).json()["state"] == "invalidated"
    assert change(author, "rollback", 6, target=1).status_code == 409
    assert change(author, "rollback", 6, target=0).is_success
    assert change(reviewer, "publish", 7).is_success
    assert author.get(skill).json() == baseline
    assert len(author.get(url).json()["history"]) == 8


@pytest.fixture
def private_policy(tmp_path, monkeypatch):
    import json
    from hashlib import sha256
    from app.core.config import settings

    path = tmp_path / "checklist.json"

    def install(**changes):
        document = dict(id="TEST-ONLY", version="1.2", status="approved", role="manager",
                        approval_reference="private-test-reference", effective_from="2027-01-15",
                        effective_until="2027-01-31", departments=["Customer Operations"],
                        tasks=["Synthetic orientation", "Synthetic review"])
        path.write_text(json.dumps({**document, **changes}), encoding="utf8")
        monkeypatch.setattr(settings, "HR_POLICY_FILE", str(path))
        monkeypatch.setattr(settings, "HR_POLICY_SHA256", sha256(path.read_bytes()).hexdigest())
        return path

    return install


def test_private_checklist_and_version_change(private_policy):
    user = client("reviewer")
    approve_demo(user)
    demo = user.post(SIM, json=HR).json()
    assert demo["policy_mode"] == "demo"
    path = private_policy()
    assert decide(user, "submit", {"digest": hr_demo.DIGEST, "revision": 2}).status_code == 409
    overview = user.get(ROOT).json()
    assert overview["onboarding_policy"] == {"mode": "configured", "label": "TEST-ONLY v1.2"}
    result = user.post(SIM, json=HR).json()
    assert result["tasks"] == ["Synthetic orientation", "Synthetic review"]
    assert result["reference"] != demo["reference"]
    assert "private-test-reference" not in str(result)
    assert user.post(SIM, json=HR).json() == result
    for day in ["2027-01-14", "2027-02-01"]:
        assert user.post(SIM, json={**HR, "start_date": day}).status_code == 409
    assert user.post(SIM, json={**HR, "start_date": "2027-01-31"}).is_success
    path.write_text("changed")
    assert user.get(ROOT).json()["onboarding_policy"]["mode"] == "blocked"
    assert user.post(SIM, json=HR).status_code == 409
    path.unlink()
    assert user.post(SIM, json=HR).status_code == 409
    private_policy(version="2", tasks=["New sample task"])
    updated = user.post(SIM, json=HR).json()
    assert updated["tasks"] == ["New sample task"]
    assert updated["reference"] != result["reference"]
    assert len(user.get(ROOT).json()["recent"]) == 4


@pytest.mark.parametrize("changes", [
    {"status": "draft"}, {"role": "viewer"}, {"approval_reference": " "},
    {"departments": ["Sales"]}, {"tasks": []}, {"tasks": ["Repeat", "Repeat"]},
    {"effective_until": "2026-01-01"}, {"unknown_rule": True},
])
def test_policy_rejects_invalid_or_out_of_scope_input(private_policy, changes):
    private_policy(**changes)
    user = client("manager")
    assert user.post(SIM, json=HR).status_code == 409
    assert user.get(ROOT).json()["recent"] == []
    assert user.post(SIM, json={**HR, "approved": True}).status_code == 422
