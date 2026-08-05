from typing import Dict, Any
from src.agents.base import BaseAgent
from src.schemas import AgentFinding, CaseContext
from src.tools import get_delivery_timeline, build_evidence_id


LOGISTICS_SYSTEM_PROMPT = """
You are the Logistics Agent in an E-commerce Dispute Resolution Multi-Agent System.
Your task is to evaluate actual delivery dates versus estimated delivery dates:
1. Compare delivered_at with estimated_at.
2. Determine if the carrier delivered the order late and calculate days_late.
3. Construct valid evidence IDs for orders and delivery timelines.
"""


class LogisticsAgent(BaseAgent):
    """
    Agent ③ Logistics: Evaluates delivery timeline and estimates compliance
    using Data Plane tools and Provider LLM structured outputs.
    """
    def __init__(self):
        super().__init__(
            agent_name="logistics_agent",
            system_prompt=LOGISTICS_SYSTEM_PROMPT
        )

    def run(self, context: CaseContext) -> AgentFinding:
        order_id = context.order_id
        timeline = get_delivery_timeline(order_id)

        evidences = [build_evidence_id("order", order_id=order_id)]
        signals = {
            "delivered_at": timeline["delivered_at"],
            "estimated_at": timeline["estimated_at"],
            "is_late": timeline["is_late"],
            "days_late": timeline["days_late"]
        }

        note = f"Delivery is late by {timeline['days_late']} days" if timeline["is_late"] else "Delivery within estimate"

        fallback_finding = {
            "agent": self.agent_name,
            "signals": signals,
            "evidence_ids": evidences,
            "data_complete": True,
            "note": note
        }

        prompt = f"Case ID: {context.case_id}\nOrder ID: {order_id}\nDelivered At: {timeline['delivered_at']}\nEstimated At: {timeline['estimated_at']}\nIs Late: {timeline['is_late']}\nDays Late: {timeline['days_late']}"

        # Call LLM Provider (with fallback to fallback_finding if offline/unconfigured API key)
        finding = self.provider.generate_structured(
            prompt=prompt,
            response_schema=AgentFinding,
            system_prompt=self.system_prompt,
            fallback_data=fallback_finding
        )

        return finding
