"""Load a privately reviewed onboarding checklist for synthetic simulations."""

from datetime import date
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.config import PROJECT_ROOT, settings

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class Rules(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: Label
    version: Label
    role: Literal["manager"]
    effective_from: date
    effective_until: date | None = None
    departments: list[Label] = Field(min_length=1)
    tasks: list[Label] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_scope(self):
        if len(self.tasks) != len(set(self.tasks)):
            raise ValueError("Use an independently reviewed checklist with distinct tasks.")
        if self.effective_until and self.effective_until < self.effective_from:
            raise ValueError("Invalid policy interval.")
        return self


class Checklist(Rules):
    approval_reference: Label
    status: Literal["approved"]

    @model_validator(mode="after")
    def exclude_training(self):
        if self.id in {"DEMO-HR-001", "TM-HR-001"}:
            raise ValueError("Training policies cannot grant organizational approval.")
        return self


class Demo(Rules):
    id: Literal["TM-HR-001"]
    status: Literal["draft"]


def configured():
    return bool(settings.HR_POLICY_FILE or settings.HR_POLICY_SHA256)


def read_policy():
    path = Path(settings.HR_POLICY_FILE)
    if not path.is_absolute() or path.resolve().is_relative_to(PROJECT_ROOT.resolve()):
        raise ValueError("Use an absolute path outside this checkout.")
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    if digest != settings.HR_POLICY_SHA256:
        raise ValueError("Unreviewed policy content.")
    return Checklist.model_validate_json(raw), digest


def describe():
    try:
        policy, _ = read_policy()
    except (OSError, ValueError, RuntimeError):
        return {"mode": "blocked", "label": "Check the private HR policy configuration."}
    return {"mode": "configured", "label": f"{policy.id} v{policy.version}"}


def evaluate(policy, digest, department, start_date, mode):
    if department not in policy.departments or start_date < policy.effective_from or (
        policy.effective_until and start_date > policy.effective_until
    ):
        raise ValueError("The policy does not cover this department or start date.")
    return {"policy": f"{policy.id} v{policy.version}", "tasks": policy.tasks,
            "policy_sha256": digest, "policy_mode": mode}
