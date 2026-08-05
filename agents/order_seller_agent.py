"""
Order & Seller Agent - Queries order status, items, and seller information.

Responsibilities:
  - Look up order by claimed_order_id
  - Retrieve all order items (item_id, product_id, seller_id, shipping_limit_date, price, freight)
  - Calculate item_total and freight_total
  - Identify unique sellers
"""

import pandas as pd
from typing import Optional, List, Dict, Any

from core.data_loader import DataStore


class OrderData:
    """Structured result from Order & Seller Agent."""

    def __init__(self):
        self.order_id: str = ""
        self.order_status: str = ""
        self.order_purchase_timestamp: Optional[pd.Timestamp] = None
        self.order_approved_at: Optional[pd.Timestamp] = None
        self.order_delivered_carrier_date: Optional[pd.Timestamp] = None
        self.order_delivered_customer_date: Optional[pd.Timestamp] = None
        self.order_estimated_delivery_date: Optional[pd.Timestamp] = None
        self.items: List[Dict[str, Any]] = []
        self.seller_ids: List[str] = []
        self.item_total: float = 0.0
        self.freight_total: float = 0.0
        self.order_found: bool = False
        self.has_items: bool = False


class OrderSellerAgent:
    """Agent that queries order, item, and seller data from Olist CSVs."""

    def __init__(self, data_store: DataStore):
        self.data_store = data_store
        self.agent_name = "order_seller"

    def investigate(self, order_id: str) -> OrderData:
        """
        Investigate an order: retrieve order status, items, sellers, and financials.

        Args:
            order_id: The claimed_order_id from the case input

        Returns:
            OrderData with all findings
        """
        result = OrderData()
        result.order_id = order_id

        # Step 1: Look up the order
        order = self.data_store.get_order(order_id)
        if order is None:
            print(f"  [OrderSellerAgent] Order {order_id} NOT FOUND in dataset")
            return result

        result.order_found = True
        result.order_status = str(order["order_status"])
        result.order_purchase_timestamp = order.get("order_purchase_timestamp")
        result.order_approved_at = order.get("order_approved_at")
        result.order_delivered_carrier_date = order.get("order_delivered_carrier_date")
        result.order_delivered_customer_date = order.get("order_delivered_customer_date")
        result.order_estimated_delivery_date = order.get("order_estimated_delivery_date")

        # Step 2: Look up order items
        items_df = self.data_store.get_items(order_id)
        if not items_df.empty:
            result.has_items = True
            for _, row in items_df.iterrows():
                item = {
                    "order_item_id": int(row["order_item_id"]),
                    "product_id": str(row["product_id"]),
                    "seller_id": str(row["seller_id"]),
                    "shipping_limit_date": row["shipping_limit_date"],
                    "price": float(row["price"]),
                    "freight_value": float(row["freight_value"]),
                }
                result.items.append(item)

            # Calculate totals
            result.item_total = round(items_df["price"].sum(), 2)
            result.freight_total = round(items_df["freight_value"].sum(), 2)

            # Unique seller IDs
            result.seller_ids = items_df["seller_id"].unique().tolist()
        else:
            # Order has no item rows
            result.has_items = False
            result.item_total = 0.0
            result.freight_total = 0.0
            result.seller_ids = []

        print(
            f"  [OrderSellerAgent] Order {order_id}: "
            f"status={result.order_status}, "
            f"items={len(result.items)}, "
            f"sellers={len(result.seller_ids)}, "
            f"item_total={result.item_total}, "
            f"freight_total={result.freight_total}"
        )

        return result

    def get_trace_data(self, order_data: OrderData) -> dict:
        """Generate trace data for logging."""
        return {
            "order_id": order_data.order_id,
            "order_found": order_data.order_found,
            "order_status": order_data.order_status,
            "has_items": order_data.has_items,
            "item_count": len(order_data.items),
            "seller_count": len(order_data.seller_ids),
            "item_total": order_data.item_total,
            "freight_total": order_data.freight_total,
        }
