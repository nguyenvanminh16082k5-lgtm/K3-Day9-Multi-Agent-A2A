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
            # Parse datetime columns fully (YYYY-MM-DD HH:MM:SS)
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

        if items_path.exists():
            self.items_df = pd.read_csv(items_path)
            if "shipping_limit_date" in self.items_df.columns:
                self.items_df["shipping_limit_date"] = pd.to_datetime(self.items_df["shipping_limit_date"], errors="coerce")

        if payments_path.exists():
            self.payments_df = pd.read_csv(payments_path)

        if sellers_path.exists():
            self.sellers_df = pd.read_csv(sellers_path)

        self._loaded = True

    def get_order(self, order_id: str) -> Optional[Dict[str, Any]]:
        if self.orders_df.empty or "order_id" not in self.orders_df.columns:
            return None
        res = self.orders_df[self.orders_df["order_id"] == order_id]
        if res.empty:
            return None
        return res.iloc[0].to_dict()

    def get_order_items(self, order_id: str) -> List[Dict[str, Any]]:
        if self.items_df.empty or "order_id" not in self.items_df.columns:
            return []
        res = self.items_df[self.items_df["order_id"] == order_id]
        return res.to_dict(orient="records")

    def get_order_payments(self, order_id: str) -> List[Dict[str, Any]]:
        if self.payments_df.empty or "order_id" not in self.payments_df.columns:
            return []
        res = self.payments_df[self.payments_df["order_id"] == order_id]
        return res.to_dict(orient="records")
