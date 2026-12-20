"""Persist proposals and derive current review state from append-only events."""

import json
import time
from decimal import Decimal
from datetime import date
from uuid import uuid4

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder

from app.audit.store import transaction
from app.core.identity import Actor
from app.services.refund_workflow import plan_refund_from_company_data

LIFETIME = 24 * 60 * 60
SYSTEM = Actor("system", "system")
CURRENT = """SELECT p.rowid AS cursor, p.*, (SELECT state FROM events WHERE plan_id=p.id
             ORDER BY id DESC LIMIT 1) AS state FROM plans p"""


def now():
    return int(time.time())


def record(db, plan_id, state, actor):
    db.execute("INSERT INTO events(plan_id,state,actor,role,at) VALUES(?,?,?,?,?)",
               (plan_id, state, actor.name, actor.role, now()))


def save_plan(result, actor):
    snapshot = jsonable_encoder(result, custom_encoder={Decimal: str})
    pending = snapshot["status"] == "pending_approval"
    series = snapshot["skill_id"]
    if snapshot["mode"] == "policy":
        series += f":{snapshot['order_id']}:{snapshot['demo']}"
    plan_id = uuid4().hex
    created = now()
    expires = created + LIFETIME if pending else None
    with transaction(write=True) as db:
        previous = db.execute(CURRENT + " WHERE owner=? AND series=? ORDER BY version DESC LIMIT 1",
                              (actor.name, series)).fetchone()
        version = previous["version"] + 1 if previous else 1
        if previous and previous["state"] in ("pending_approval", "approved", "eligible"):
            record(db, previous["id"], "superseded", SYSTEM)
        db.execute("INSERT INTO plans VALUES(?,?,?,?,?,?,?)",
                   (plan_id, actor.name, series, version, json.dumps(snapshot), created, expires))
        record(db, plan_id, snapshot["status"], actor)
    return {**snapshot, "plan_id": plan_id, "plan_version": version, "expires_at": expires}


def refresh(db, row, plan):
    state = row["state"]
    if state not in ("pending_approval", "approved", "eligible"):
        return state
    if row["expires"] is not None and now() >= row["expires"]:
        state = "expired"
    else:
        current = plan_refund_from_company_data(
            plan["customer_id"], plan["order_id"],
            date(2026, 9, 20) if plan["demo"] else None,
            requested_amount=Decimal(plan["requested_amount"]),
        )
        expected = "ready_for_execution" if state == "eligible" else "pending_approval"
        if (current["status"] != expected
                or current["approval_required"] != plan["approval_required"]
                or current.get("evidence_digest") != plan["evidence_digest"]
                or current["skill_version"] != plan["skill_version"]
                or current["policy"] != plan["policy"]):
            state = "invalidated"
    if state != row["state"]:
        record(db, row["id"], state, SYSTEM)
    return state


def summary(db, row):
    plan = json.loads(row["snapshot"])
    return {"plan_id": row["id"], "plan_version": row["version"], "owner": row["owner"],
            "created_at": row["created"], "expires_at": row["expires"],
            "state": refresh(db, row, plan), "skill_id": plan["skill_id"],
            "mode": plan["mode"], "order_id": plan.get("order_id"), "demo": plan.get("demo")}


def list_plans(actor, before=None, pending=False):
    filters = []
    params = []
    if actor.role != "manager":
        filters.append("owner=?")
        params.append(actor.name)
    if before is not None:
        filters.append("p.rowid < ?")
        params.append(before)
    if pending:
        filters.append("state='pending_approval'")
    sql = CURRENT
    if filters:
        sql += " WHERE " + " AND ".join(filters)
    with transaction(write=True) as db:
        rows = db.execute(sql + " ORDER BY p.rowid DESC LIMIT 51", params).fetchall()
        items = [summary(db, row) for row in rows[:50]]
        if pending:
            items = [item for item in items if item["state"] == "pending_approval"]
        return {"plans": items, "next": rows[49]["cursor"] if len(rows) > 50 else None}


def review(plan_id, actor, action=None):
    # Serialize competing decisions, recording invalidation even on a stale request.
    conflict = False
    with transaction(write=True) as db:
        row = db.execute(CURRENT + " WHERE p.id=?", (plan_id,)).fetchone()
        if not row or (row["owner"] != actor.name and actor.role != "manager"):
            raise HTTPException(404, "Plan not found.")
        if action and (actor.role != "manager" or actor.name == row["owner"]):
            raise HTTPException(403, "A different manager must review this plan.")
        item = summary(db, row)
        if action:
            if item["state"] != "pending_approval":
                conflict = True
            else:
                item["state"] = {"approve": "approved", "reject": "declined", "expire": "expired"}[action]
                record(db, plan_id, item["state"], actor)
        history = db.execute("SELECT actor,role,state,at FROM events WHERE plan_id=? ORDER BY id",
                             (plan_id,)).fetchall()
        item["history"] = [dict(event) for event in history]
        item["snapshot"] = json.loads(row["snapshot"])
        item["steps"] = [
            {**step, "status": item["state"]}
            if step.get("status") == "awaiting_approval" and item["state"] != "pending_approval"
            else step
            for step in item["snapshot"]["steps"]
        ]
    if conflict:
        raise HTTPException(409, "Review is no longer pending. Refresh the plan.")
    return item
