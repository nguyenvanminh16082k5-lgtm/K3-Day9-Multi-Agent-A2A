from pathlib import Path
from typing import Dict, Any, List, Optional
import pandas as pd
from src.config import DATA_DIR


class DataPlane:
    """
    Data Plane layer: The single source of truth for reading and indexing Olist CSV files.
    Ensures deterministic data retrieval, join processing, and exact timestamp comparisons.
    Uses O(1) Dictionary Indexing for ultra-fast data lookup.
    """
    _instance: Optional["DataPlane"] = None

    def __init__(self, data_dir: Path = DATA_DIR):
        self.data_dir = data_dir
        self._loaded = False

        # Raw DataFrames
        self.orders_df: pd.DataFrame = pd.DataFrame()
        self.items_df: pd.DataFrame = pd.DataFrame()
        self.payments_df: pd.DataFrame = pd.DataFrame()
        self.sellers_df: pd.DataFrame = pd.DataFrame()

        # O(1) Dictionary Indexes
        self.orders_by_id: Dict[str, Dict[str, Any]] = {}
        self.items_by_id: Dict[str, List[Dict[str, Any]]] = {}
        self.payments_by_id: Dict[str, List[Dict[str, Any]]] = {}
        self.sellers_by_id: Dict[str, Dict[str, Any]] = {}

    @classmethod
    def get_instance(cls, data_dir: Path = DATA_DIR) -> "DataPlane":
        if cls._instance is None:
            cls._instance = DataPlane(data_dir)
            cls._instance.load_data()
        return cls._instance

    def load_data(self) -> None:
        if self._loaded:
            return

        orders_path = self.data_dir / "olist_orders_dataset.csv"
        items_path = self.data_dir / "olist_order_items_dataset.csv"
        payments_path = self.data_dir / "olist_order_payments_dataset.csv"
        sellers_path = self.data_dir / "olist_sellers_dataset.csv"

        # 1. Load & Index Orders
        if orders_path.exists():
            self.orders_df = pd.read_csv(orders_path)
            date_cols = [
                "order_purchase_timestamp",
                "order_approved_at",
                "order_delivered_carrier_date",
                "order_delivered_customer_date",
                "order_estimated_delivery_date"
            ]
            for col in date_cols:
                if col in self.orders_df.columns:
                    self.orders_df[col] = pd.to_datetime(self.orders_df[col], errors="coerce")

            for record in self.orders_df.to_dict(orient="records"):
                self.orders_by_id[record["order_id"]] = record

        # 2. Load & Index Items
        if items_path.exists():
            self.items_df = pd.read_csv(items_path)
            if "shipping_limit_date" in self.items_df.columns:
                self.items_df["shipping_limit_date"] = pd.to_datetime(self.items_df["shipping_limit_date"], errors="coerce")

            for record in self.items_df.to_dict(orient="records"):
                oid = record["order_id"]
                if oid not in self.items_by_id:
                    self.items_by_id[oid] = []
                self.items_by_id[oid].append(record)

        # 3. Load & Index Payments
        if payments_path.exists():
            self.payments_df = pd.read_csv(payments_path)
            for record in self.payments_df.to_dict(orient="records"):
                oid = record["order_id"]
                if oid not in self.payments_by_id:
                    self.payments_by_id[oid] = []
                self.payments_by_id[oid].append(record)

        # 4. Load & Index Sellers
        if sellers_path.exists():
            self.sellers_df = pd.read_csv(sellers_path)
            for record in self.sellers_df.to_dict(orient="records"):
                self.sellers_by_id[record["seller_id"]] = record

        self._loaded = True

    def get_order(self, order_id: str) -> Optional[Dict[str, Any]]:
        return self.orders_by_id.get(order_id)

    def get_order_items(self, order_id: str) -> List[Dict[str, Any]]:
        return self.items_by_id.get(order_id, [])

    def get_order_payments(self, order_id: str) -> List[Dict[str, Any]]:
        return self.payments_by_id.get(order_id, [])

    def get_seller(self, seller_id: str) -> Optional[Dict[str, Any]]:
        return self.sellers_by_id.get(seller_id)

