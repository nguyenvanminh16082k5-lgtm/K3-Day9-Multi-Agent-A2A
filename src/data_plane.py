"""Data Plane — the only module allowed to touch the Olist CSVs.

Loads the 4 CSVs EC_POLICY_V1 actually needs once at process start, indexes
them for O(1) per-case lookup, and exposes CaseFacts as the single source
of ground truth every agent/tool downstream is built from.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd


@dataclass(frozen=True)
class ItemFact:
    order_item_id: int
    product_id: str
    seller_id: str
    shipping_limit_date: pd.Timestamp
    price: float
    freight_value: float


@dataclass(frozen=True)
class PaymentFact:
    payment_sequential: int
    payment_type: str
    payment_installments: int
    payment_value: float


@dataclass(frozen=True)
class CaseFacts:
    order_id: str
    order_exists: bool
    order_status: str | None
    order_delivered_carrier_date: pd.Timestamp | None
    order_delivered_customer_date: pd.Timestamp | None
    order_estimated_delivery_date: pd.Timestamp | None
    items: tuple[ItemFact, ...]
    payments: tuple[PaymentFact, ...]


_TS_NA = None  # sentinel for readability; NaT is converted to None on read


def _ts_or_none(value) -> pd.Timestamp | None:
    if pd.isna(value):
        return None
    return value


class DataPlane:
    """Loaded once via DataPlane.load(); load_case_facts() is O(1) after that."""

    def __init__(
        self,
        orders_df: pd.DataFrame,
        items_by_order: dict[str, list[ItemFact]],
        payments_by_order: dict[str, list[PaymentFact]],
        seller_ids: frozenset[str],
    ) -> None:
        self._orders_df = orders_df
        self._items_by_order = items_by_order
        self._payments_by_order = payments_by_order
        self.seller_ids = seller_ids

    @classmethod
    def load(cls, data_dir: str | Path) -> "DataPlane":
        data_dir = Path(data_dir)

        orders_df = pd.read_csv(
            data_dir / "olist_orders_dataset.csv",
            dtype={"order_id": str, "customer_id": str, "order_status": str},
            parse_dates=[
                "order_purchase_timestamp",
                "order_approved_at",
                "order_delivered_carrier_date",
                "order_delivered_customer_date",
                "order_estimated_delivery_date",
            ],
        ).set_index("order_id", drop=False)

        items_raw = pd.read_csv(
            data_dir / "olist_order_items_dataset.csv",
            dtype={"order_id": str, "product_id": str, "seller_id": str},
            parse_dates=["shipping_limit_date"],
        )
        items_raw["order_item_id"] = items_raw["order_item_id"].astype(int)
        items_raw["price"] = items_raw["price"].astype(float)
        items_raw["freight_value"] = items_raw["freight_value"].astype(float)
        items_raw = items_raw.sort_values(["order_id", "order_item_id"])

        items_by_order: dict[str, list[ItemFact]] = {}
        for order_id, group in items_raw.groupby("order_id", sort=False):
            items_by_order[order_id] = [
                ItemFact(
                    order_item_id=int(row.order_item_id),
                    product_id=str(row.product_id),
                    seller_id=str(row.seller_id),
                    shipping_limit_date=row.shipping_limit_date,
                    price=float(row.price),
                    freight_value=float(row.freight_value),
                )
                for row in group.itertuples(index=False)
            ]

        payments_raw = pd.read_csv(
            data_dir / "olist_order_payments_dataset.csv",
            dtype={"order_id": str, "payment_type": str},
        )
        payments_raw["payment_sequential"] = payments_raw["payment_sequential"].astype(int)
        payments_raw["payment_installments"] = payments_raw["payment_installments"].astype(int)
        payments_raw["payment_value"] = payments_raw["payment_value"].astype(float)
        payments_raw = payments_raw.sort_values(["order_id", "payment_sequential"])

        payments_by_order: dict[str, list[PaymentFact]] = {}
        for order_id, group in payments_raw.groupby("order_id", sort=False):
            payments_by_order[order_id] = [
                PaymentFact(
                    payment_sequential=int(row.payment_sequential),
                    payment_type=str(row.payment_type),
                    payment_installments=int(row.payment_installments),
                    payment_value=float(row.payment_value),
                )
                for row in group.itertuples(index=False)
            ]

        sellers_df = pd.read_csv(
            data_dir / "olist_sellers_dataset.csv", dtype={"seller_id": str}
        )
        seller_ids = frozenset(sellers_df["seller_id"].tolist())

        return cls(orders_df, items_by_order, payments_by_order, seller_ids)

    def load_case_facts(self, order_id: str) -> CaseFacts:
        if order_id not in self._orders_df.index:
            return CaseFacts(
                order_id=order_id,
                order_exists=False,
                order_status=None,
                order_delivered_carrier_date=None,
                order_delivered_customer_date=None,
                order_estimated_delivery_date=None,
                items=(),
                payments=(),
            )

        row = self._orders_df.loc[order_id]
        # .loc on a non-unique index would return a DataFrame; order_id is
        # unique in this dataset, but guard defensively in case of dupes.
        if isinstance(row, pd.DataFrame):
            row = row.iloc[0]

        return CaseFacts(
            order_id=order_id,
            order_exists=True,
            order_status=str(row["order_status"]),
            order_delivered_carrier_date=_ts_or_none(row["order_delivered_carrier_date"]),
            order_delivered_customer_date=_ts_or_none(row["order_delivered_customer_date"]),
            order_estimated_delivery_date=_ts_or_none(row["order_estimated_delivery_date"]),
            items=tuple(self._items_by_order.get(order_id, [])),
            payments=tuple(self._payments_by_order.get(order_id, [])),
        )
