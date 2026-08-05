from pathlib import Path
from typing import Dict, Any, List, Optional
import pandas as pd
from src.config import DATA_DIR


class DataPlane:
    """
    Data Plane layer: The single source of truth for reading and indexing Olist CSV files.
    Ensures deterministic data retrieval, join processing, and exact timestamp comparisons.
    """
    _instance: Optional["DataPlane"] = None

    def __init__(self, data_dir: Path = DATA_DIR):
        self.data_dir = data_dir
        self._loaded = False
        self.orders_df: pd.DataFrame = pd.DataFrame()
        self.items_df: pd.DataFrame = pd.DataFrame()
        self.payments_df: pd.DataFrame = pd.DataFrame()
        self.sellers_df: pd.DataFrame = pd.DataFrame()

        self.orders_map: Dict[str, Dict[str, Any]] = {}
        self.items_map: Dict[str, List[Dict[str, Any]]] = {}
        self.payments_map: Dict[str, List[Dict[str, Any]]] = {}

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

            for rec in self.orders_df.to_dict(orient="records"):
                oid = rec.get("order_id")
                if oid:
                    self.orders_map[str(oid)] = rec

        if items_path.exists():
            self.items_df = pd.read_csv(items_path)
            if "shipping_limit_date" in self.items_df.columns:
                self.items_df["shipping_limit_date"] = pd.to_datetime(self.items_df["shipping_limit_date"], errors="coerce")

            for rec in self.items_df.to_dict(orient="records"):
                oid = rec.get("order_id")
                if oid:
                    oid_str = str(oid)
                    if oid_str not in self.items_map:
                        self.items_map[oid_str] = []
                    self.items_map[oid_str].append(rec)

        if payments_path.exists():
            self.payments_df = pd.read_csv(payments_path)
            for rec in self.payments_df.to_dict(orient="records"):
                oid = rec.get("order_id")
                if oid:
                    oid_str = str(oid)
                    if oid_str not in self.payments_map:
                        self.payments_map[oid_str] = []
                    self.payments_map[oid_str].append(rec)

        if sellers_path.exists():
            self.sellers_df = pd.read_csv(sellers_path)

        self._loaded = True

    def get_order(self, order_id: str) -> Optional[Dict[str, Any]]:
        return self.orders_map.get(order_id)

    def get_order_items(self, order_id: str) -> List[Dict[str, Any]]:
        return self.items_map.get(order_id, [])

    def get_order_payments(self, order_id: str) -> List[Dict[str, Any]]:
        return self.payments_map.get(order_id, [])

