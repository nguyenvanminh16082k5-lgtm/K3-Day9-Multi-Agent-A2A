"""Builds the final output document from deterministic facts.

The Ruling (from policy_engine, already computed) and CaseFacts are the
only sources of truth for every ID, amount, and enum value in the output.
The Adjudicator's LLM-assigned confidence is the one field genuinely
sourced from an LLM judgment. affected_entities always reflects every
real entity that exists on the order (capped), independent of which
policy branch fired; responsible_parties is branch-specific, from the
Ruling.
"""
from __future__ import annotations

from typing import Any

from src.data_plane import CaseFacts
from src.policy_engine import Ruling
from src.tools import build_evidence_id

MAX_ENTITY_IDS = 5
MAX_EVIDENCE_IDS = 10
MAX_CAUSES = 3
MAX_PARTIES = 3
MAX_ACTIONS = 5


def build_output_doc(
    *, case_id: str, facts: CaseFacts, ruling: Ruling, confidence: float
) -> dict[str, Any]:
    order_id = facts.order_id

    item_ids_bare = [
        build_evidence_id("item", prefixed=False, order_id=order_id, order_item_id=item.order_item_id)
        for item in facts.items
    ][:MAX_ENTITY_IDS]

    seller_ids_bare: list[str] = []
    for item in facts.items:
        sid = build_evidence_id("seller", prefixed=False, seller_id=item.seller_id)
        if sid not in seller_ids_bare:
            seller_ids_bare.append(sid)
    seller_ids_bare = seller_ids_bare[:MAX_ENTITY_IDS]

    payment_ids_bare = [
        build_evidence_id("payment", prefixed=False, order_id=order_id, payment_sequential=p.payment_sequential)
        for p in facts.payments
    ][:MAX_ENTITY_IDS]

    evidence_ids: list[str] = [build_evidence_id("order", prefixed=True, order_id=order_id)]
    for item in facts.items:
        evidence_ids.append(
            build_evidence_id("item", prefixed=True, order_id=order_id, order_item_id=item.order_item_id)
        )
    seen_sellers: set[str] = set()
    for item in facts.items:
        eid = build_evidence_id("seller", prefixed=True, seller_id=item.seller_id)
        if eid not in seen_sellers:
            evidence_ids.append(eid)
            seen_sellers.add(eid)
    for p in facts.payments:
        evidence_ids.append(
            build_evidence_id("payment", prefixed=True, order_id=order_id, payment_sequential=p.payment_sequential)
        )
    evidence_ids.append(build_evidence_id("policy", prefixed=True, cause_code=ruling.cause_code))

    if len(evidence_ids) > MAX_EVIDENCE_IDS:
        order_line = evidence_ids[0]
        policy_line = evidence_ids[-1]
        middle = evidence_ids[1:-1][: MAX_EVIDENCE_IDS - 2]
        evidence_ids = [order_line, *middle, policy_line]

    responsible_parties = [
        {"party_type": ruling.responsible_party_type, "party_id": pid}
        for pid in ruling.responsible_party_ids
    ][:MAX_PARTIES]

    doc: dict[str, Any] = {
        "case_id": case_id,
        "assessment": {
            "primary_issue": ruling.primary_issue,
            "case_status": ruling.case_status,
            "confidence": round(float(confidence), 4),
        },
        "affected_entities": {
            "order_ids": [order_id],
            "item_ids": item_ids_bare,
            "seller_ids": seller_ids_bare,
            "payment_ids": payment_ids_bare,
        },
        "root_cause_analysis": {
            "ranked_causes": [{"cause_code": ruling.cause_code, "rank": 1}][:MAX_CAUSES],
            "responsible_parties": responsible_parties,
        },
        "evidence_ids": evidence_ids[:MAX_EVIDENCE_IDS],
        "financial_resolution": {
            "currency": "BRL",
            "item_total_brl": float(ruling.item_total_brl),
            "freight_total_brl": float(ruling.freight_total_brl),
            "payment_total_brl": float(ruling.payment_total_brl),
            "recommended_refund_brl": float(ruling.refund_brl),
        },
        "resolution_actions": [ruling.resolution_action][:MAX_ACTIONS],
    }
    return doc
