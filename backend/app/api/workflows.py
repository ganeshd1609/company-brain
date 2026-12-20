"""Restricted exercises against synthetic data. No operational authority."""

import csv
import json
import time
from datetime import date
from decimal import Decimal
from hashlib import sha256
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.audit.store import transaction
from app.core.config import PROJECT_ROOT
from app.core.identity import Actor, manager
from app.policies import hr_demo
from app.skills import skill_contract
from app.skills.releases import Change, releases

router = APIRouter(prefix="/api/workflows", tags=["Workflow demos"], dependencies=[Depends(manager)])
DATA = PROJECT_ROOT / "data"
POLICIES = {
    "complaint_escalation": ("documents/complaint_escalation_policy.md", "TM-COMP-002 v1.2",
                             "4a20098d6c8a2f60fcfc76aac954ecf3bc5a7a661d16f1a1f1cb3104e38f8116"),
    "discount_approval": ("documents/discount_approval_policy.md", "TM-DISCOUNT-003 v1.1",
                          "16607bc07b3477b6c2f3b8576ff41d89df4a35c464a240fd5430923a47ddc160"),
}
ROUTES = {"low": "Tier 1 support", "medium": "Tier 2 support", "high": "Customer Operations Manager"}


class Exercise(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Onboarding(Exercise):
    employee_id: str = Field(pattern=r"^EMP-[0-9]{3}$")
    department: str = Field(min_length=1, max_length=60)
    start_date: date


class Complaint(Exercise):
    ticket_id: str = Field(pattern=r"^TKT-[0-9]{4}$")
    severity: Literal["low", "medium", "high"]
    proposed_route: Literal["Tier 1 support", "Tier 2 support", "Customer Operations Manager"]


class Discount(Exercise):
    percent: Decimal = Field(gt=0, le=100, decimal_places=2)
    proposed_route: Literal["Sales Representative", "Sales Manager", "Regional Sales Director"]


def records(path):
    return json.loads((DATA / path).read_text(encoding="utf8"))


def evaluate(db, body):
    if isinstance(body, Onboarding):
        kind = "employee_onboarding"
        matches = [e for e in records("company/employees.json") if e["employee_id"] == body.employee_id]
        if len(matches) != 1 or matches[0]["department"] != body.department:
            raise HTTPException(404, "No matching sample employee and department.")
        result = {"state": "tasks_created", "start_date": body.start_date.isoformat()}
    elif isinstance(body, Complaint):
        kind = "complaint_escalation"
        ticket = next((t for t in records("tickets/support_tickets.json")
                       if t["ticket_id"] == body.ticket_id and t["category"] == "complaint"), None)
        if not ticket:
            raise HTTPException(404, "Sample complaint not found.")
        required = ROUTES[body.severity]
        result = body.model_dump()
    else:
        kind = "discount_approval"
        required = ("Sales Representative" if body.percent <= 10 else
                    "Sales Manager" if body.percent <= 20 else "Regional Sales Director")
        result = body.model_dump(mode="json")
    skill = skill_contract.load_skill_definition(kind)
    if isinstance(body, Onboarding):
        try:
            result.update(hr_demo.evaluate(db, body.department, body.start_date))
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(409, "HR policy unavailable, changed or outside the requested scope.") from None
        return dict(result, kind=kind, simulated=True, version=skill["version"])
    path, policy, digest = POLICIES[kind]
    text = (DATA / path).read_text(encoding="utf8").strip()
    if sha256(text.encode()).hexdigest() != digest:
        raise HTTPException(409, "Policy changed. Review the rules before use.")
    result.update(required_route=required,
                  state="approved" if body.proposed_route == required else "rejected")
    return dict(result, kind=kind, policy=policy, simulated=True, version=skill["version"])


@router.post("/simulate")
def simulate(body: Onboarding | Complaint | Discount, actor: Actor = Depends(manager)):
    with transaction(write=True) as db:
        try:
            result = evaluate(db, body)
        except (OSError, KeyError, ValueError):
            raise HTTPException(409, "Sample data, skill or policy unavailable.") from None
        if isinstance(body, Onboarding):
            # Never reuse a receipt across policy revisions.
            identity = f"{body.employee_id}/{body.start_date}"
            if "policy_sha256" in result:
                identity += "/" + result["policy_sha256"]
            key = sha256(identity.encode()).hexdigest()
            prior = db.execute("SELECT result FROM workflow_records WHERE id=?", (key,)).fetchone()
            if prior:
                return json.loads(prior[0])
        else:
            key = uuid4().hex
        result.update(reference=key, reviewer=actor.name, at=int(time.time()))
        db.execute("INSERT INTO workflow_records VALUES(?,?,?,?,?)",
                   (key, actor.name, result["kind"], json.dumps(result), result["at"]))
        return result


@router.get("")
def workspace():
    tickets = records("tickets/support_tickets.json")
    with (DATA / "events/support_process_events.csv").open(encoding="utf8", newline="") as file:
        events = {(row["case_id"], row["event"]) for row in csv.DictReader(file)}
    suggestions = []
    for ticket in tickets:
        key = ticket["ticket_id"]
        if ticket["status"] != "open":
            continue
        if (key, "resolved") in events:
            suggestions.append(dict(skill="complaint_escalation", ticket=key,
                                    evidence="Resolved event on an open ticket",
                                    step="Check ticket status against resolution events before closing"))
        elif (key, "manager_approval_requested") in events and (key, "refund_approved") not in events:
            suggestions.append(dict(skill="process_refund", ticket=key,
                                    evidence="Approval requested with no recorded approval",
                                    step="Check for outstanding approvals at handoff"))
    with transaction() as db:
        policy = hr_demo.describe(db)
        recent = [json.loads(row[0]) for row in db.execute(
            "SELECT result FROM workflow_records WHERE kind<>? ORDER BY rowid DESC LIMIT 20", (hr_demo.KIND,))]
    return {"skills": sorted(p.stem for p in skill_contract.SKILL_DIRECTORY.glob("*.yaml")),
            "suggestions": suggestions, "recent": recent,
            "onboarding_policy": policy}


@router.post("/onboarding/review")
def review_demo(body: hr_demo.Decision, actor: Actor = Depends(manager)):
    with transaction(write=True) as db:
        return hr_demo.decide(db, actor, body)


@router.get("/{skill_id}")
def history(skill_id: str, actor: Actor = Depends(manager)):
    return releases(skill_id, actor)


@router.post("/{skill_id}")
def change(skill_id: str, body: Change, actor: Actor = Depends(manager)):
    return releases(skill_id, actor, body)
