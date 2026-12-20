"""One transaction per simulated step. Only immutable review data supplies tool inputs."""

import json
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.audit import reviews
from app.audit.store import transaction
from app.core.identity import Actor
from app.tools import sandbox as tools


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["advance", "cancel", "resume", "reconcile"]
    revision: int = Field(ge=0)
    scenario: Literal["normal", "fail", "timeout", "lost_response"] = "normal"

    @model_validator(mode="after")
    def check_scenario(self):
        if self.action not in ("advance", "resume") and self.scenario != "normal":
            raise ValueError("Only a simulated tool call accepts a scenario.")
        return self


class Event(BaseModel):
    revision: int
    tool: tools.Tool
    action: str
    state: str
    detail: str
    actor: str
    role: str
    at: int


class Run(BaseModel):
    plan_id: str
    simulated: Literal[True] = True
    revision: int
    state: Literal["not_started", "blocked", "ready", "failed", "uncertain", "cancelled", "completed"]
    next_tool: tools.Tool | None
    history: list[Event]
    receipts: list[tools.Receipt]


def read_run(db, plan_id):
    history = [Event(**row) for row in db.execute(
        """SELECT revision,tool,action,state,detail,actor,role,at FROM sandbox_events
           WHERE plan_id=? ORDER BY revision""", (plan_id,))]
    state = history[-1].state if history else "not_started"
    # An uncertain receipt is intentionally hidden until a manager reconciles it.
    completed = [event.tool for event in history if event.state in ("ready", "completed")]
    receipts = [tools.Receipt.model_validate_json(db.execute(
        "SELECT receipt FROM sandbox_receipts WHERE plan_id=? AND tool=?",
        (plan_id, tool)).fetchone()[0]) for tool in completed]
    return Run(plan_id=plan_id, revision=len(history), state=state, history=history,
               next_tool=None if state == "completed" else tools.TOOLS[len(completed)],
               receipts=receipts)


def authorized(db, row, plan, state, actor, tool):
    if (plan.get("mode") != "policy" or plan.get("skill_id") != "process_refund"
            or not plan.get("eligible") or state not in ("approved", "eligible")):
        return False
    if tool not in tools.PERMISSIONS.get(actor.role, ()) or tool not in tools.ADAPTERS:
        return False
    if not plan["approval_required"]:
        return state == "eligible"
    # A revoked or demoted reviewer cannot authorize a subsequent step.
    approval = db.execute("""
        SELECT 1 FROM events e JOIN identities i ON i.name=e.actor
        WHERE e.plan_id=? AND e.state='approved' AND e.actor<>?
        AND e.role='manager' AND i.role='manager' AND i.digest IS NOT NULL
    """, (row["id"], row["owner"])).fetchone()
    return state == "approved" and approval is not None


def perform(db, row, plan, actor, tool, scenario):
    state = reviews.refresh(db, row, plan)
    if not authorized(db, row, plan, state, actor, tool):
        return "blocked", "Policy, evidence, approval or permissions prevent this step."
    if db.execute("SELECT 1 FROM sandbox_receipts WHERE order_id=? AND tool=?",
                  (plan["order_id"], tool)).fetchone():
        return "blocked", "This order already has a simulated receipt for this step."
    if scenario == "fail":
        return "failed", "Simulated failure before the step took effect. Safe to retry."
    try:
        data = tools.ToolInput(order_id=plan["order_id"], customer_id=plan["customer_id"],
                               amount=plan["requested_amount"])
        if scenario == "timeout":
            raise TimeoutError
        receipt = tools.simulate(tool, data)
    except TimeoutError:
        return "uncertain", "Deadline exceeded. Manager reconciliation required."
    except Exception:
        return "uncertain", "No validated response. Manager reconciliation required."

    # The receipt is the only simulated effect. Recheck after waiting for the worker.
    if not authorized(db, row, plan, reviews.refresh(db, row, plan), actor, tool):
        return "blocked", "Evidence or approval changed during this step."
    db.execute("INSERT INTO sandbox_receipts VALUES(?,?,?,?)",
               (data.order_id, tool, row["id"], receipt.model_dump_json()))
    if scenario == "lost_response":
        return "uncertain", "Response lost. Manager reconciliation required."
    return success(tool), receipt.reference


def success(tool):
    return "completed" if tool == tools.TOOLS[-1] else "ready"


def transition(db, row, run, actor, command):
    action = command.action
    tool = run.next_tool
    if run.revision != command.revision or tool is None:
        raise HTTPException(409, "Stale or completed simulation. Reload the plan.")
    if action == "reconcile":
        if actor.role != "manager" or row["owner"] == actor.name:
            raise HTTPException(403, "A different manager must reconcile this step.")
        if run.state != "uncertain":
            raise HTTPException(409, "No uncertain step to reconcile.")
        found = db.execute("SELECT 1 FROM sandbox_receipts WHERE plan_id=? AND tool=?",
                           (run.plan_id, tool)).fetchone()
        if found:
            return success(tool), "Manager confirmed the recorded receipt. No replay."
        return "failed", "Manager verified no receipt exists. Safe to retry."
    if row["owner"] != actor.name:
        raise HTTPException(403, "Only the plan owner can run the sandbox.")
    if run.state == "uncertain":
        raise HTTPException(409, "Reconcile the uncertain outcome first.")
    if action == "cancel":
        if run.state == "cancelled":
            raise HTTPException(409, "Already cancelled.")
        return "cancelled", "Stopped before the next step. Existing receipts retained."
    if (action == "resume") != (run.state == "cancelled"):
        raise HTTPException(409, "Resume only a cancelled simulation.")
    return perform(db, row, json.loads(row["snapshot"]), actor, tool, command.scenario)


def sandbox(plan_id: str, actor: Actor, command: Command | None = None) -> Run:
    # BEGIN IMMEDIATE serializes revision checks, receipt insertion and audit writes.
    with transaction(write=command is not None) as db:
        row = db.execute(reviews.CURRENT + " WHERE p.id=?", (plan_id,)).fetchone()
        if not row or (actor.name != row["owner"] and actor.role != "manager"):
            raise HTTPException(404, "Plan not found.")
        run = read_run(db, plan_id)
        if command is None:
            return run
        state, detail = transition(db, row, run, actor, command)
        db.execute("""INSERT INTO sandbox_events
                      (plan_id,revision,tool,action,state,detail,actor,role,at)
                      VALUES(?,?,?,?,?,?,?,?,?)""",
                   (plan_id, run.revision + 1, run.next_tool, command.action,
                    state, detail, actor.name, actor.role, reviews.now()))
        return read_run(db, plan_id)
