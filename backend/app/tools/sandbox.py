"""Pure test adapters. No credentials, network access or business integrations."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


Tool = Literal["refund_service", "ticket_service", "notification_service"]
Effect = Literal["refund_simulated", "ticket_updated", "notification_simulated"]
TOOLS = ("refund_service", "ticket_service", "notification_service")
PERMISSIONS = {role: frozenset(TOOLS) for role in ("requester", "agent", "manager")}
TIMEOUT_SECONDS = 2.0
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="dry-run")


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    order_id: str = Field(pattern=r"^ORD-[0-9]{1,12}$")
    customer_id: str = Field(pattern=r"^CUST-[0-9]{1,12}$")
    amount: Decimal = Field(gt=0, decimal_places=2, max_digits=14)


class Receipt(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    simulated: Literal[True]
    tool: Tool
    effect: Effect
    order_id: str
    reference: str


def refund(data):
    return {"simulated": True, "tool": "refund_service", "order_id": data.order_id,
            "effect": "refund_simulated", "reference": f"SIM-REFUND-{data.order_id}"}


def ticket(data):
    return {"simulated": True, "tool": "ticket_service", "order_id": data.order_id,
            "effect": "ticket_updated", "reference": f"SIM-TICKET-{data.order_id}"}


def notify(data):
    return {"simulated": True, "tool": "notification_service", "order_id": data.order_id,
            "effect": "notification_simulated", "reference": f"SIM-NOTICE-{data.order_id}"}


ADAPTERS = {
    "refund_service": (refund, "refund_simulated"),
    "ticket_service": (ticket, "ticket_updated"),
    "notification_service": (notify, "notification_simulated"),
}


def simulate(tool: Tool, data: ToolInput) -> Receipt:
    # Workers only produce values. A late worker cannot write a receipt.
    adapter, effect = ADAPTERS[tool]
    result = _pool.submit(adapter, data).result(timeout=TIMEOUT_SECONDS)
    receipt = Receipt.model_validate(result, strict=True)
    if (receipt.tool, receipt.order_id, receipt.effect) != (tool, data.order_id, effect):
        raise ValueError("Mismatched sandbox response")
    return receipt
