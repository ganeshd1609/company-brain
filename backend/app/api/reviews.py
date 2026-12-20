from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict

from app.audit.reviews import list_plans, review
from app.services.sandbox import Command, Run, sandbox
from app.core.identity import Actor, current_actor, manager, planner

router = APIRouter(prefix="/api", tags=["Reviews"])


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["approve", "reject", "expire"]


@router.get("/me")
def me(actor: Actor = Depends(current_actor)):
    return actor


@router.get("/plans")
def history(before: int | None = Query(None, gt=0), pending: bool = False,
            actor: Actor = Depends(planner)):
    return list_plans(actor, before, pending)


@router.get("/plans/{plan_id}")
def details(plan_id: str, actor: Actor = Depends(planner)):
    return review(plan_id, actor)


@router.post("/plans/{plan_id}/decision")
def decide(plan_id: str, body: Decision, actor: Actor = Depends(manager)):
    return review(plan_id, actor, body.action)


@router.get("/plans/{plan_id}/sandbox")
def simulation_status(plan_id: str, actor: Actor = Depends(planner)) -> Run:
    return sandbox(plan_id, actor)


@router.post("/plans/{plan_id}/sandbox")
def simulation_step(plan_id: str, body: Command, actor: Actor = Depends(planner)) -> Run:
    return sandbox(plan_id, actor, body)
