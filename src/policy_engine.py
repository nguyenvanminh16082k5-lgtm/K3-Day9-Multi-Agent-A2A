"""EC_POLICY_V1 — the 6-branch priority table, as code, not a prompt.

apply_policy_v1() is deterministic and is the final authority for
primary_issue / responsible_party / refund / resolution_action on every
case. No LLM ever re-derives or overrides this.
"""
from __future__ import annotations

from dataclasses import dataclass

from src.data_plane import CaseFacts
from src import tools

VALID_CAUSE_CODES = frozenset(
    {
        "ORDER_CANCELED_AFTER_PAYMENT",
        "ORDER_UNAVAILABLE_AFTER_PAYMENT",
        "SELLER_HANDOFF_AFTER_LIMIT",
        "CARRIER_DELIVERED_AFTER_ESTIMATE",
        "MULTIPLE_PAYMENTS_RECONCILED",
        "DELIVERY_WITHIN_ESTIMATE",
    }
)

VALID_PRIMARY_ISSUES = frozenset(
    {
        "canceled_order_paid",
        "unavailable_order_paid",
        "late_delivery_seller",
        "late_delivery_logistics",
        "valid_split_payment",
        "unsupported_late_claim",
    }
)


class PolicyEngineError(Exception):
    """Raised when no branch of EC_POLICY_V1 matches — should never happen
    on the 50 official cases; a loud failure here beats a silently wrong
    default classification."""


@dataclass(frozen=True)
class PolicySignals:
    order_id: str
    order_status: str | None
    payment_total_brl: float
    n_payment_rows: int
    n_items: int
    item_total_brl: float
    freight_total_brl: float
    reconciled: bool | None
    delivery_data_available: bool
    is_late: bool
    handoff_breach: bool
    breaching_seller_ids: tuple[str, ...]


@dataclass(frozen=True)
class Ruling:
    primary_issue: str
    case_status: str  # action_required | no_action
    cause_code: str
    responsible_party_type: str | None
    responsible_party_ids: tuple[str, ...]
    refund_brl: float
    resolution_action: str
    item_total_brl: float
    freight_total_brl: float
    payment_total_brl: float


def build_policy_signals(facts: CaseFacts) -> PolicySignals:
    delivery = tools.get_delivery_timeline(facts)
    handoff = tools.get_item_handoff(facts)
    recon = tools.get_payment_reconciliation(facts)

    return PolicySignals(
        order_id=facts.order_id,
        order_status=facts.order_status,
        payment_total_brl=recon.payment_total_brl,
        n_payment_rows=recon.n_payment_rows,
        n_items=recon.n_items,
        item_total_brl=recon.item_total_brl,
        freight_total_brl=recon.freight_total_brl,
        reconciled=recon.reconciled,
        delivery_data_available=delivery.data_available,
        is_late=delivery.is_late,
        handoff_breach=handoff.handoff_breach,
        breaching_seller_ids=handoff.breaching_seller_ids,
    )


def apply_policy_v1(s: PolicySignals) -> Ruling:
    payment_total = float(round(s.payment_total_brl, 2))
    item_total = float(round(s.item_total_brl, 2))
    freight_total = float(round(s.freight_total_brl, 2))

    # Branch 1: canceled_order_paid — wins outright over any delivery-timing
    # logic, even if the order happens to have a carrier_date (EC_008).
    if s.order_status == "canceled" and payment_total > 0:
        return Ruling(
            primary_issue="canceled_order_paid",
            case_status="action_required",
            cause_code="ORDER_CANCELED_AFTER_PAYMENT",
            responsible_party_type="platform",
            responsible_party_ids=("OLIST_PLATFORM",),
            refund_brl=payment_total,
            resolution_action="issue_full_refund",
            item_total_brl=item_total,
            freight_total_brl=freight_total,
            payment_total_brl=payment_total,
        )

    # Branch 2: unavailable_order_paid
    if s.order_status == "unavailable" and payment_total > 0:
        return Ruling(
            primary_issue="unavailable_order_paid",
            case_status="action_required",
            cause_code="ORDER_UNAVAILABLE_AFTER_PAYMENT",
            responsible_party_type="platform",
            responsible_party_ids=("OLIST_PLATFORM",),
            refund_brl=payment_total,
            resolution_action="issue_full_refund",
            item_total_brl=item_total,
            freight_total_brl=freight_total,
            payment_total_brl=payment_total,
        )

    # Branch 3 / 4: late delivery — seller-caused vs logistics-caused
    if s.delivery_data_available and s.is_late:
        if s.handoff_breach and s.breaching_seller_ids:
            return Ruling(
                primary_issue="late_delivery_seller",
                case_status="action_required",
                cause_code="SELLER_HANDOFF_AFTER_LIMIT",
                responsible_party_type="seller",
                responsible_party_ids=s.breaching_seller_ids[:3],
                refund_brl=freight_total,
                resolution_action="refund_freight",
                item_total_brl=item_total,
                freight_total_brl=freight_total,
                payment_total_brl=payment_total,
            )
        return Ruling(
            primary_issue="late_delivery_logistics",
            case_status="action_required",
            cause_code="CARRIER_DELIVERED_AFTER_ESTIMATE",
            responsible_party_type="logistics_provider",
            responsible_party_ids=("LOGISTICS_PROVIDER",),
            refund_brl=freight_total,
            resolution_action="refund_freight",
            item_total_brl=item_total,
            freight_total_brl=freight_total,
            payment_total_brl=payment_total,
        )

    # Branch 5: valid_split_payment
    if s.n_payment_rows >= 2 and s.reconciled:
        return Ruling(
            primary_issue="valid_split_payment",
            case_status="no_action",
            cause_code="MULTIPLE_PAYMENTS_RECONCILED",
            responsible_party_type=None,
            responsible_party_ids=(),
            refund_brl=0.0,
            resolution_action="explain_valid_split_payment",
            item_total_brl=item_total,
            freight_total_brl=freight_total,
            payment_total_brl=payment_total,
        )

    # Branch 6: unsupported_late_claim
    if s.delivery_data_available and not s.is_late and s.reconciled:
        return Ruling(
            primary_issue="unsupported_late_claim",
            case_status="no_action",
            cause_code="DELIVERY_WITHIN_ESTIMATE",
            responsible_party_type=None,
            responsible_party_ids=(),
            refund_brl=0.0,
            resolution_action="reject_late_refund",
            item_total_brl=item_total,
            freight_total_brl=freight_total,
            payment_total_brl=payment_total,
        )

    raise PolicyEngineError(f"no EC_POLICY_V1 branch matched for order {s.order_id}; signals={s}")
