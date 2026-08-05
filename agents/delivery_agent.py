"""
Delivery Agent - Analyzes delivery timestamps to determine lateness.

Responsibilities:
  - Compare order_delivered_customer_date vs order_estimated_delivery_date
  - Compare order_delivered_carrier_date vs shipping_limit_date (per item/seller)
  - Determine: is_late, seller_late, carrier_late
"""

import pandas as pd
from typing import Optional, List, Dict, Any

from agents.order_seller_agent import OrderData


class DeliveryAnalysis:
    """Structured result from Delivery Agent."""

    def __init__(self):
        self.order_id: str = ""
        self.is_late: bool = False                # delivered_customer > estimated
        self.seller_late: bool = False             # carrier_date > shipping_limit
        self.carrier_late: bool = False            # is_late AND NOT seller_late
        self.late_seller_id: Optional[str] = None  # seller who handed off late
        self.delivered_customer_date: Optional[pd.Timestamp] = None
        self.estimated_delivery_date: Optional[pd.Timestamp] = None
        self.delivered_carrier_date: Optional[pd.Timestamp] = None
        self.can_analyze: bool = False             # Whether we have enough data


class DeliveryAgent:
    """Agent that analyzes delivery timing."""

    def __init__(self):
        self.agent_name = "delivery"

    def investigate(self, order_data: OrderData) -> DeliveryAnalysis:
        """
        Analyze delivery timing for an order.

        Args:
            order_data: Order data from OrderSellerAgent

        Returns:
            DeliveryAnalysis with lateness determination
        """
        result = DeliveryAnalysis()
        result.order_id = order_data.order_id

        # Need delivered_customer_date and estimated_delivery_date to analyze
        delivered_customer = order_data.order_delivered_customer_date
        estimated = order_data.order_estimated_delivery_date
        delivered_carrier = order_data.order_delivered_carrier_date

        result.delivered_customer_date = delivered_customer
        result.estimated_delivery_date = estimated
        result.delivered_carrier_date = delivered_carrier

        # Check if we can analyze delivery timing
        if pd.isna(delivered_customer) or pd.isna(estimated):
            # Can't determine lateness without these dates
            result.can_analyze = False
            print(
                f"  [DeliveryAgent] Order {order_data.order_id}: "
                f"Cannot analyze - missing delivery/estimated dates"
            )
            return result

        result.can_analyze = True

        # Step 1: Is the delivery late?
        result.is_late = delivered_customer > estimated

        if result.is_late and not pd.isna(delivered_carrier) and order_data.has_items:
            # Step 2: Check if seller handed off late
            # "seller bị coi là bàn giao muộn nếu order_delivered_carrier_date > shipping_limit_date
            #  của item thuộc seller đó"
            for item in order_data.items:
                shipping_limit = item["shipping_limit_date"]
                if not pd.isna(shipping_limit) and delivered_carrier > shipping_limit:
                    result.seller_late = True
                    result.late_seller_id = item["seller_id"]
                    break

            # Step 3: Carrier late = delivery late but seller was on time
            result.carrier_late = result.is_late and not result.seller_late

        print(
            f"  [DeliveryAgent] Order {order_data.order_id}: "
            f"is_late={result.is_late}, "
            f"seller_late={result.seller_late}, "
            f"carrier_late={result.carrier_late}, "
            f"late_seller={result.late_seller_id}"
        )

        return result

    def get_trace_data(self, analysis: DeliveryAnalysis) -> dict:
        """Generate trace data for logging."""
        return {
            "order_id": analysis.order_id,
            "can_analyze": analysis.can_analyze,
            "is_late": analysis.is_late,
            "seller_late": analysis.seller_late,
            "carrier_late": analysis.carrier_late,
            "late_seller_id": analysis.late_seller_id,
            "delivered_customer_date": str(analysis.delivered_customer_date) if analysis.delivered_customer_date else None,
            "estimated_delivery_date": str(analysis.estimated_delivery_date) if analysis.estimated_delivery_date else None,
        }
