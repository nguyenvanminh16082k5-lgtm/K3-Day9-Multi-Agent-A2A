from typing import Dict, Any
from src.agents.base import BaseAgent
from src.schemas import AgentFinding, CaseContext
from src.tools import get_payment_reconciliation, load_case_facts, build_evidence_id


FINANCE_SYSTEM_PROMPT = """
You are the Finance Agent in an E-commerce Dispute Resolution Multi-Agent System.
Your task is to evaluate payment transactions and financial reconciliation:
1. Reconcile item_total + freight_total against payment_total (tolerance 0.10 BRL).
2. Detect valid split payments (multiple payment rows reconciled).
3. Handle 0-item order cases appropriately.
4. Construct valid evidence IDs for payment rows.
"""


class FinanceAgent(BaseAgent):
    """
    Agent ④ Finance: Reconciles payments, detects split payment validity, and handles 0-item cases
    using Data Plane tools and Provider LLM structured outputs.
    """
    def __init__(self):
        super().__init__(
            agent_name="finance_agent",
            system_prompt=FINANCE_SYSTEM_PROMPT
        )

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

        fallback_finding = {
            "agent": self.agent_name,
            "signals": signals,
            "evidence_ids": evidences,
            "data_complete": True,
            "note": note
        }

        prompt = f"Case ID: {context.case_id}\nOrder ID: {order_id}\nPayment Rows: {reconciliation['n_rows']}\nItems: {reconciliation['n_items']}\nItem Total: {reconciliation['item_total']}\nFreight Total: {reconciliation['freight_total']}\nPayment Total: {reconciliation['payment_total']}\nReconciled: {reconciliation['reconciled']}"

        # Call LLM Provider (with fallback to fallback_finding if offline/unconfigured API key)
        finding = self.provider.generate_structured(
            prompt=prompt,
            response_schema=AgentFinding,
            system_prompt=self.system_prompt,
            fallback_data=fallback_finding
        )

        return finding
