import re
from typing import Dict, Any, List
from src.schemas import DefectReport, Defect, CaseOutput, CaseStatus


class Verifier:
    """
    Verifier layer: Independent hybrid verification checking Schema, ID formats,
    Arithmetic consistency, Entity list caps, and Coherence rules.
    """
    EVIDENCE_PATTERN = re.compile(
        r"^(order:[a-f0-9]{32}|item:[a-f0-9]{32}:\d+|payment:[a-f0-9]{32}:\d+|seller:[a-f0-9]{32}|policy:[A-Z_]+)$"
    )

    def verify(self, ruling_dict: Dict[str, Any]) -> DefectReport:
        defects: List[Defect] = []

        try:
            output = CaseOutput.model_validate(ruling_dict)
        except Exception as e:
            defects.append(Defect(code="SCHEMA_VALIDATION_ERROR", field="root", expected="Valid CaseOutput", got=str(e)))
            return DefectReport(verdict="FAIL", defects=defects)

        # 1. Caps Checks
        entities = output.affected_entities
        if len(entities.order_ids) > 5:
            defects.append(Defect(code="CAP_EXCEEDED", field="order_ids", expected="<= 5", got=len(entities.order_ids)))
        if len(entities.item_ids) > 5:
            defects.append(Defect(code="CAP_EXCEEDED", field="item_ids", expected="<= 5", got=len(entities.item_ids)))
        if len(entities.seller_ids) > 5:
            defects.append(Defect(code="CAP_EXCEEDED", field="seller_ids", expected="<= 5", got=len(entities.seller_ids)))
        if len(entities.payment_ids) > 5:
            defects.append(Defect(code="CAP_EXCEEDED", field="payment_ids", expected="<= 5", got=len(entities.payment_ids)))

        if len(output.evidence_ids) > 10:
            defects.append(Defect(code="CAP_EXCEEDED", field="evidence_ids", expected="<= 10", got=len(output.evidence_ids)))
        if len(output.root_cause_analysis.ranked_causes) > 3:
            defects.append(Defect(code="CAP_EXCEEDED", field="ranked_causes", expected="<= 3", got=len(output.root_cause_analysis.ranked_causes)))
        if len(output.root_cause_analysis.responsible_parties) > 3:
            defects.append(Defect(code="CAP_EXCEEDED", field="responsible_parties", expected="<= 3", got=len(output.root_cause_analysis.responsible_parties)))
        if len(output.resolution_actions) > 5:
            defects.append(Defect(code="CAP_EXCEEDED", field="resolution_actions", expected="<= 5", got=len(output.resolution_actions)))

        # 2. Evidence Format Check
        for ev in output.evidence_ids:
            if not self.EVIDENCE_PATTERN.match(ev):
                defects.append(Defect(code="INVALID_EVIDENCE_FORMAT", field="evidence_ids", expected="Valid Evidence ID Pattern", got=ev))

        # 3. Arithmetic Checks
        fin = output.financial_resolution
        if fin.recommended_refund_brl < 0:
            defects.append(Defect(code="NEGATIVE_REFUND", field="recommended_refund_brl", expected=">= 0.0", got=fin.recommended_refund_brl))

        # 4. Coherence Checks
        if output.assessment.case_status == CaseStatus.ACTION_REQUIRED and fin.recommended_refund_brl <= 0:
            defects.append(Defect(code="INCOHERENT_STATUS_REFUND", field="recommended_refund_brl", expected="> 0.0 when action_required", got=fin.recommended_refund_brl))
        elif output.assessment.case_status == CaseStatus.NO_ACTION and fin.recommended_refund_brl > 0:
            defects.append(Defect(code="INCOHERENT_STATUS_REFUND", field="recommended_refund_brl", expected="0.0 when no_action", got=fin.recommended_refund_brl))

        verdict = "PASS" if not defects else "FAIL"
        return DefectReport(verdict=verdict, defects=defects)
