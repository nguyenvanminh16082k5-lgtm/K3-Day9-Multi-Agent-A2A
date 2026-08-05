from typing import Dict, Any
from src.agents.base import BaseAgent
from src.schemas import AgentFinding, CaseContext
from src.tools import get_order_status, get_item_handoff, build_evidence_id


FULFILLMENT_SYSTEM_PROMPT = """
You are the Fulfillment Agent in an E-commerce Dispute Resolution Multi-Agent System.
Your task is to analyze order fulfillment status and seller handoff limit date compliance:
1. Check order status (delivered, canceled, unavailable).
2. Determine if carrier pickup date breached any seller's shipping limit date.
3. Construct valid evidence IDs for order, items, and breaching sellers.
"""


class FulfillmentAgent(BaseAgent):
    """
    Agent ② Fulfillment: Evaluates order status and seller handoff limit date compliance
    using Data Plane tools and Provider LLM structured outputs.
    """
    def __init__(self):
        super().__init__(
            agent_name="fulfillment_agent",
            system_prompt=FULFILLMENT_SYSTEM_PROMPT
        )

    def run(self, context: CaseContext) -> AgentFinding:
        order_id = context.order_id
        status_info = get_order_status(order_id)
        handoff_info = get_item_handoff(order_id)

        # 1. Build evidence IDs deterministically
        evidences = [build_evidence_id("order", order_id=order_id)]
        for item in handoff_info.get("items", [])[:2]:
            evidences.append(build_evidence_id("item", order_id=order_id, order_item_id=item["order_item_id"]))
        for seller_id in handoff_info.get("breaching_seller_ids", [])[:2]:
            evidences.append(build_evidence_id("seller", seller_id=seller_id))

        unique_evidences = list(dict.fromkeys(evidences))

        signals = {
            "status": status_info["status"],
            "handoff_breach": handoff_info["handoff_breach"],
            "breaching_seller_ids": handoff_info["breaching_seller_ids"]
        }

        note = "Seller handoff limit date breached" if handoff_info["handoff_breach"] else "Seller handoff on time or status exception"

        fallback_finding = {
            "agent": self.agent_name,
            "signals": signals,
            "evidence_ids": unique_evidences,
            "data_complete": True,
            "note": note
        }

        prompt = f"Case ID: {context.case_id}\nOrder ID: {order_id}\nOrder Status: {status_info['status']}\nHandoff Breach: {handoff_info['handoff_breach']}\nBreaching Sellers: {handoff_info['breaching_seller_ids']}"

        # 2. Call LLM Provider (with fallback to fallback_finding if offline/unconfigured API key)
        finding = self.provider.generate_structured(
            prompt=prompt,
            response_schema=AgentFinding,
            system_prompt=self.system_prompt,
            fallback_data=fallback_finding
        )

        return finding
