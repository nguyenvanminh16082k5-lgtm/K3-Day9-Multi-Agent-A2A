from typing import Dict, Any
from src.agents.base import BaseAgent
from src.schemas import AgentFinding, CaseContext
from src.tools import get_order_status, get_item_handoff, build_evidence_id


class FulfillmentAgent(BaseAgent):
    """
    Agent ② Fulfillment: Evaluates order status and seller handoff limit date compliance.
    """
    def __init__(self):
        super().__init__(agent_name="fulfillment_agent", system_prompt="You evaluate order fulfillment and seller handoffs.")

    def run(self, context: CaseContext) -> AgentFinding:
        order_id = context.order_id
        status_info = get_order_status(order_id)
        handoff_info = get_item_handoff(order_id)

        evidences = [build_evidence_id("order", order_id=order_id)]
        for item in handoff_info.get("items", [])[:2]:
            evidences.append(build_evidence_id("item", order_id=order_id, order_item_id=item["order_item_id"]))
        for seller_id in handoff_info.get("breaching_seller_ids", [])[:2]:
            evidences.append(build_evidence_id("seller", seller_id=seller_id))

        signals = {
            "status": status_info["status"],
            "handoff_breach": handoff_info["handoff_breach"],
            "breaching_seller_ids": handoff_info["breaching_seller_ids"]
        }

        note = "Seller handoff limit date breached" if handoff_info["handoff_breach"] else "Seller handoff on time or status exception"

        return AgentFinding(
            agent=self.agent_name,
            signals=signals,
            evidence_ids=list(dict.fromkeys(evidences)),
            data_complete=True,
            note=note
        )
