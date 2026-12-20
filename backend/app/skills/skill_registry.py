
from typing import Any

from app.skills import skill_contract


def discover_skills() -> list[dict[str, Any]]:
    """Discover and validate all available skill definitions."""

    discovered = []

    if not skill_contract.SKILL_DIRECTORY.is_dir():
        return discovered

    for skill_file in sorted(skill_contract.SKILL_DIRECTORY.glob("*.yaml")):
        skill_id = skill_file.stem
        try:
            skill = skill_contract.load_skill_definition(skill_id)
        except skill_contract.RetiredSkill:
            continue

        discovered.append(
            {
                "skill_id": skill["skill_id"],
                "name": skill["name"],
                "version": skill["version"],
                "description": skill["description"].strip(),
                "risk_level": skill.get("risk_level", "unspecified"),
                "status": skill.get("status", "draft"),
                "step_count": len(skill["steps"]),
            }
        )

    return discovered


def get_skill(skill_id: str) -> dict[str, Any]:
    """Retrieve one skill by its ID."""

    return skill_contract.load_skill_definition(skill_id)
