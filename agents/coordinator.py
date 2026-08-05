"""
Coordinator Agent - Orchestrates the multi-agent pipeline.

Flow:
  1. Receive case input
  2. Dispatch to Order & Seller Agent
  3. Dispatch to Payment Agent
  4. Dispatch to Delivery Agent
  5. Handoff all data to Policy Agent
  6. Send draft to Verifier Agent
  7. Write output JSON
  8. Log trace
"""

import json
import os
from datetime import datetime, timezone
from typing import Dict, Any, List

from core.data_loader import DataStore
from core.schemas import CaseInput
from core.llm_client import LLMClient
from agents.order_seller_agent import OrderSellerAgent
from agents.payment_agent import PaymentAgent
from agents.delivery_agent import DeliveryAgent
from agents.policy_agent import PolicyAgent
from agents.verifier_agent import VerifierAgent


class CoordinatorAgent:
    """Coordinator Agent: orchestrates the multi-agent dispute resolution pipeline."""

    def __init__(self, data_store: DataStore, llm_client: LLMClient):
        self.data_store = data_store
        self.llm_client = llm_client
        self.agent_name = "coordinator"

        # Initialize sub-agents
        self.order_agent = OrderSellerAgent(data_store)
        self.payment_agent = PaymentAgent(data_store)
        self.delivery_agent = DeliveryAgent()
        self.policy_agent = PolicyAgent(llm_client)
        self.verifier_agent = VerifierAgent(data_store)

        # Trace log entries for current run
        self.trace_entries: List[Dict[str, Any]] = []

    def process_case(self, case_input: CaseInput) -> Dict[str, Any]:
        """
        Process a single dispute case through the multi-agent pipeline.

        Args:
            case_input: Parsed case input

        Returns:
            Dict representing the final output JSON
        """
        case_id = case_input.case_id
        order_id = case_input.customer_request.claimed_order_id

        print(f"\n{'='*60}")
        print(f"Processing case {case_id} (order: {order_id})")
        print(f"{'='*60}")

        self._log_trace(case_id, "coordinator", "start", {
            "order_id": order_id,
            "message": case_input.customer_request.message,
        })

        # ── Step 1: Order & Seller Agent ──
        print(f"\n[Step 1] Order & Seller Agent investigating...")
        order_data = self.order_agent.investigate(order_id)
        self._log_trace(case_id, "order_seller", "query",
                        self.order_agent.get_trace_data(order_data))

        # ── Step 2: Payment Agent ──
        print(f"\n[Step 2] Payment Agent investigating...")
        payment_data = self.payment_agent.investigate(order_id)

        # Check payment match against order totals
        self.payment_agent.check_payment_match(
            payment_data, order_data.item_total, order_data.freight_total
        )
        self._log_trace(case_id, "payment", "query",
                        self.payment_agent.get_trace_data(payment_data))

        # ── Step 3: Delivery Agent ──
        print(f"\n[Step 3] Delivery Agent analyzing...")
        delivery_data = self.delivery_agent.investigate(order_data)
        self._log_trace(case_id, "delivery", "analyze",
                        self.delivery_agent.get_trace_data(delivery_data))

        # ── Step 4: Policy Agent ──
        print(f"\n[Step 4] Policy Agent evaluating rules...")
        policy_result = self.policy_agent.evaluate(
            order_data, payment_data, delivery_data
        )
        self._log_trace(case_id, "policy", "evaluate",
                        self.policy_agent.get_trace_data(policy_result))

        # ── Step 5: Build output ──
        print(f"\n[Step 5] Building output...")
        output = self._build_output(case_id, order_data, payment_data, policy_result)

        # ── Step 6: Verifier Agent ──
        print(f"\n[Step 6] Verifier Agent validating...")
        is_valid, verification = self.verifier_agent.verify(output)
        self._log_trace(case_id, "verifier", "validate",
                        self.verifier_agent.get_trace_data(verification))

        if not is_valid:
            print(f"  [Coordinator] WARNING: Verification found issues, attempting auto-fix...")
            output = self._auto_fix(output, verification)
            # Re-verify after fix
            is_valid_2, verification_2 = self.verifier_agent.verify(output)
            if not is_valid_2:
                print(f"  [Coordinator] Output still has issues after auto-fix")

        self._log_trace(case_id, "coordinator", "complete", {
            "primary_issue": output["assessment"]["primary_issue"],
            "case_status": output["assessment"]["case_status"],
            "recommended_refund": output["financial_resolution"]["recommended_refund_brl"],
        })

        print(f"\n[OK] Case {case_id} completed: {output['assessment']['primary_issue']}")
        return output

    def _build_output(
        self,
        case_id: str,
        order_data,
        payment_data,
        policy_result,
    ) -> Dict[str, Any]:
        """Build the output JSON dictionary from agent results."""
        order_id = order_data.order_id

        # Build affected entities
        item_ids = [
            f"{order_id}:{item['order_item_id']}"
            for item in order_data.items[:5]
        ]
        payment_ids = [
            f"{order_id}:{p['payment_sequential']}"
            for p in payment_data.payments[:5]
        ]

        # Build responsible parties
        responsible_parties = []
        if policy_result.responsible_party_type:
            responsible_parties.append({
                "party_type": policy_result.responsible_party_type,
                "party_id": policy_result.responsible_party_id,
            })

        output = {
            "case_id": case_id,
            "assessment": {
                "primary_issue": policy_result.primary_issue,
                "case_status": policy_result.case_status,
                "confidence": policy_result.confidence,
            },
            "affected_entities": {
                "order_ids": [order_id] if order_data.order_found else [],
                "item_ids": item_ids,
                "seller_ids": order_data.seller_ids[:5],
                "payment_ids": payment_ids,
            },
            "root_cause_analysis": {
                "ranked_causes": [
                    {"cause_code": policy_result.root_cause_code, "rank": 1}
                ],
                "responsible_parties": responsible_parties,
            },
            "evidence_ids": policy_result.evidence_ids,
            "financial_resolution": {
                "currency": "BRL",
                "item_total_brl": order_data.item_total,
                "freight_total_brl": order_data.freight_total,
                "payment_total_brl": payment_data.payment_total,
                "recommended_refund_brl": policy_result.recommended_refund,
            },
            "resolution_actions": [policy_result.resolution_action],
        }

        return output

    def _auto_fix(self, output: dict, verification) -> dict:
        """Attempt to auto-fix common validation issues."""
        # Fix: trim lists to limits
        if len(output.get("evidence_ids", [])) > 10:
            output["evidence_ids"] = output["evidence_ids"][:10]

        entities = output.get("affected_entities", {})
        for key in ["order_ids", "item_ids", "seller_ids", "payment_ids"]:
            if len(entities.get(key, [])) > 5:
                entities[key] = entities[key][:5]

        rca = output.get("root_cause_analysis", {})
        if len(rca.get("ranked_causes", [])) > 3:
            rca["ranked_causes"] = rca["ranked_causes"][:3]
        if len(rca.get("responsible_parties", [])) > 3:
            rca["responsible_parties"] = rca["responsible_parties"][:3]

        if len(output.get("resolution_actions", [])) > 5:
            output["resolution_actions"] = output["resolution_actions"][:5]

        return output

    def _log_trace(
        self, case_id: str, agent: str, action: str, data: Dict[str, Any]
    ):
        """Add a trace entry for logging."""
        entry = {
            "case_id": case_id,
            "agent": agent,
            "action": action,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": data,
        }
        self.trace_entries.append(entry)

    def get_all_traces(self) -> List[Dict[str, Any]]:
        """Get all trace entries accumulated during processing."""
        return self.trace_entries

    def clear_traces(self):
        """Clear trace entries (call before new run)."""
        self.trace_entries = []
