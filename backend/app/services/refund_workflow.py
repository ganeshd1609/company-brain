import hashlib
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from app.policies.refund_evidence import check_policy
from app.services.techmart_service import validate_refund_request
from app.skills.execution_planner import create_execution_plan
from app.skills.skill_loader import load_skill
from app.tools.registry import missing_capabilities
from app.tools.sandbox import TOOLS

CHECKS = {
    "validate_customer": "customer_lookup",
    "retrieve_order": "order_lookup",
    "check_eligibility": "refund_rule_engine",
    "evaluate_policy": "refund_rule_engine",
}


def plan_refund_from_company_data(
    customer_id: str,
    order_id: str,
    as_of_date: date | None = None,
    *,
    requested_amount: Decimal | None = None,
    refund_reason: str | None = None,
) -> dict[str, Any]:
    """Plan a full refund without granting approval or invoking business tools."""
    today = as_of_date or date.today()
    result = {
        "mode": "policy", "skill_id": "process_refund",
        "customer_id": customer_id, "order_id": order_id,
        "as_of_date": today, "refund_reason": refund_reason,
        "requested_amount": requested_amount, "recorded_amount": None,
        "policy": None, "evidence": [], "eligible": None,
        "approval_required": None, "required_role": None,
        "execution_started": False, "execution_allowed": False,
        "steps": [], "missing_tools": [], "tools_checked": False,
    }

    def stop(stage, reason, status="blocked"):
        return {**result, "stop_at": stage, "reason": reason, "decision": status,
                "status": status, "eligible": False if status == "rejected" else None}

    try:
        skill = load_skill("process_refund")
        if skill.get("status") != "active":
            return stop("skill", "Only active skills can be evaluated.")
        result["policy"] = check_policy(skill)
        result["evidence"].append(result["policy"]["source"])
        steps = skill["steps"]
        if ([step["name"] for step in steps[:6]] !=
                [*CHECKS, "request_manager_approval", "execute_refund"]
                or any(s["tool_name"] != CHECKS[s["name"]] for s in steps[:4])
                or any(s.get("requires_approval") is not True for s in steps[4:6])
                or [s["action"] for s in steps[5:8]] != [
                    "execute_refund", "update_support_ticket", "notify_customer"]
                or tuple(s["tool_name"] for s in steps[5:8]) != TOOLS):
            return stop("skill", "The refund workflow conflicts with the approved procedure.")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return stop("policy", "Required skill or policy evidence is missing or inconsistent.")

    result["tools_checked"] = True
    result["missing_tools"] = missing_capabilities(skill, CHECKS)
    if result["missing_tools"]:
        return stop("tools", "Required server-side checks are unavailable.")

    try:
        validation = validate_refund_request(customer_id, order_id, today)
        if not validation["customer"] or not validation["order"]:
            return stop("records", validation["reason"])
        result["evidence"].append(f"customers.json#{customer_id}")
        order = validation["order"]
        if not order.get("customer_id"):
            return stop("records", "Missing order owner.")
        if order["customer_id"] != customer_id:
            return stop("ownership", validation["reason"], "rejected")
        result["evidence"].append(f"orders.json#{order_id}")
        amount = Decimal(str(order["amount"]))
        if not amount.is_finite() or amount <= 0 or amount != amount.quantize(Decimal("0.01")):
            raise ValueError("Invalid amount")
    except (OSError, ValueError, InvalidOperation, KeyError, TypeError):
        return stop("records", "Order or customer evidence is missing, invalid or conflicting.")

    result["recorded_amount"] = amount
    if requested_amount is not None:
        if requested_amount > amount:
            return stop("amount", "Requested amount exceeds the order total.", "rejected")
        if requested_amount < amount:
            return stop("amount", "Partial refunds need manual review. Only full refunds are supported.")
    if not validation["valid"]:
        return stop("eligibility", validation["reason"], "rejected")

    plan = create_execution_plan(
        customer_id=customer_id, order_id=order_id, refund_amount=order["amount"],
        customer_valid=True, order_valid=True, eligible=validation["eligible"],
        already_refunded=validation["already_refunded"], skill=skill,
    )
    return {
        **result, **plan, "eligible": True,
        "evidence_digest": hashlib.sha256(json.dumps(
            [skill, result["policy"], validation["customer"], order],
            sort_keys=True, separators=(",", ":"),
        ).encode()).hexdigest(),
        "stop_at": "request_manager_approval" if plan["approval_required"] else "policy_review",
        "validation": {"valid": True, "reason": validation["reason"],
                       "days_since_delivery": validation["days_since_delivery"]},
    }


if __name__ == "__main__":
    result = plan_refund_from_company_data(
        customer_id="CUST-1001",
        order_id="ORD-18291",
        as_of_date=date(2026, 9, 20),
    )

    print("Company Brain â€” Data-backed Refund Plan")
    print("-" * 42)
    print(f"Order: {result['order_id']}")
    print(f"Status: {result['status']}")
    print(f"Reason: {result['reason']}")
    print(f"Approval required: {result.get('approval_required', False)}")

    print("\nSteps:")
    for step in result["steps"]:
        print(f"- {step['name']}: {step['status']}")

