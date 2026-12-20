
from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from app.audit.reviews import save_plan
from app.core.identity import Actor, planner, manager
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.services.refund_workflow import plan_refund_from_company_data

from app.skills.skill_registry import discover_skills, get_skill
from app.skills.generic_planner import build_execution_plan
from app.skills import skill_compiler


router = APIRouter(prefix="/api", tags=["Skills"])


class PlanRequest(BaseModel):
    skill_id: str = Field(
        min_length=1,
        description="ID of the skill to plan",
    )
    inputs: dict[str, Any] = Field(default_factory=dict)
    available_tools: list[str] | None = Field(
        default=None,
        description="Tool names available to the planner. Null means unchecked.",
    )


class RefundRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    customer_id: str = Field(pattern=r"^CUST-[0-9]{1,12}$")
    order_id: str = Field(pattern=r"^ORD-[0-9]{1,12}$")
    refund_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    refund_reason: str = Field(min_length=1, max_length=500)
    demo: StrictBool = False


@router.post("/plans/refund")
def check_refund(body: RefundRequest, actor: Actor = Depends(planner)):
    """Evaluate a proposal against TechMart evidence. No approval or payment is issued."""
    result = plan_refund_from_company_data(
        customer_id=body.customer_id, order_id=body.order_id,
        requested_amount=body.refund_amount, refund_reason=body.refund_reason,
        as_of_date=date(2026, 9, 20) if body.demo else None,
    )
    result["demo"] = body.demo
    # The public review stops before any business action, even for eligible orders.
    if result["status"] == "ready_for_execution":
        result["status"] = "eligible"
        result["steps"] = result["steps"][:4]
    for index, step in enumerate(result["steps"], 1):
        step["order"] = index
        step["action"] = "Awaiting manager approval" if step["status"] == "awaiting_approval" else "Checked"
    return save_plan(result, actor)


@router.get("/skills")
def list_skills():
    """List all available skill definitions."""
    try:
        return {"skills": discover_skills()}
    except (ValueError, OSError) as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to discover skills: {exc}",
        ) from exc


@router.get("/skills/{skill_id}")
def retrieve_skill(skill_id: str):
    """Retrieve a validated skill definition."""
    try:
        return get_skill(skill_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Skill not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/plans")
def create_plan(request: PlanRequest, actor: Actor = Depends(planner)):
    """Create a proposed plan without executing any actions."""
    try:
        result = build_execution_plan(
            skill_id=request.skill_id,
            inputs=request.inputs,
            available_tools=(
                set(request.available_tools)
                if request.available_tools is not None
                else None
            ),
        )
        return save_plan(result, actor)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Skill not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/skills/{skill_id}/compile", dependencies=[Depends(manager)])
def compile_skill_endpoint(skill_id: str):
    """Compile a validated skill into a SKILL.md artifact."""
    try:
        output_path = skill_compiler.compile_skill(skill_id)
        return {
            "skill_id": skill_id,
            "status": "compiled",
            "artifact": output_path.relative_to(skill_compiler.PROJECT_ROOT).as_posix(),
            "message": "SKILL.md generated successfully.",
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Skill not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to write the skill artifact.",
        ) from exc
