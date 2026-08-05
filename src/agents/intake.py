from typing import Dict, Any
from src.agents.base import BaseAgent
from src.schemas import CaseContext
from src.tools import load_case_facts


class IntakeAgent(BaseAgent):
    """
    Agent ① Intake: Parses customer message, determines claim_family for routing,
    and validates order_id against Data Plane.
    """
    def __init__(self):
        super().__init__(agent_name="intake_agent", system_prompt="You parse customer complaints for routing.")

    def run(self, input_case: Dict[str, Any]) -> CaseContext:
        case_id = input_case["case_id"]
        req = input_case.get("customer_request", {})
        claimed_order_id = req.get("claimed_order_id", "")
        message = req.get("message", "").lower()

        # Deterministic claim family classification for routing
        if "trễ" in message or "chậm" in message or "thời gian" in message:
            claim_family = "late_delivery"
        elif "hủy" in message or "không thể giao" in message or "không nhận được" in message:
            claim_family = "order_not_completed"
        elif "thanh toán" in message or "tiền" in message:
            claim_family = "duplicate_charge"
        else:
            claim_family = "late_delivery"

        facts = load_case_facts(claimed_order_id)
        order_exists = facts["exists"]

        return CaseContext(
            case_id=case_id,
            order_id=claimed_order_id,
            claim_family=claim_family,
            order_id_verified=order_exists
        )
