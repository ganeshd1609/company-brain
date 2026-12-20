"""Only server-implemented, read-only capabilities can support policy checks."""

PLANNING_TOOLS = frozenset({"customer_lookup", "order_lookup", "refund_rule_engine"})


def missing_capabilities(skill, steps=None):
    required = {s["tool_name"] for s in skill["steps"]
                if s.get("tool_name") and (steps is None or s["name"] in steps)}
    return sorted(required - PLANNING_TOOLS)
