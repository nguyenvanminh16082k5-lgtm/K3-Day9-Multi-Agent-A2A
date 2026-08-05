"""
Schemas - Pydantic models for input/output validation.
Enforces the exact JSON schema defined in the README.
"""

from pydantic import BaseModel, Field, field_validator
from typing import List, Optional


# ── Input Schema ──

class CustomerRequest(BaseModel):
    language: str
    message: str
    claimed_order_id: str


class CaseInput(BaseModel):
    case_id: str
    opened_at: str
    customer_request: CustomerRequest
    policy_version: str


# ── Output Schema ──

class Assessment(BaseModel):
    primary_issue: str
    case_status: str  # "action_required" or "no_action"
    confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("case_status")
    @classmethod
    def validate_case_status(cls, v):
        if v not in ("action_required", "no_action"):
            raise ValueError(f"case_status must be 'action_required' or 'no_action', got '{v}'")
        return v

    @field_validator("primary_issue")
    @classmethod
    def validate_primary_issue(cls, v):
        valid_issues = {
            "canceled_order_paid",
            "unavailable_order_paid",
            "late_delivery_seller",
            "late_delivery_logistics",
            "valid_split_payment",
            "unsupported_late_claim",
        }
        if v not in valid_issues:
            raise ValueError(f"Invalid primary_issue: {v}")
        return v


class AffectedEntities(BaseModel):
    order_ids: List[str] = Field(max_length=5)
    item_ids: List[str] = Field(max_length=5)
    seller_ids: List[str] = Field(max_length=5)
    payment_ids: List[str] = Field(max_length=5)


class RankedCause(BaseModel):
    cause_code: str
    rank: int

    @field_validator("cause_code")
    @classmethod
    def validate_cause_code(cls, v):
        valid_codes = {
            "SELLER_HANDOFF_AFTER_LIMIT",
            "CARRIER_DELIVERED_AFTER_ESTIMATE",
            "ORDER_CANCELED_AFTER_PAYMENT",
            "ORDER_UNAVAILABLE_AFTER_PAYMENT",
            "MULTIPLE_PAYMENTS_RECONCILED",
            "DELIVERY_WITHIN_ESTIMATE",
        }
        if v not in valid_codes:
            raise ValueError(f"Invalid cause_code: {v}")
        return v


class ResponsibleParty(BaseModel):
    party_type: str
    party_id: str


class RootCauseAnalysis(BaseModel):
    ranked_causes: List[RankedCause] = Field(max_length=3)
    responsible_parties: List[ResponsibleParty] = Field(max_length=3)


class FinancialResolution(BaseModel):
    currency: str = "BRL"
    item_total_brl: float
    freight_total_brl: float
    payment_total_brl: float
    recommended_refund_brl: float


class CaseOutput(BaseModel):
    case_id: str
    assessment: Assessment
    affected_entities: AffectedEntities
    root_cause_analysis: RootCauseAnalysis
    evidence_ids: List[str] = Field(max_length=10)
    financial_resolution: FinancialResolution
    resolution_actions: List[str] = Field(max_length=5)

    def to_dict(self) -> dict:
        """Convert to dict for JSON serialization."""
        return self.model_dump()
