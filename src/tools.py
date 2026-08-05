import pandas as pd
from typing import Dict, Any, List, Optional
from src.data_plane import DataPlane


def load_case_facts(order_id: str) -> Dict[str, Any]:
    """Joins order, items, payments, and seller data for a given order_id once."""
    dp = DataPlane.get_instance()
    order = dp.get_order(order_id)
    items = dp.get_order_items(order_id)
    payments = dp.get_order_payments(order_id)

    return {
        "order_id": order_id,
        "order": order,
        "items": items,
        "payments": payments,
        "exists": order is not None
    }


def get_order_status(order_id: str) -> Dict[str, Any]:
    """Retrieves order status and timestamp existence."""
    facts = load_case_facts(order_id)
    order = facts.get("order")
    if not order:
        return {"status": "unknown", "has_carrier_date": False, "has_delivery_date": False}

    return {
        "status": str(order.get("order_status", "")),
        "has_carrier_date": pd.notna(order.get("order_delivered_carrier_date")),
        "has_delivery_date": pd.notna(order.get("order_delivered_customer_date")),
    }


def get_delivery_timeline(order_id: str) -> Dict[str, Any]:
    """Compares actual delivered_date vs estimated_delivery_date using full timestamp."""
    facts = load_case_facts(order_id)
    order = facts.get("order")
    if not order:
        return {"delivered_at": None, "estimated_at": None, "is_late": False, "days_late": 0.0}

    delivered_at = order.get("order_delivered_customer_date")
    estimated_at = order.get("order_estimated_delivery_date")

    is_late = False
    days_late = 0.0

    if pd.notna(delivered_at) and pd.notna(estimated_at):
        if delivered_at > estimated_at:
            is_late = True
            days_late = round((delivered_at - estimated_at).total_seconds() / 86400.0, 2)

    return {
        "delivered_at": str(delivered_at) if pd.notna(delivered_at) else None,
        "estimated_at": str(estimated_at) if pd.notna(estimated_at) else None,
        "is_late": is_late,
        "days_late": days_late
    }


def get_item_handoff(order_id: str) -> Dict[str, Any]:
    """Checks if order_delivered_carrier_date > shipping_limit_date for each item/seller."""
    facts = load_case_facts(order_id)
    order = facts.get("order")
    items = facts.get("items", [])

    if not order or not items:
        return {"items": [], "breaching_seller_ids": [], "handoff_breach": False}

    carrier_date = order.get("order_delivered_carrier_date")
    breaching_sellers = set()
    handoff_breach = False

    item_details = []
    for item in items:
        seller_id = str(item.get("seller_id", ""))
        limit_date = item.get("shipping_limit_date")
        item_id = str(item.get("order_item_id", "1"))

        is_breach = False
        if pd.notna(carrier_date) and pd.notna(limit_date):
            if carrier_date > limit_date:
                is_breach = True
                handoff_breach = True
                if seller_id:
                    breaching_sellers.add(seller_id)

        item_details.append({
            "order_item_id": item_id,
            "seller_id": seller_id,
            "shipping_limit_date": str(limit_date) if pd.notna(limit_date) else None,
            "carrier_date": str(carrier_date) if pd.notna(carrier_date) else None,
            "is_breach": is_breach
        })

    return {
        "items": item_details,
        "breaching_seller_ids": list(breaching_sellers),
        "handoff_breach": handoff_breach
    }


def get_payment_reconciliation(order_id: str) -> Dict[str, Any]:
    """Reconciles payment rows vs items price + freight (with 0.10 BRL tolerance)."""
    facts = load_case_facts(order_id)
    items = facts.get("items", [])
    payments = facts.get("payments", [])

    item_total = round(sum(float(i.get("price", 0.0)) for i in items), 2)
    freight_total = round(sum(float(i.get("freight_value", 0.0)) for i in items), 2)
    payment_total = round(sum(float(p.get("payment_value", 0.0)) for p in payments), 2)

    expected_total = round(item_total + freight_total, 2)
    reconciled = abs(payment_total - expected_total) <= 0.10

    return {
        "n_rows": len(payments),
        "n_items": len(items),
        "item_total": item_total,
        "freight_total": freight_total,
        "payment_total": payment_total,
        "reconciled": reconciled
    }


def build_evidence_id(kind: str, **kwargs) -> str:
    """Deterministic evidence ID builder complying with section 5 README."""
    if kind == "order":
        return f"order:{kwargs['order_id']}"
    elif kind == "item":
        return f"item:{kwargs['order_id']}:{kwargs['order_item_id']}"
    elif kind == "payment":
        return f"payment:{kwargs['order_id']}:{kwargs['payment_sequential']}"
    elif kind == "seller":
        return f"seller:{kwargs['seller_id']}"
    elif kind == "policy":
        return f"policy:{kwargs['root_cause_code']}"
    else:
        raise ValueError(f"Unknown evidence kind: {kind}")
