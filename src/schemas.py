"""Structured-output contracts for every LLM agent.

Deliberately minimal and free of any ID-shaped field: agents are never
even shown a raw order/item/seller/payment ID string (prompts pass only
counts, booleans, and dates), so there is nothing for an 8-10B-class model
to mistranscribe. All ID construction happens in tools.build_evidence_id,
called only from orchestrator/writer code.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class IntakeOutput(BaseModel):
    claim_family: Literal["late_delivery", "order_not_completed", "duplicate_charge", "other"]
    note: str


class FulfillmentFinding(BaseModel):
    confirms_signals: bool
    data_complete: bool
    note: str


class LogisticsFinding(BaseModel):
    confirms_signals: bool
    data_complete: bool
    note: str


class FinanceFinding(BaseModel):
    confirms_signals: bool
    data_complete: bool
    note: str


class AdjudicatorOutput(BaseModel):
    confidence: float
    has_conflict: bool
    note: str
