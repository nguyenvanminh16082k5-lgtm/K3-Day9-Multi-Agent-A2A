from typing import Dict, Any
from src.agents.base import BaseAgent
from src.schemas import CaseContext
from src.tools import load_case_facts


INTAKE_SYSTEM_PROMPT = """
You are the Intake Agent in an E-commerce Dispute Resolution Multi-Agent System.
Your task is to analyze customer complaints written in Vietnamese and extract structured routing signals:
1. Identify the primary complaint intent (claim_family: 'late_delivery', 'order_not_completed', or 'duplicate_charge').
2. Extract the claimed_order_id.
"""


class IntakeAgent(BaseAgent):
    """
    Agent ① Intake: Parses customer message in Vietnamese, determines claim_family for routing,
    and validates claimed_order_id against Data Plane.
    """
    def __init__(self):
        super().__init__(
            agent_name="intake_agent",
            system_prompt=INTAKE_SYSTEM_PROMPT
        )

    def run(self, input_case: Dict[str, Any]) -> CaseContext:
        case_id = input_case["case_id"]
        req = input_case.get("customer_request", {})
        claimed_order_id = req.get("claimed_order_id", "")
        message = req.get("message", "")

        # 1. Deterministic Data Plane verification for order_id
        facts = load_case_facts(claimed_order_id)
        order_exists = facts["exists"]

        # 2. Rule-based fallback data for offline execution
        msg_lower = message.lower()
        if "hủy" in msg_lower or "không thể giao" in msg_lower or "không sẵn có" in msg_lower or "không nhận được" in msg_lower:
            claim_family = "order_not_completed"
        elif "thanh toán" in msg_lower or "tiền" in msg_lower or "nhiều lần" in msg_lower:
            claim_family = "duplicate_charge"
        else:
            claim_family = "late_delivery"

        fallback_context = {
            "case_id": case_id,
            "order_id": claimed_order_id,
            "claim_family": claim_family,
            "order_id_verified": order_exists
        }

        prompt = f"Case ID: {case_id}\nClaimed Order ID: {claimed_order_id}\nMessage: {message}"

        # 3. Call LLM Provider (with fallback to fallback_context if offline or unconfigured API key)
        parsed_context = self.provider.generate_structured(
            prompt=prompt,
            response_schema=CaseContext,
            system_prompt=self.system_prompt,
            fallback_data=fallback_context
        )

        return parsed_context
