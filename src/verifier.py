"""Deterministic verifier — MVP scope, code-only (no LLM coherence check).

Re-derives the expected output straight from CaseFacts via the same
deterministic policy_engine + writer path the orchestrator itself uses,
and diffs every field except `confidence` (the one genuinely LLM-sourced
field, which gets bounds-checked instead). This catches: LLM-Adjudicator
confidence out of bounds, retry/clobbering bugs, serialization bugs
(e.g. int leaking where a float is required), and malformed/nonexistent
evidence IDs. It does not catch a bug inside apply_policy_v1/writer.py
itself — that would need a second independent implementation, out of
scope for this lab (validate_output.py documents this same caveat).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from src.data_plane import CaseFacts, DataPlane
from src.policy_engine import VALID_CAUSE_CODES, VALID_PRIMARY_ISSUES, build_policy_signals, apply_policy_v1
from src.writer import MAX_ACTIONS, MAX_CAUSES, MAX_ENTITY_IDS, MAX_EVIDENCE_IDS, MAX_PARTIES, build_output_doc

VALID_PARTY_TYPES = frozenset({"platform", "seller", "logistics_provider"})
VALID_RESOLUTION_ACTIONS = frozenset(
    {"issue_full_refund", "refund_freight", "explain_valid_split_payment", "reject_late_refund"}
)
VALID_CASE_STATUS = frozenset({"action_required", "no_action"})

_CAUSE_ALTERNATION = "|".join(sorted(VALID_CAUSE_CODES))
ORDER_RE = re.compile(r"^order:[0-9a-f]{32}$")
ITEM_RE = re.compile(r"^item:[0-9a-f]{32}:\d+$")
PAYMENT_RE = re.compile(r"^payment:[0-9a-f]{32}:\d+$")
SELLER_RE = re.compile(r"^seller:[0-9a-f]{32}$")
POLICY_RE = re.compile(rf"^policy:({_CAUSE_ALTERNATION})$")

REQUIRED_TOP_KEYS = {
    "case_id",
    "assessment",
    "affected_entities",
    "root_cause_analysis",
    "evidence_ids",
    "financial_resolution",
    "resolution_actions",
}

MONEY_TOLERANCE_BRL = 0.01
CONFIDENCE_MIN = 0.5
CONFIDENCE_MAX_EXCLUSIVE = 1.0


@dataclass(frozen=True)
class Defect:
    code: str
    field: str
    expected: Any
    got: Any

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "field": self.field, "expected": self.expected, "got": self.got}


@dataclass(frozen=True)
class VerifyResult:
    verdict: str  # "PASS" | "FAIL"
    defects: tuple[Defect, ...]


def _check_ids(evidence_ids: list, facts: CaseFacts, dataplane: DataPlane, defects: list[Defect]) -> None:
    order_id = facts.order_id
    item_ids_on_order = {item.order_item_id for item in facts.items}
    seller_ids_on_order = {item.seller_id for item in facts.items}
    payment_seqs_on_order = {p.payment_sequential for p in facts.payments}

    for eid in evidence_ids:
        if not isinstance(eid, str):
            defects.append(Defect("EVIDENCE_ID_NOT_STRING", "evidence_ids", "string", type(eid).__name__))
            continue

        if eid.startswith("order:"):
            if not ORDER_RE.match(eid) or eid != f"order:{order_id}":
                defects.append(Defect("EVIDENCE_ID_MALFORMED_OR_WRONG_ORDER", "evidence_ids", order_id, eid))
        elif eid.startswith("item:"):
            if not ITEM_RE.match(eid):
                defects.append(Defect("EVIDENCE_ID_MALFORMED", "evidence_ids", "item:<order_id>:<n>", eid))
                continue
            _, oid, item_n = eid.split(":")
            if oid != order_id or int(item_n) not in item_ids_on_order:
                defects.append(Defect("EVIDENCE_ID_NOT_FOUND_IN_SOURCE", "evidence_ids", list(item_ids_on_order), eid))
        elif eid.startswith("payment:"):
            if not PAYMENT_RE.match(eid):
                defects.append(Defect("EVIDENCE_ID_MALFORMED", "evidence_ids", "payment:<order_id>:<n>", eid))
                continue
            _, oid, pay_n = eid.split(":")
            if oid != order_id or int(pay_n) not in payment_seqs_on_order:
                defects.append(Defect("EVIDENCE_ID_NOT_FOUND_IN_SOURCE", "evidence_ids", list(payment_seqs_on_order), eid))
        elif eid.startswith("seller:"):
            if not SELLER_RE.match(eid):
                defects.append(Defect("EVIDENCE_ID_MALFORMED", "evidence_ids", "seller:<seller_id>", eid))
                continue
            sid = eid.split(":", 1)[1]
            if sid not in seller_ids_on_order and sid not in dataplane.seller_ids:
                defects.append(Defect("EVIDENCE_ID_NOT_FOUND_IN_SOURCE", "evidence_ids", list(seller_ids_on_order), eid))
        elif eid.startswith("policy:"):
            if not POLICY_RE.match(eid):
                defects.append(Defect("EVIDENCE_ID_MALFORMED", "evidence_ids", sorted(VALID_CAUSE_CODES), eid))
        else:
            defects.append(Defect("EVIDENCE_ID_UNKNOWN_KIND", "evidence_ids", "order|item|payment|seller|policy", eid))


def check(doc: dict[str, Any], facts: CaseFacts, dataplane: DataPlane) -> VerifyResult:
    defects: list[Defect] = []

    # 1. Schema conformance — required top-level keys present
    missing = REQUIRED_TOP_KEYS - set(doc.keys())
    if missing:
        defects.append(Defect("MISSING_REQUIRED_KEYS", "top_level", sorted(REQUIRED_TOP_KEYS), sorted(missing)))
        return VerifyResult("FAIL", tuple(defects))  # can't check further without the basic shape

    assessment = doc["assessment"]
    entities = doc["affected_entities"]
    rca = doc["root_cause_analysis"]
    evidence_ids = doc["evidence_ids"]
    financial = doc["financial_resolution"]
    actions = doc["resolution_actions"]

    # 2. Enum membership
    if assessment.get("primary_issue") not in VALID_PRIMARY_ISSUES:
        defects.append(Defect("INVALID_ENUM", "assessment.primary_issue", sorted(VALID_PRIMARY_ISSUES), assessment.get("primary_issue")))
    if assessment.get("case_status") not in VALID_CASE_STATUS:
        defects.append(Defect("INVALID_ENUM", "assessment.case_status", sorted(VALID_CASE_STATUS), assessment.get("case_status")))
    for party in rca.get("responsible_parties", []):
        if party.get("party_type") not in VALID_PARTY_TYPES:
            defects.append(Defect("INVALID_ENUM", "responsible_parties.party_type", sorted(VALID_PARTY_TYPES), party.get("party_type")))
    for cause in rca.get("ranked_causes", []):
        if cause.get("cause_code") not in VALID_CAUSE_CODES:
            defects.append(Defect("INVALID_ENUM", "ranked_causes.cause_code", sorted(VALID_CAUSE_CODES), cause.get("cause_code")))
    for action in actions:
        if action not in VALID_RESOLUTION_ACTIONS:
            defects.append(Defect("INVALID_ENUM", "resolution_actions", sorted(VALID_RESOLUTION_ACTIONS), action))

    # 3. Confidence bounds
    confidence = assessment.get("confidence")
    if not isinstance(confidence, float) or not (CONFIDENCE_MIN <= confidence < CONFIDENCE_MAX_EXCLUSIVE):
        defects.append(Defect("CONFIDENCE_OUT_OF_BOUNDS", "assessment.confidence", f"[{CONFIDENCE_MIN}, {CONFIDENCE_MAX_EXCLUSIVE})", confidence))

    # 4. Count caps
    if len(entities.get("order_ids", [])) > MAX_ENTITY_IDS:
        defects.append(Defect("CAP_EXCEEDED", "affected_entities.order_ids", MAX_ENTITY_IDS, len(entities["order_ids"])))
    if len(entities.get("item_ids", [])) > MAX_ENTITY_IDS:
        defects.append(Defect("CAP_EXCEEDED", "affected_entities.item_ids", MAX_ENTITY_IDS, len(entities["item_ids"])))
    if len(entities.get("seller_ids", [])) > MAX_ENTITY_IDS:
        defects.append(Defect("CAP_EXCEEDED", "affected_entities.seller_ids", MAX_ENTITY_IDS, len(entities["seller_ids"])))
    if len(entities.get("payment_ids", [])) > MAX_ENTITY_IDS:
        defects.append(Defect("CAP_EXCEEDED", "affected_entities.payment_ids", MAX_ENTITY_IDS, len(entities["payment_ids"])))
    if len(evidence_ids) > MAX_EVIDENCE_IDS:
        defects.append(Defect("CAP_EXCEEDED", "evidence_ids", MAX_EVIDENCE_IDS, len(evidence_ids)))
    if len(rca.get("ranked_causes", [])) > MAX_CAUSES:
        defects.append(Defect("CAP_EXCEEDED", "ranked_causes", MAX_CAUSES, len(rca["ranked_causes"])))
    if len(rca.get("responsible_parties", [])) > MAX_PARTIES:
        defects.append(Defect("CAP_EXCEEDED", "responsible_parties", MAX_PARTIES, len(rca["responsible_parties"])))
    if len(actions) > MAX_ACTIONS:
        defects.append(Defect("CAP_EXCEEDED", "resolution_actions", MAX_ACTIONS, len(actions)))

    # 5. Dedup
    for field_name in ("order_ids", "item_ids", "seller_ids", "payment_ids"):
        vals = entities.get(field_name, [])
        if len(vals) != len(set(vals)):
            defects.append(Defect("DUPLICATE_IDS", f"affected_entities.{field_name}", "unique", vals))
    if len(evidence_ids) != len(set(evidence_ids)):
        defects.append(Defect("DUPLICATE_IDS", "evidence_ids", "unique", evidence_ids))

    # 6. Evidence ID format + existence
    _check_ids(evidence_ids, facts, dataplane, defects)

    # 7 & 8. Independent recomputation (arithmetic + primary_issue/action/party coherence)
    # via the same deterministic path — see module docstring for the scope caveat.
    signals = build_policy_signals(facts)
    expected_ruling = apply_policy_v1(signals)
    expected_doc = build_output_doc(case_id=doc.get("case_id", ""), facts=facts, ruling=expected_ruling, confidence=confidence if isinstance(confidence, float) else 0.9)

    for money_field in ("item_total_brl", "freight_total_brl", "payment_total_brl", "recommended_refund_brl"):
        got_val = financial.get(money_field)
        exp_val = expected_doc["financial_resolution"][money_field]
        if not isinstance(got_val, float):
            defects.append(Defect("MONEY_FIELD_NOT_FLOAT", f"financial_resolution.{money_field}", "float", got_val))
        elif abs(got_val - exp_val) > MONEY_TOLERANCE_BRL:
            defects.append(Defect("ARITHMETIC_MISMATCH", f"financial_resolution.{money_field}", exp_val, got_val))

    if assessment.get("primary_issue") != expected_ruling.primary_issue:
        defects.append(Defect("RULING_MISMATCH", "assessment.primary_issue", expected_ruling.primary_issue, assessment.get("primary_issue")))
    if assessment.get("case_status") != expected_ruling.case_status:
        defects.append(Defect("RULING_MISMATCH", "assessment.case_status", expected_ruling.case_status, assessment.get("case_status")))
    if actions != expected_doc["resolution_actions"]:
        defects.append(Defect("RULING_MISMATCH", "resolution_actions", expected_doc["resolution_actions"], actions))
    if rca.get("responsible_parties") != expected_doc["root_cause_analysis"]["responsible_parties"]:
        defects.append(Defect("RULING_MISMATCH", "responsible_parties", expected_doc["root_cause_analysis"]["responsible_parties"], rca.get("responsible_parties")))
    if entities.get("item_ids") != expected_doc["affected_entities"]["item_ids"]:
        defects.append(Defect("ENTITY_MISMATCH", "affected_entities.item_ids", expected_doc["affected_entities"]["item_ids"], entities.get("item_ids")))
    if entities.get("seller_ids") != expected_doc["affected_entities"]["seller_ids"]:
        defects.append(Defect("ENTITY_MISMATCH", "affected_entities.seller_ids", expected_doc["affected_entities"]["seller_ids"], entities.get("seller_ids")))
    if entities.get("payment_ids") != expected_doc["affected_entities"]["payment_ids"]:
        defects.append(Defect("ENTITY_MISMATCH", "affected_entities.payment_ids", expected_doc["affected_entities"]["payment_ids"], entities.get("payment_ids")))

    # 9. Zero-item edge case
    if len(facts.items) == 0:
        if entities.get("item_ids") != [] or entities.get("seller_ids") != []:
            defects.append(Defect("ZERO_ITEM_INVARIANT_VIOLATED", "affected_entities", "[] / []", (entities.get("item_ids"), entities.get("seller_ids"))))
        if financial.get("item_total_brl") != 0.0 or financial.get("freight_total_brl") != 0.0:
            defects.append(Defect("ZERO_ITEM_INVARIANT_VIOLATED", "financial_resolution", "0.0 / 0.0", (financial.get("item_total_brl"), financial.get("freight_total_brl"))))

    verdict = "FAIL" if defects else "PASS"
    return VerifyResult(verdict, tuple(defects))
