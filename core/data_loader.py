"""
Data Loader - Load and cache Olist CSV datasets.
Provides efficient query methods for looking up orders, items, payments, and sellers.
"""

import os
import pandas as pd
from typing import Optional


class DataStore:
    """Singleton that loads and caches all Olist CSV data."""

    _instance: Optional["DataStore"] = None

    def __new__(cls, data_dir: str = "data"):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, data_dir: str = "data"):
        if self._initialized:
            return
        self._initialized = True
        self.data_dir = data_dir
        self._load_all()

    def _load_all(self):
        """Load all 9 CSV files into DataFrames."""
        print("[DataStore] Loading CSV files...")

        self.orders = pd.read_csv(
            os.path.join(self.data_dir, "olist_orders_dataset.csv"),
            dtype={"order_id": str, "customer_id": str, "order_status": str},
            parse_dates=[
                "order_purchase_timestamp",
                "order_approved_at",
                "order_delivered_carrier_date",
                "order_delivered_customer_date",
                "order_estimated_delivery_date",
            ],
        )

        self.order_items = pd.read_csv(
            os.path.join(self.data_dir, "olist_order_items_dataset.csv"),
            dtype={
                "order_id": str,
                "order_item_id": int,
                "product_id": str,
                "seller_id": str,
            },
            parse_dates=["shipping_limit_date"],
        )

        self.payments = pd.read_csv(
            os.path.join(self.data_dir, "olist_order_payments_dataset.csv"),
            dtype={
                "order_id": str,
                "payment_sequential": int,
                "payment_type": str,
                "payment_installments": int,
            },
        )

        self.sellers = pd.read_csv(
            os.path.join(self.data_dir, "olist_sellers_dataset.csv"),
            dtype={"seller_id": str},
        )

        self.customers = pd.read_csv(
            os.path.join(self.data_dir, "olist_customers_dataset.csv"),
            dtype={"customer_id": str, "customer_unique_id": str},
        )

        self.products = pd.read_csv(
            os.path.join(self.data_dir, "olist_products_dataset.csv"),
            dtype={"product_id": str},
        )

        self.reviews = pd.read_csv(
            os.path.join(self.data_dir, "olist_order_reviews_dataset.csv"),
            dtype={"order_id": str},
        )

        print("[DataStore] All CSV files loaded successfully.")

    def get_order(self, order_id: str) -> Optional[pd.Series]:
        """Get order record by order_id. Returns None if not found."""
        matches = self.orders[self.orders["order_id"] == order_id]
        if matches.empty:
            return None
        return matches.iloc[0]

    def get_items(self, order_id: str) -> pd.DataFrame:
        """Get all order_items for a given order_id."""
        return self.order_items[self.order_items["order_id"] == order_id].copy()

    def get_payments(self, order_id: str) -> pd.DataFrame:
        """Get all payment rows for a given order_id."""
        return self.payments[self.payments["order_id"] == order_id].copy()

    def get_seller(self, seller_id: str) -> Optional[pd.Series]:
        """Get seller record by seller_id."""
        matches = self.sellers[self.sellers["seller_id"] == seller_id]
        if matches.empty:
            return None
        return matches.iloc[0]

    def order_exists(self, order_id: str) -> bool:
        """Check if an order_id exists in the dataset."""
        return not self.orders[self.orders["order_id"] == order_id].empty

    def item_exists(self, order_id: str, order_item_id: int) -> bool:
        """Check if an order item exists in the dataset."""
        matches = self.order_items[
            (self.order_items["order_id"] == order_id)
            & (self.order_items["order_item_id"] == order_item_id)
        ]
        return not matches.empty

    def payment_exists(self, order_id: str, payment_sequential: int) -> bool:
        """Check if a payment row exists in the dataset."""
        matches = self.payments[
            (self.payments["order_id"] == order_id)
            & (self.payments["payment_sequential"] == payment_sequential)
        ]
        return not matches.empty

    def seller_exists(self, seller_id: str) -> bool:
        """Check if a seller_id exists in the dataset."""
        return not self.sellers[self.sellers["seller_id"] == seller_id].empty
