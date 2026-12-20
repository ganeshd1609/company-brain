"""Review this pinned policy together with changes to the refund rules."""

from hashlib import sha256

from app.core.config import PROJECT_ROOT
from app.policies import rule_engine

POLICY = PROJECT_ROOT / "data/documents/refund_policy_v2.1.md"
POLICY_ID = "TM-REFUND-001"
POLICY_VERSION = "2.1"
# Normalized UTF-8 policy reviewed against the eligibility and approval rules.
POLICY_DIGEST = "8a92cb13cf7ab4745a4ba65b378efda719a113e29dbb69e049982aba43fc9364"


def check_policy(skill):
    body = POLICY.read_text(encoding="utf-8").strip()
    if (sha256(body.encode()).hexdigest() != POLICY_DIGEST
            or skill.get("policy_reference") != POLICY_ID
            or skill.get("policy_version") != POLICY_VERSION
            or rule_engine.REFUND_THRESHOLD != 50000
            or skill.get("approval") != {
                "required_when": "refund_amount > 50000",
                "role": "Customer Operations Manager",
                "block_execution_until_approved": True,
            }
            or skill["safety"].get("reject_already_refunded_orders") is not True):
        raise ValueError("Policy evidence mismatch")
    return {"id": POLICY_ID, "version": POLICY_VERSION, "source": POLICY.name,
            "sha256": POLICY_DIGEST}
