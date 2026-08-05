"""
Evidence - Builder and validator for evidence IDs.

Supported formats:
  order:<order_id>
  item:<order_id>:<order_item_id>
  payment:<order_id>:<payment_sequential>
  seller:<seller_id>
  policy:<root_cause_code>
"""

from core.data_loader import DataStore


VALID_ROOT_CAUSE_CODES = {
    "SELLER_HANDOFF_AFTER_LIMIT",
    "CARRIER_DELIVERED_AFTER_ESTIMATE",
    "ORDER_CANCELED_AFTER_PAYMENT",
    "ORDER_UNAVAILABLE_AFTER_PAYMENT",
    "MULTIPLE_PAYMENTS_RECONCILED",
    "DELIVERY_WITHIN_ESTIMATE",
}


def order_evidence(order_id: str) -> str:
    """Build evidence ID for an order."""
    return f"order:{order_id}"


def item_evidence(order_id: str, order_item_id: int) -> str:
    """Build evidence ID for an order item."""
    return f"item:{order_id}:{order_item_id}"


def payment_evidence(order_id: str, payment_sequential: int) -> str:
    """Build evidence ID for a payment row."""
    return f"payment:{order_id}:{payment_sequential}"


def seller_evidence(seller_id: str) -> str:
    """Build evidence ID for a seller."""
    return f"seller:{seller_id}"


def policy_evidence(cause_code: str) -> str:
    """Build evidence ID for a policy rule."""
    return f"policy:{cause_code}"


def validate_evidence_id(evidence_id: str, data_store: DataStore) -> bool:
    """
    Validate that an evidence ID is well-formed and references real data.
    Returns True if valid, False if invalid.
    """
    parts = evidence_id.split(":")

    if len(parts) < 2:
        return False

    etype = parts[0]

    if etype == "order" and len(parts) == 2:
        return data_store.order_exists(parts[1])

    elif etype == "item" and len(parts) == 3:
        try:
            return data_store.item_exists(parts[1], int(parts[2]))
        except (ValueError, TypeError):
            return False

    elif etype == "payment" and len(parts) == 3:
        try:
            return data_store.payment_exists(parts[1], int(parts[2]))
        except (ValueError, TypeError):
            return False

    elif etype == "seller" and len(parts) == 2:
        return data_store.seller_exists(parts[1])

    elif etype == "policy" and len(parts) == 2:
        return parts[1] in VALID_ROOT_CAUSE_CODES

    return False
