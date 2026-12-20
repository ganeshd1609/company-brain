"""Two-manager review for one fictional policy. No private policy can enter this flow."""

import json
import time
from hashlib import sha256
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import PROJECT_ROOT
from app.policies import onboarding

DIRECTORY = PROJECT_ROOT / "data/company"
DIGEST = "faedb1695810c6b7f906fbae79319ba7178013a2a9708ba354045621a4eb24ac"
KIND = "hr_demo_review"


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["submit", "approve", "reject"]
    revision: int = Field(ge=0)
    digest: str = Field(pattern="^[a-f0-9]{64}$")


def source():
    doc = (DIRECTORY / "employee_onboarding_policy_v1.0.md").read_text(encoding="utf8")
    raw = (DIRECTORY / "hr_demo_policy.json").read_text(encoding="utf8")
    if sha256((doc + "\0" + raw).encode()).hexdigest() != DIGEST:
        raise ValueError("Unreviewed training policy.")
    return onboarding.Demo.model_validate_json(raw), doc


def history(db):
    rows = db.execute("SELECT result FROM workflow_records WHERE kind=? ORDER BY rowid", (KIND,))
    return [event for row in rows if (event := json.loads(row[0]))["digest"] == DIGEST]


def describe(db):
    if onboarding.configured():
        return onboarding.describe()
    try:
        policy, doc = source()
    except (OSError, ValueError):
        return {"mode": "blocked", "label": "Training policy missing or changed."}
    events = history(db)
    return {"mode": "demo", "label": f"{policy.id} v{policy.version}", "document": doc,
            "revision": len(events), "history": events, "digest": DIGEST,
            "state": events[-1]["state"] if events else "draft"}


def decide(db, actor, body):
    review = describe(db)
    if (review["mode"] != "demo" or review["digest"] != body.digest
            or review["revision"] != body.revision):
        raise HTTPException(409, "Policy changed or unavailable. Refresh Workflows.")
    if body.action == "submit":
        if review["state"] not in {"draft", "rejected"}:
            raise HTTPException(409, "This version is already submitted.")
        state = "pending"
    else:
        if review["state"] != "pending":
            raise HTTPException(409, "Submit the policy before a decision.")
        if review["history"][-1]["actor"] == actor.name:
            raise HTTPException(403, "A different manager must review the policy.")
        state = "approved_for_demo" if body.action == "approve" else "rejected"
    event = {"actor": actor.name, "state": state, "at": int(time.time()), "digest": DIGEST,
             "reference": uuid4().hex, "policy": review["label"], "simulated": True}
    db.execute("INSERT INTO workflow_records VALUES(?,?,?,?,?)",
               (event["reference"], actor.name, KIND, json.dumps(event), event["at"]))
    return event


def evaluate(db, department, start_date):
    if onboarding.configured():
        policy, digest = onboarding.read_policy()
        return onboarding.evaluate(policy, digest, department, start_date, "configured")
    policy, _ = source()
    events = history(db)
    if not events or events[-1]["state"] != "approved_for_demo":
        raise HTTPException(409, "A second manager must approve the training policy first.")
    result = onboarding.evaluate(policy, DIGEST, department, start_date, "demo")
    result["demo_approval"] = events[-1]["reference"]
    return result
