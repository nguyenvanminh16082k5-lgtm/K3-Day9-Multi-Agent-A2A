"""Deterministic fact-getters + the single source of truth for evidence IDs.

Every function here is pure code — no LLM ever computes a date comparison,
sums money, or constructs an ID string. Agents receive the *outputs* of
these functions as pre-computed facts in their prompts.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from src.data_plane import CaseFacts

MONEY_TOLERANCE_BRL = 0.10


@dataclass(frozen=True)
class OrderStatus:
    status: str | None
    has_carrier_date: bool
    has_delivery_date: bool


def get_order_status(facts: CaseFacts) -> OrderStatus:
    return OrderStatus(
        status=facts.order_status,
        has_carrier_date=facts.order_delivered_carrier_date is not None,
        has_delivery_date=facts.order_delivered_customer_date is not None,
    )


@dataclass(frozen=True)
class DeliveryTimeline:
    delivered_at: str | None
    estimated_at: str | None
    data_available: bool
    is_late: bool  # date-only comparison; estimated_delivery_date is always midnight in this data
    days_late: int


def get_delivery_timeline(facts: CaseFacts) -> DeliveryTimeline:
    delivered = facts.order_delivered_customer_date
    estimated = facts.order_estimated_delivery_date

    if delivered is None or estimated is None:
        return DeliveryTimeline(
            delivered_at=delivered.isoformat() if delivered is not None else None,
            estimated_at=estimated.isoformat() if estimated is not None else None,
            data_available=False,
            is_late=False,
            days_late=0,
        )

    is_late = delivered.date() > estimated.date()
    days_late = (delivered.date() - estimated.date()).days if is_late else 0

    return DeliveryTimeline(
        delivered_at=delivered.isoformat(),
        estimated_at=estimated.isoformat(),
        data_available=True,
        is_late=is_late,
        days_late=days_late,
    )


@dataclass(frozen=True)
class ItemHandoffRow:
    index: int
    order_item_id: int
    seller_id: str
    carrier_date: str | None
    shipping_limit_date: str
    breach: bool


@dataclass(frozen=True)
class ItemHandoff:
    rows: tuple[ItemHandoffRow, ...]
    breaching_seller_ids: tuple[str, ...]
    handoff_breach: bool


def get_item_handoff(facts: CaseFacts) -> ItemHandoff:
    """A seller is late if order_delivered_carrier_date > that item's
    shipping_limit_date, compared as full datetimes (not dates) — same
    calendar day, different hour, is a real breach."""
    carrier_date = facts.order_delivered_carrier_date
    rows: list[ItemHandoffRow] = []
    breaching_sellers: list[str] = []

    for idx, item in enumerate(facts.items):
        breach = carrier_date is not None and carrier_date > item.shipping_limit_date
        rows.append(
            ItemHandoffRow(
                index=idx,
                order_item_id=item.order_item_id,
                seller_id=item.seller_id,
                carrier_date=carrier_date.isoformat() if carrier_date is not None else None,
                shipping_limit_date=item.shipping_limit_date.isoformat(),
                breach=breach,
            )
        )
        if breach and item.seller_id not in breaching_sellers:
            breaching_sellers.append(item.seller_id)

    return ItemHandoff(
        rows=tuple(rows),
        breaching_seller_ids=tuple(breaching_sellers),
        handoff_breach=bool(breaching_sellers),
    )


@dataclass(frozen=True)
class PaymentReconciliation:
    n_items: int
    n_payment_rows: int
    item_total_brl: float
    freight_total_brl: float
    payment_total_brl: float
    is_zero_item_order: bool
    reconciled: bool | None  # None = not applicable (zero-item order)


def get_payment_reconciliation(facts: CaseFacts) -> PaymentReconciliation:
    n_items = len(facts.items)
    is_zero_item = n_items == 0

    item_total = round(sum(i.price for i in facts.items), 2) if not is_zero_item else 0.0
    freight_total = round(sum(i.freight_value for i in facts.items), 2) if not is_zero_item else 0.0
    payment_total = round(sum(p.payment_value for p in facts.payments), 2)

    if is_zero_item:
        reconciled = None
    else:
        reconciled = abs(payment_total - (item_total + freight_total)) <= MONEY_TOLERANCE_BRL

    return PaymentReconciliation(
        n_items=n_items,
        n_payment_rows=len(facts.payments),
        item_total_brl=float(item_total),
        freight_total_brl=float(freight_total),
        payment_total_brl=float(payment_total),
        is_zero_item_order=is_zero_item,
        reconciled=reconciled,
    )


EvidenceKind = Literal["order", "item", "payment", "seller", "policy"]


def build_evidence_id(
    kind: EvidenceKind,
    *,
    prefixed: bool,
    order_id: str | None = None,
    order_item_id: int | None = None,
    payment_sequential: int | None = None,
    seller_id: str | None = None,
    cause_code: str | None = None,
) -> str:
    """Single source of truth for both ID formats:
    - affected_entities uses the *bare* form (prefixed=False): "<order_id>:N"
    - evidence_ids uses the *prefixed* form (prefixed=True): "item:<order_id>:N"
    Never construct an ID string anywhere else in the codebase.
    """
    if kind == "order":
        assert order_id is not None
        return f"order:{order_id}" if prefixed else order_id

    if kind == "item":
        assert order_id is not None and order_item_id is not None
        bare = f"{order_id}:{order_item_id}"
        return f"item:{bare}" if prefixed else bare

    if kind == "payment":
        assert order_id is not None and payment_sequential is not None
        bare = f"{order_id}:{payment_sequential}"
        return f"payment:{bare}" if prefixed else bare

    if kind == "seller":
        assert seller_id is not None
        return f"seller:{seller_id}" if prefixed else seller_id

    if kind == "policy":
        assert cause_code is not None
        if not prefixed:
            raise ValueError("policy evidence has no bare/affected_entities form")
        return f"policy:{cause_code}"

    raise ValueError(f"unknown evidence kind: {kind}")
