from typing import List, Optional, Any, Dict
from enum import Enum
from pydantic import BaseModel, Field


class PrimaryIssue(str, Enum):
    CANCELED_ORDER_PAID = "canceled_order_paid"
    UNAVAILABLE_ORDER_PAID = "unavailable_order_paid"
    LATE_DELIVERY_SELLER = "late_delivery_seller"
    LATE_DELIVERY_LOGISTICS = "late_delivery_logistics"
    VALID_SPLIT_PAYMENT = "valid_split_payment"
    UNSUPPORTED_LATE_CLAIM = "unsupported_late_claim"


class RootCauseCode(str, Enum):
    ORDER_CANCELED_AFTER_PAYMENT = "ORDER_CANCELED_AFTER_PAYMENT"
    ORDER_UNAVAILABLE_AFTER_PAYMENT = "ORDER_UNAVAILABLE_AFTER_PAYMENT"
    SELLER_HANDOFF_AFTER_LIMIT = "SELLER_HANDOFF_AFTER_LIMIT"
    CARRIER_DELIVERED_AFTER_ESTIMATE = "CARRIER_DELIVERED_AFTER_ESTIMATE"
    MULTIPLE_PAYMENTS_RECONCILED = "MULTIPLE_PAYMENTS_RECONCILED"
    DELIVERY_WITHIN_ESTIMATE = "DELIVERY_WITHIN_ESTIMATE"


class CaseStatus(str, Enum):
    ACTION_REQUIRED = "action_required"
    NO_ACTION = "no_action"


class ResolutionAction(str, Enum):
    ISSUE_FULL_REFUND = "issue_full_refund"
    REFUND_FREIGHT = "refund_freight"
    EXPLAIN_VALID_SPLIT_PAYMENT = "explain_valid_split_payment"
    REJECT_LATE_REFUND = "reject_late_refund"


class PartyType(str, Enum):
    PLATFORM = "platform"
    SELLER = "seller"
    LOGISTICS_PROVIDER = "logistics_provider"


# --- Input Models ---
class CustomerRequest(BaseModel):
    language: str
    message: str
    claimed_order_id: str


class CaseInput(BaseModel):
    case_id: str
    opened_at: str
    customer_request: CustomerRequest
    policy_version: str = "EC_POLICY_V1"


# --- Output Models ---
class Assessment(BaseModel):
    primary_issue: PrimaryIssue
    case_status: CaseStatus
    confidence: float = Field(..., ge=0.0, le=1.0)


class AffectedEntities(BaseModel):
    order_ids: List[str] = Field(default_factory=list, max_length=5)
    item_ids: List[str] = Field(default_factory=list, max_length=5)
    seller_ids: List[str] = Field(default_factory=list, max_length=5)
    payment_ids: List[str] = Field(default_factory=list, max_length=5)


class RankedCause(BaseModel):
    cause_code: RootCauseCode
    rank: int


class ResponsibleParty(BaseModel):
    party_type: PartyType
    party_id: str


class RootCauseAnalysis(BaseModel):
    ranked_causes: List[RankedCause] = Field(default_factory=list, max_length=3)
    responsible_parties: List[ResponsibleParty] = Field(default_factory=list, max_length=3)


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
    evidence_ids: List[str] = Field(default_factory=list, max_length=10)
    financial_resolution: FinancialResolution
    resolution_actions: List[ResolutionAction] = Field(default_factory=list, max_length=5)


# --- Agent Handoff / A2A Models ---
class A2AEnvelope(BaseModel):
    trace_id: str
    seq: int
    from_agent: str = Field(..., alias="from")
    to_agent: str = Field(..., alias="to")
    type: str
    ts: str
    payload: Dict[str, Any]

    class Config:
        populate_by_name = True


class CaseContext(BaseModel):
    case_id: str
    order_id: str
    claim_family: str
    order_id_verified: bool


class AgentFinding(BaseModel):
    agent: str
    signals: Dict[str, Any]
    evidence_ids: List[str] = Field(default_factory=list)
    data_complete: bool = True
    note: str = ""


class Ruling(BaseModel):
    case_id: str
    primary_issue: PrimaryIssue
    case_status: CaseStatus
    confidence: float
    affected_entities: AffectedEntities
    root_cause_analysis: RootCauseAnalysis
    evidence_ids: List[str]
    financial_resolution: FinancialResolution
    resolution_actions: List[ResolutionAction]
    rationale: str = ""
    conflicts: List[str] = Field(default_factory=list)


class Defect(BaseModel):
    code: str
    field: str
    expected: Any
    got: Any


class DefectReport(BaseModel):
    verdict: str  # "PASS" or "FAIL"
    defects: List[Defect] = Field(default_factory=list)
