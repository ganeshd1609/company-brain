from typing import Any

from app.skills.skill_contract import load_skill_definition


def load_skill(skill_id: str) -> dict[str, Any]:
    """Apply refund safety requirements after shared validation."""
    skill = load_skill_definition(skill_id)
    validate_skill(skill)
    return skill


def validate_skill(skill: dict[str, Any]) -> None:
    """Check the basic structure and safety constraints of a skill."""

    if not isinstance(skill, dict):
        raise ValueError("Skill definition must be a YAML mapping.")

    for field in ("skill_id", "name", "version", "steps", "safety"):
        if field not in skill:
            raise ValueError(f"Missing required field: {field}")

    if not isinstance(skill["steps"], list) or not skill["steps"]:
        raise ValueError("A skill must contain at least one step.")

    orders = []

    for step in skill["steps"]:
        for field in ("order", "name", "action", "tool_name"):
            if field not in step:
                raise ValueError(f"Skill step is missing: {field}")

        orders.append(step["order"])

    if len(orders) != len(set(orders)):
        raise ValueError("Skill step order numbers must be unique.")

    if orders != sorted(orders):
        raise ValueError("Skill steps must be ordered by their order field.")

    safety = skill["safety"]

    if safety.get("execute_refund_before_validation") is not False:
        raise ValueError("Refund execution before validation must be disabled.")

    if safety.get("execute_refund_before_required_approval") is not False:
        raise ValueError("Refund execution before approval must be disabled.")


if __name__ == "__main__":
    refund_skill = load_skill("process_refund")

    print(f"Skill loaded: {refund_skill['name']}")
    print(f"Version: {refund_skill['version']}")
    print(f"Total steps: {len(refund_skill['steps'])}")
    print("Skill validation: PASSED")
