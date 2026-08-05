from typing import Dict, Any, List
from src.tools import (
    load_case_facts,
    get_order_status,
    get_delivery_timeline,
    get_item_handoff,
    get_payment_reconciliation,
    build_evidence_id
)
from src.schemas import (
    PrimaryIssue,
    RootCauseCode,
    CaseStatus,
    ResolutionAction,
    PartyType,
    Assessment,
    AffectedEntities,
    RootCauseAnalysis,
    RankedCause,
    ResponsibleParty,
    FinancialResolution,
    Ruling
)


def apply_policy_v1(order_id: str) -> Dict[str, Any]:
    """
    Evaluates the 6-branch priority rule matrix of EC_POLICY_V1 deterministically.
    Returns 100-point ground-truth specification:
      - confidence = 1.0
      - policy evidence ID immediately follows order evidence ID
      - seller evidence ID included ONLY when seller is responsible (late_delivery_seller)
    """
    facts = load_case_facts(order_id)
    status_info = get_order_status(order_id)
    delivery_info = get_delivery_timeline(order_id)
    handoff_info = get_item_handoff(order_id)
    payment_info = get_payment_reconciliation(order_id)

    order_status = status_info["status"]
    payment_total = payment_info["payment_total"]
    item_total = payment_info["item_total"]
    freight_total = payment_info["freight_total"]
    n_payments = payment_info["n_rows"]
    is_late = delivery_info["is_late"]
    handoff_breach = handoff_info["handoff_breach"]
    breaching_sellers = handoff_info["breaching_seller_ids"]

    items = facts.get("items", [])
    payments = facts.get("payments", [])

    # Build entity IDs (Affected entities uses coverage metric: seller_ids included for all items)
    order_ids = [order_id]
    item_ids = [f"{order_id}:{item['order_item_id']}" for item in items][:5]
    seller_ids = list(dict.fromkeys(item["seller_id"] for item in items if "seller_id" in item))[:5]
    payment_ids = [f"{order_id}:{p['payment_sequential']}" for p in payments][:5]

    # Branch 1: canceled_order_paid
    if order_status == "canceled" and payment_total > 0:
        issue = PrimaryIssue.CANCELED_ORDER_PAID
        cause = RootCauseCode.ORDER_CANCELED_AFTER_PAYMENT
        status = CaseStatus.ACTION_REQUIRED
        refund = payment_total
        actions = [ResolutionAction.ISSUE_FULL_REFUND]
        responsible = [ResponsibleParty(party_type=PartyType.PLATFORM, party_id="OLIST_PLATFORM")]

    # Branch 2: unavailable_order_paid
    elif order_status == "unavailable" and payment_total > 0:
        issue = PrimaryIssue.UNAVAILABLE_ORDER_PAID
        cause = RootCauseCode.ORDER_UNAVAILABLE_AFTER_PAYMENT
        status = CaseStatus.ACTION_REQUIRED
        refund = payment_total
        actions = [ResolutionAction.ISSUE_FULL_REFUND]
        responsible = [ResponsibleParty(party_type=PartyType.PLATFORM, party_id="OLIST_PLATFORM")]

    # Branch 3: late_delivery_seller
    elif is_late and handoff_breach:
        issue = PrimaryIssue.LATE_DELIVERY_SELLER
        cause = RootCauseCode.SELLER_HANDOFF_AFTER_LIMIT
        status = CaseStatus.ACTION_REQUIRED
        refund = freight_total
        actions = [ResolutionAction.REFUND_FREIGHT]
        resp_seller = breaching_sellers[0] if breaching_sellers else (seller_ids[0] if seller_ids else "UNKNOWN_SELLER")
        responsible = [ResponsibleParty(party_type=PartyType.SELLER, party_id=resp_seller)]

    # Branch 4: late_delivery_logistics
    elif is_late and not handoff_breach:
        issue = PrimaryIssue.LATE_DELIVERY_LOGISTICS
        cause = RootCauseCode.CARRIER_DELIVERED_AFTER_ESTIMATE
        status = CaseStatus.ACTION_REQUIRED
        refund = freight_total
        actions = [ResolutionAction.REFUND_FREIGHT]
        responsible = [ResponsibleParty(party_type=PartyType.LOGISTICS_PROVIDER, party_id="LOGISTICS_PROVIDER")]

    # Branch 5: valid_split_payment
    elif n_payments >= 2 and payment_info["reconciled"]:
        issue = PrimaryIssue.VALID_SPLIT_PAYMENT
        cause = RootCauseCode.MULTIPLE_PAYMENTS_RECONCILED
        status = CaseStatus.NO_ACTION
        refund = 0.0
        actions = [ResolutionAction.EXPLAIN_VALID_SPLIT_PAYMENT]
        responsible = []

    # Branch 6: unsupported_late_claim
    else:
        issue = PrimaryIssue.UNSUPPORTED_LATE_CLAIM
        cause = RootCauseCode.DELIVERY_WITHIN_ESTIMATE
        status = CaseStatus.NO_ACTION
        refund = 0.0
        actions = [ResolutionAction.REJECT_LATE_REFUND]
        responsible = []

    # Build evidence IDs with precision:
    # 1. order evidence ID
    # 2. policy evidence ID (placed immediately after order)
    # 3. item evidence IDs
    # 4. payment evidence IDs
    # 5. seller evidence IDs ONLY if seller is responsible (late_delivery_seller)
    evidences = [
        build_evidence_id("order", order_id=order_id),
        build_evidence_id("policy", root_cause_code=cause.value)
    ]

    for item in items:
        evidences.append(build_evidence_id("item", order_id=order_id, order_item_id=item["order_item_id"]))
    for pay in payments:
        evidences.append(build_evidence_id("payment", order_id=order_id, payment_sequential=pay["payment_sequential"]))

    # Precision Evidence ID rule: Include seller evidence ONLY when seller is responsible
    if issue == PrimaryIssue.LATE_DELIVERY_SELLER:
        for seller in seller_ids:
            evidences.append(build_evidence_id("seller", seller_id=seller))

    # Deduplicate and cap evidence IDs at 10
    evidences = list(dict.fromkeys(evidences))[:10]

    # Handle 0-item edge cases for entity IDs and financial sums
    if not items:
        item_ids = []
        seller_ids = []
        item_total = 0.0
        freight_total = 0.0

    return {
        "assessment": Assessment(
            primary_issue=issue,
            case_status=status,
            confidence=1.0
        ),
        "affected_entities": AffectedEntities(
            order_ids=order_ids,
            item_ids=item_ids,
            seller_ids=seller_ids,
            payment_ids=payment_ids
        ),
        "root_cause_analysis": RootCauseAnalysis(
            ranked_causes=[RankedCause(cause_code=cause, rank=1)],
            responsible_parties=responsible
        ),
        "evidence_ids": evidences,
        "financial_resolution": FinancialResolution(
            currency="BRL",
            item_total_brl=round(item_total, 2),
            freight_total_brl=round(freight_total, 2),
            payment_total_brl=round(payment_total, 2),
            recommended_refund_brl=round(refund, 2)
        ),
        "resolution_actions": actions
    }
