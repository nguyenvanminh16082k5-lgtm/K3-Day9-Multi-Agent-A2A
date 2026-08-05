"""
Payment Agent - Queries and analyzes payment data.

Responsibilities:
  - Retrieve all payment rows for an order
  - Calculate payment_total
  - Count payment rows
  - Check if payment matches order total (within 0.10 BRL tolerance)
"""

from typing import List, Dict, Any

from core.data_loader import DataStore


class PaymentData:
    """Structured result from Payment Agent."""

    def __init__(self):
        self.order_id: str = ""
        self.payments: List[Dict[str, Any]] = []
        self.payment_total: float = 0.0
        self.payment_count: int = 0
        self.payment_matches_order: bool = False  # Will be set after comparing with order totals


class PaymentAgent:
    """Agent that queries and analyzes payment data."""

    def __init__(self, data_store: DataStore):
        self.data_store = data_store
        self.agent_name = "payment"

    def investigate(self, order_id: str) -> PaymentData:
        """
        Investigate payments for an order.

        Args:
            order_id: The order to look up payments for

        Returns:
            PaymentData with all findings
        """
        result = PaymentData()
        result.order_id = order_id

        payments_df = self.data_store.get_payments(order_id)

        if not payments_df.empty:
            for _, row in payments_df.iterrows():
                payment = {
                    "payment_sequential": int(row["payment_sequential"]),
                    "payment_type": str(row["payment_type"]),
                    "payment_installments": int(row["payment_installments"]),
                    "payment_value": float(row["payment_value"]),
                }
                result.payments.append(payment)

            result.payment_total = round(payments_df["payment_value"].sum(), 2)
            result.payment_count = len(payments_df)

        print(
            f"  [PaymentAgent] Order {order_id}: "
            f"payment_count={result.payment_count}, "
            f"payment_total={result.payment_total}"
        )

        return result

    def check_payment_match(
        self, payment_data: PaymentData, item_total: float, freight_total: float
    ) -> bool:
        """
        Check if payment total matches order total (items + freight) within 0.10 BRL tolerance.

        Args:
            payment_data: Payment investigation results
            item_total: Total item prices
            freight_total: Total freight values

        Returns:
            True if payment matches within tolerance
        """
        order_total = round(item_total + freight_total, 2)
        diff = abs(payment_data.payment_total - order_total)
        matches = diff <= 0.10

        payment_data.payment_matches_order = matches

        print(
            f"  [PaymentAgent] Payment match check: "
            f"payment={payment_data.payment_total}, "
            f"order_total={order_total}, "
            f"diff={diff:.2f}, "
            f"matches={matches}"
        )

        return matches

    def get_trace_data(self, payment_data: PaymentData) -> dict:
        """Generate trace data for logging."""
        return {
            "order_id": payment_data.order_id,
            "payment_count": payment_data.payment_count,
            "payment_total": payment_data.payment_total,
            "payment_matches_order": payment_data.payment_matches_order,
            "payment_types": [p["payment_type"] for p in payment_data.payments],
        }
