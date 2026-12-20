"""Manager-reviewed overlays for the repository skill definitions."""

import json
import time
from copy import deepcopy
from hashlib import sha256
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.audit.store import transaction
from app.skills.skill_contract import source_definition, validate_skill_contract


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    revision: int = Field(ge=0)
    action: Literal["propose", "retire", "rollback", "publish", "reject"]
    step: str = Field(default="", max_length=160, pattern=r"^[^\r\n]*$")
    constraint: str = Field(default="", max_length=240, pattern=r"^[^\r\n]*$")
    target: int | None = Field(default=None, ge=0)


def fingerprint(skill):
    return sha256(json.dumps(skill, sort_keys=True).encode()).hexdigest()


def active_definition(source):
    with transaction() as db:
        row = db.execute("""SELECT snapshot,source FROM skill_changes
            WHERE skill=? AND state='published' ORDER BY revision DESC LIMIT 1""",
                         (source["skill_id"],)).fetchone()
    if row is None:
        return source
    if row["source"] != fingerprint(source):
        raise ValueError("Repository skill changed since review.")
    return json.loads(row["snapshot"])


def preview(before, after):
    return {key: {"before": before.get(key, []), "after": after.get(key, [])}
            for key in ("steps", "constraints", "status", "version")
            if before.get(key) != after.get(key)}


def candidate(command, active, versions):
    if command.action == "rollback":
        target = versions.get(command.target)
        if not target or target == active or target.get("status") == "retired":
            raise HTTPException(409, "Select a different, non-retired release.")
        return target
    if active.get("status") == "retired":
        raise HTTPException(409, "Restore a release first.")
    skill = deepcopy(active)
    if command.action == "retire":
        skill["status"] = "retired"
    else:
        if not (command.step or command.constraint):
            raise HTTPException(422, "Add a manual step or constraint.")
        skill["version"] = active["version"].split("+")[0] + f"+review.{command.revision + 1}"
        skill["status"] = "active"
        if command.step:
            skill["steps"].append({"order": skill["steps"][-1]["order"] + 1,
                                   "name": command.step, "action": "manual_review", "tool_name": None})
        if command.constraint:
            skill.setdefault("constraints", []).append(command.constraint)
    validate_skill_contract(skill)
    return skill


def releases(skill_id, actor, command=None):
    try:
        source = source_definition(skill_id)
    except (FileNotFoundError, ValueError):
        raise HTTPException(404, "Valid source skill required.") from None
    digest = fingerprint(source)
    with transaction(write=command is not None) as db:
        rows = db.execute("SELECT * FROM skill_changes WHERE skill=? ORDER BY revision",
                          (skill_id,)).fetchall()
        if rows and rows[0]["source"] != digest:
            raise HTTPException(409, "Source changed. Review the repository baseline.")
        versions = {0: source}
        history = []
        active = source
        for row in rows:
            snapshot = json.loads(row["snapshot"])
            history.append({**dict(row), "snapshot": snapshot, "diff": preview(active, snapshot)})
            if row["state"] == "published":
                active = snapshot
                versions[row["revision"]] = active
        last = history[-1] if history else None
        pending = last if last and last["state"] == "pending" else None
        if command is None:
            return {"baseline": source, "active": active, "history": history,
                    "revision": len(rows), "pending": pending}
        deciding = command.action in ("publish", "reject")
        if len(rows) != command.revision or deciding != bool(pending):
            raise HTTPException(409, "Refresh the current review before continuing.")
        if deciding:
            if pending["actor"] == actor.name:
                raise HTTPException(403, "A second manager must review this change.")
            snapshot = pending["snapshot"]
            action = pending["action"]
            state = "published" if command.action == "publish" else "rejected"
        else:
            snapshot = candidate(command, active, versions)
            action = command.action
            state = "pending"
        db.execute("INSERT INTO skill_changes VALUES(?,?,?,?,?,?,?,?)",
                   (skill_id, len(rows)+1, actor.name, action, state,
                    json.dumps(snapshot), digest, int(time.time())))
        return {"state": state, "revision": len(rows)+1, "diff": preview(active, snapshot)}
