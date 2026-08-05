from typing import Dict, Any
from src.agents.base import BaseAgent
from src.schemas import AgentFinding, CaseContext
from src.tools import get_delivery_timeline, build_evidence_id


class LogisticsAgent(BaseAgent):
    """
    Agent ③ Logistics: Evaluates delivery timeline and estimates compliance.
    """
    def __init__(self):
        super().__init__(agent_name="logistics_agent", system_prompt="You evaluate delivery timelines.")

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

        return AgentFinding(
            agent=self.agent_name,
            signals=signals,
            evidence_ids=evidences,
            data_complete=True,
            note=note
        )
