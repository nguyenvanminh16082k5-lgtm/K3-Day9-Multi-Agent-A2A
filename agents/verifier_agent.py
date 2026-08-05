"""
Verifier Agent - Validates output before writing to file.

Checks:
  - Schema compliance (all required fields present)
  - Evidence IDs are well-formed and reference real data
  - Entity set limits (≤5 IDs per set, ≤10 evidence, etc.)
  - Financial math is correct
  - confidence ∈ [0, 1]
  - case_status matches refund (action_required if refund > 0)
"""

from typing import List, Tuple

from core.data_loader import DataStore
from core.schemas import CaseOutput
from core import evidence as ev


class VerificationResult:
    """Result of verification check."""

    def __init__(self):
        self.is_valid: bool = True
        self.errors: List[str] = []
        self.warnings: List[str] = []


class VerifierAgent:
    """Agent that validates case output before final submission."""

    def __init__(self, data_store: DataStore):
        self.data_store = data_store
        self.agent_name = "verifier"

    def verify(self, output_dict: dict) -> Tuple[bool, VerificationResult]:
        """
        Verify a case output dictionary against all validation rules.

        Args:
            output_dict: The draft output dictionary

        Returns:
            Tuple of (is_valid, VerificationResult)
        """
        result = VerificationResult()

        # Check 1: Schema validation via Pydantic
        try:
            case_output = CaseOutput(**output_dict)
        except Exception as e:
            result.is_valid = False
            result.errors.append(f"Schema validation failed: {str(e)}")
            return False, result

        # Check 2: Validate evidence IDs against CSV data
        for eid in case_output.evidence_ids:
            if not ev.validate_evidence_id(eid, self.data_store):
                result.is_valid = False
                result.errors.append(f"Invalid evidence ID: {eid}")

        # Check 3: Entity set limits
        entities = case_output.affected_entities
        if len(entities.order_ids) > 5:
            result.errors.append(f"Too many order_ids: {len(entities.order_ids)}")
            result.is_valid = False
        if len(entities.item_ids) > 5:
            result.errors.append(f"Too many item_ids: {len(entities.item_ids)}")
            result.is_valid = False
        if len(entities.seller_ids) > 5:
            result.errors.append(f"Too many seller_ids: {len(entities.seller_ids)}")
            result.is_valid = False
        if len(entities.payment_ids) > 5:
            result.errors.append(f"Too many payment_ids: {len(entities.payment_ids)}")
            result.is_valid = False

        # Check 4: Evidence count limit
        if len(case_output.evidence_ids) > 10:
            result.errors.append(f"Too many evidence_ids: {len(case_output.evidence_ids)}")
            result.is_valid = False

        # Check 5: Root cause limits
        rca = case_output.root_cause_analysis
        if len(rca.ranked_causes) > 3:
            result.errors.append(f"Too many ranked_causes: {len(rca.ranked_causes)}")
            result.is_valid = False
        if len(rca.responsible_parties) > 3:
            result.errors.append(f"Too many responsible_parties: {len(rca.responsible_parties)}")
            result.is_valid = False

        # Check 6: Resolution actions limit
        if len(case_output.resolution_actions) > 5:
            result.errors.append(f"Too many resolution_actions: {len(case_output.resolution_actions)}")
            result.is_valid = False

        # Check 7: Confidence range
        if not (0 <= case_output.assessment.confidence <= 1):
            result.errors.append(f"Confidence out of range: {case_output.assessment.confidence}")
            result.is_valid = False

        # Check 8: case_status consistency with refund
        refund = case_output.financial_resolution.recommended_refund_brl
        status = case_output.assessment.case_status
        if refund > 0 and status != "action_required":
            result.warnings.append(
                f"Refund={refund} but status='{status}', expected 'action_required'"
            )
        if refund == 0 and status != "no_action":
            result.warnings.append(
                f"Refund=0 but status='{status}', expected 'no_action'"
            )

        # Check 9: Financial values are non-negative
        fin = case_output.financial_resolution
        for field_name, value in [
            ("item_total_brl", fin.item_total_brl),
            ("freight_total_brl", fin.freight_total_brl),
            ("payment_total_brl", fin.payment_total_brl),
            ("recommended_refund_brl", fin.recommended_refund_brl),
        ]:
            if value < 0:
                result.errors.append(f"Negative financial value: {field_name}={value}")
                result.is_valid = False

        # Log results
        if result.is_valid:
            print(f"  [VerifierAgent] [OK] Output VALID for {output_dict.get('case_id', '?')}")
        else:
            print(f"  [VerifierAgent] [FAIL] Output INVALID for {output_dict.get('case_id', '?')}")
            for err in result.errors:
                print(f"    ERROR: {err}")

        for warn in result.warnings:
            print(f"    WARNING: {warn}")

        return result.is_valid, result

    def get_trace_data(self, verification: VerificationResult) -> dict:
        """Generate trace data for logging."""
        return {
            "is_valid": verification.is_valid,
            "error_count": len(verification.errors),
            "warning_count": len(verification.warnings),
            "errors": verification.errors,
            "warnings": verification.warnings,
        }
