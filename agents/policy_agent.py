"""
Policy Agent - Applies EC_POLICY_V1 business rules in priority order.

Business Rules (in priority order):
  1. canceled_order_paid:     order_status=canceled AND payment>0 → full refund
  2. unavailable_order_paid:  order_status=unavailable AND payment>0 → full refund
  3. late_delivery_seller:    late AND seller handed off late → freight refund
  4. late_delivery_logistics: late AND seller on time → freight refund
  5. valid_split_payment:     ≥2 payments AND matches order total → explain
  6. unsupported_late_claim:  not late AND payment ok → reject
"""

from typing import Optional, List, Dict, Any

import pandas as pd

from agents.order_seller_agent import OrderData
from agents.payment_agent import PaymentData
from agents.delivery_agent import DeliveryAnalysis
from core.llm_client import LLMClient
from core import evidence as ev


class PolicyResult:
    """Structured result from Policy Agent."""

    def __init__(self):
        self.primary_issue: str = ""
        self.case_status: str = ""          # "action_required" or "no_action"
        self.confidence: float = 0.0
        self.root_cause_code: str = ""
        self.responsible_party_type: Optional[str] = None
        self.responsible_party_id: Optional[str] = None
        self.recommended_refund: float = 0.0
        self.resolution_action: str = ""
        self.evidence_ids: List[str] = []
        self.rule_matched: bool = False


class PolicyAgent:
    """Agent that applies EC_POLICY_V1 rules to determine dispute resolution."""

    def __init__(self, llm_client: LLMClient):
        self.llm_client = llm_client
        self.agent_name = "policy"

    def evaluate(
        self,
        order_data: OrderData,
        payment_data: PaymentData,
        delivery_data: DeliveryAnalysis,
    ) -> PolicyResult:
        """
        Evaluate a case against all business rules in priority order.
        The FIRST matching rule determines the result.

        Args:
            order_data: From OrderSellerAgent
            payment_data: From PaymentAgent
            delivery_data: From DeliveryAgent

        Returns:
            PolicyResult with the resolution
        """
        result = PolicyResult()

        if not order_data.order_found:
            # Order not found - can't evaluate
            result.primary_issue = "unsupported_late_claim"
            result.case_status = "no_action"
            result.root_cause_code = "DELIVERY_WITHIN_ESTIMATE"
            result.resolution_action = "reject_late_refund"
            result.confidence = 0.5
            return result

        order_id = order_data.order_id

        # ── Rule 1: canceled_order_paid ──
        if order_data.order_status == "canceled" and payment_data.payment_total > 0:
            result.primary_issue = "canceled_order_paid"
            result.case_status = "action_required"
            result.root_cause_code = "ORDER_CANCELED_AFTER_PAYMENT"
            result.responsible_party_type = "platform"
            result.responsible_party_id = "OLIST_PLATFORM"
            result.recommended_refund = payment_data.payment_total
            result.resolution_action = "issue_full_refund"
            result.rule_matched = True

        # ── Rule 2: unavailable_order_paid ──
        elif order_data.order_status == "unavailable" and payment_data.payment_total > 0:
            result.primary_issue = "unavailable_order_paid"
            result.case_status = "action_required"
            result.root_cause_code = "ORDER_UNAVAILABLE_AFTER_PAYMENT"
            result.responsible_party_type = "platform"
            result.responsible_party_id = "OLIST_PLATFORM"
            result.recommended_refund = payment_data.payment_total
            result.resolution_action = "issue_full_refund"
            result.rule_matched = True

        # ── Rule 3: late_delivery_seller ──
        elif delivery_data.is_late and delivery_data.seller_late:
            result.primary_issue = "late_delivery_seller"
            result.case_status = "action_required"
            result.root_cause_code = "SELLER_HANDOFF_AFTER_LIMIT"
            result.responsible_party_type = "seller"
            result.responsible_party_id = delivery_data.late_seller_id
            result.recommended_refund = order_data.freight_total
            result.resolution_action = "refund_freight"
            result.rule_matched = True

        # ── Rule 4: late_delivery_logistics ──
        elif delivery_data.is_late and not delivery_data.seller_late:
            result.primary_issue = "late_delivery_logistics"
            result.case_status = "action_required"
            result.root_cause_code = "CARRIER_DELIVERED_AFTER_ESTIMATE"
            result.responsible_party_type = "logistics_provider"
            result.responsible_party_id = "LOGISTICS_PROVIDER"
            result.recommended_refund = order_data.freight_total
            result.resolution_action = "refund_freight"
            result.rule_matched = True

        # ── Rule 5: valid_split_payment ──
        elif payment_data.payment_count >= 2 and payment_data.payment_matches_order:
            result.primary_issue = "valid_split_payment"
            result.case_status = "no_action"
            result.root_cause_code = "MULTIPLE_PAYMENTS_RECONCILED"
            result.recommended_refund = 0.0
            result.resolution_action = "explain_valid_split_payment"
            result.rule_matched = True

        # ── Rule 6: unsupported_late_claim (fallback) ──
        else:
            result.primary_issue = "unsupported_late_claim"
            result.case_status = "no_action"
            result.root_cause_code = "DELIVERY_WITHIN_ESTIMATE"
            result.recommended_refund = 0.0
            result.resolution_action = "reject_late_refund"
            result.rule_matched = True

        # Round refund to 2 decimal places
        result.recommended_refund = round(result.recommended_refund, 2)

        # Build evidence IDs
        result.evidence_ids = self._build_evidence(
            order_data, payment_data, result.root_cause_code
        )

        # Get confidence score (LLM or deterministic)
        evidence_summary = (
            f"order_status={order_data.order_status}, "
            f"payment_total={payment_data.payment_total}, "
            f"is_late={delivery_data.is_late}, "
            f"seller_late={delivery_data.seller_late}, "
            f"payment_count={payment_data.payment_count}, "
            f"payment_matches={payment_data.payment_matches_order}"
        )
        data_completeness = self._data_completeness(
            result.primary_issue, order_data, payment_data, delivery_data
        )
        result.confidence = self.llm_client.get_confidence(
            result.primary_issue, evidence_summary, data_completeness
        )

        print(
            f"  [PolicyAgent] Result: "
            f"issue={result.primary_issue}, "
            f"status={result.case_status}, "
            f"refund={result.recommended_refund}, "
            f"action={result.resolution_action}, "
            f"confidence={result.confidence}"
        )

        return result

    def _data_completeness(
        self,
        primary_issue: str,
        order_data: OrderData,
        payment_data: PaymentData,
        delivery_data: DeliveryAnalysis,
    ) -> float:
        """
        Completeness is judged only on the fields the matched rule actually reads.

        A canceled/unavailable order never carries delivery timestamps, so the
        delivery agent cannot analyze it - that is expected, not missing data.
        """
        if not order_data.order_found:
            return 0.5

        if primary_issue in ("canceled_order_paid", "unavailable_order_paid"):
            # Needs order_status + payment rows only.
            return 1.0 if payment_data.payment_count > 0 else 0.85

        if primary_issue in ("late_delivery_seller", "late_delivery_logistics"):
            # Needs both delivery timestamps; seller verdict needs the carrier date.
            if not delivery_data.can_analyze:
                return 0.85
            if pd.isna(delivery_data.delivered_carrier_date) or not order_data.has_items:
                return 0.9
            return 1.0

        # valid_split_payment / unsupported_late_claim: reconciliation over
        # payment rows and item rows, plus the on-time delivery check.
        if payment_data.payment_count == 0:
            return 0.85
        if primary_issue == "unsupported_late_claim" and not delivery_data.can_analyze:
            return 0.85
        return 1.0

    def _build_evidence(
        self,
        order_data: OrderData,
        payment_data: PaymentData,
        root_cause_code: str,
    ) -> List[str]:
        """Build evidence ID list from data, respecting the 10 evidence limit."""
        evidence_ids = []

        # Always include order evidence
        evidence_ids.append(ev.order_evidence(order_data.order_id))

        # Item evidence (up to first few items to stay within limit)
        for item in order_data.items[:3]:
            evidence_ids.append(
                ev.item_evidence(order_data.order_id, item["order_item_id"])
            )

        # Payment evidence (up to first few payments)
        for payment in payment_data.payments[:3]:
            evidence_ids.append(
                ev.payment_evidence(order_data.order_id, payment["payment_sequential"])
            )

        # Seller evidence
        for seller_id in order_data.seller_ids[:2]:
            evidence_ids.append(ev.seller_evidence(seller_id))

        # Policy evidence
        evidence_ids.append(ev.policy_evidence(root_cause_code))

        # Enforce max 10 evidence IDs
        return evidence_ids[:10]

    def get_trace_data(self, policy_result: PolicyResult) -> dict:
        """Generate trace data for logging."""
        return {
            "primary_issue": policy_result.primary_issue,
            "case_status": policy_result.case_status,
            "confidence": policy_result.confidence,
            "root_cause_code": policy_result.root_cause_code,
            "responsible_party_type": policy_result.responsible_party_type,
            "responsible_party_id": policy_result.responsible_party_id,
            "recommended_refund": policy_result.recommended_refund,
            "resolution_action": policy_result.resolution_action,
            "evidence_count": len(policy_result.evidence_ids),
            "rule_matched": policy_result.rule_matched,
        }
