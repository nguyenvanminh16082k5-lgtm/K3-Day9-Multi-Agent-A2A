from typing import Dict, Any
from src.agents.base import BaseAgent
from src.schemas import AgentFinding, CaseContext
from src.tools import get_payment_reconciliation, load_case_facts, build_evidence_id


class FinanceAgent(BaseAgent):
    """
    Agent ④ Finance: Reconciles payments, detects split payment validity, and handles 0-item cases.
    """
    def __init__(self):
        super().__init__(agent_name="finance_agent", system_prompt="You evaluate financial reconciliation.")

    def run(self, context: CaseContext) -> AgentFinding:
        order_id = context.order_id
        reconciliation = get_payment_reconciliation(order_id)
        facts = load_case_facts(order_id)
        payments = facts.get("payments", [])

        evidences = []
        for p in payments[:2]:
            evidences.append(build_evidence_id("payment", order_id=order_id, payment_sequential=p["payment_sequential"]))

        signals = {
            "n_rows": reconciliation["n_rows"],
            "n_items": reconciliation["n_items"],
            "item_total": reconciliation["item_total"],
            "freight_total": reconciliation["freight_total"],
            "payment_total": reconciliation["payment_total"],
            "reconciled": reconciliation["reconciled"]
        }

        note = "Split payments reconciled" if reconciliation["n_rows"] >= 2 and reconciliation["reconciled"] else "Standard payment"

        return AgentFinding(
            agent=self.agent_name,
            signals=signals,
            evidence_ids=evidences,
            data_complete=True,
            note=note
        )
