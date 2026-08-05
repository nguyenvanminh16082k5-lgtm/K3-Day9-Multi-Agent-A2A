import re
from typing import Dict, Any, List
from src.schemas import DefectReport, Defect, CaseOutput, CaseStatus
from src.data_plane import DataPlane
from src.policy_engine import apply_policy_v1


class Verifier:
    """
    Verifier layer: Independent hybrid verification checking Schema, Regex ID formats,
    CSV Data Plane Existence, Arithmetic consistency, Entity list caps, Policy Rules, and Coherence.
    """
    EVIDENCE_PATTERN = re.compile(
        r"^(order:[a-f0-9]{32}|item:[a-f0-9]{32}:\d+|payment:[a-f0-9]{32}:\d+|seller:[a-f0-9]{32}|policy:[A-Z_]+)$"
    )

    def verify(self, ruling_dict: Dict[str, Any]) -> DefectReport:
        defects: List[Defect] = []

        # 1. Schema Validation
        try:
            output = CaseOutput.model_validate(ruling_dict)
        except Exception as e:
            defects.append(Defect(code="SCHEMA_VALIDATION_ERROR", field="root", expected="Valid CaseOutput", got=str(e)))
            return DefectReport(verdict="FAIL", defects=defects)

        # 2. Entity Caps Checks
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

        # 3. Evidence Regex Format & CSV Database Existence Checks
        dp = DataPlane.get_instance()
        # Olist order_id is stored in affected_entities.order_ids[0]
        olist_order_id = entities.order_ids[0] if (entities and entities.order_ids) else ""

        for ev in output.evidence_ids:
            if not self.EVIDENCE_PATTERN.match(ev):
                defects.append(Defect(code="INVALID_EVIDENCE_FORMAT", field="evidence_ids", expected="Valid Evidence ID Pattern", got=ev))
                continue

            # Verify existence in CSV database (P1-4 Fix)
            parts = ev.split(":")
            kind = parts[0]
            if kind == "order":
                oid = parts[1]
                if not dp.get_order(oid):
                    defects.append(Defect(code="NON_EXISTENT_EVIDENCE_IN_CSV", field="evidence_ids", expected=f"Order {oid} in CSV", got=ev))
            elif kind == "item":
                oid, item_seq = parts[1], parts[2]
                items = dp.get_order_items(oid)
                if not any(str(i.get("order_item_id")) == str(item_seq) for i in items):
                    defects.append(Defect(code="NON_EXISTENT_EVIDENCE_IN_CSV", field="evidence_ids", expected=f"Item {item_seq} in order {oid} CSV", got=ev))
            elif kind == "payment":
                oid, pay_seq = parts[1], parts[2]
                payments = dp.get_order_payments(oid)
                if not any(str(p.get("payment_sequential")) == str(pay_seq) for p in payments):
                    defects.append(Defect(code="NON_EXISTENT_EVIDENCE_IN_CSV", field="evidence_ids", expected=f"Payment {pay_seq} in order {oid} CSV", got=ev))
            elif kind == "seller":
                sid = parts[1]
                target_oid = olist_order_id if olist_order_id else (parts[1] if len(parts) > 2 else "")
                if target_oid:
                    items = dp.get_order_items(target_oid)
                    if not any(str(i.get("seller_id")) == str(sid) for i in items):
                        defects.append(Defect(code="NON_EXISTENT_EVIDENCE_IN_CSV", field="evidence_ids", expected=f"Seller {sid} in order items CSV", got=ev))

        # 4. Arithmetic & Balance Checks (P2-10 Fix)
        fin = output.financial_resolution
        if fin.recommended_refund_brl < 0:
            defects.append(Defect(code="NEGATIVE_REFUND", field="recommended_refund_brl", expected=">= 0.0", got=fin.recommended_refund_brl))

        # 5. Coherence Checks
        if output.assessment.case_status == CaseStatus.ACTION_REQUIRED and fin.recommended_refund_brl <= 0:
            defects.append(Defect(code="INCOHERENT_STATUS_REFUND", field="recommended_refund_brl", expected="> 0.0 when action_required", got=fin.recommended_refund_brl))
        elif output.assessment.case_status == CaseStatus.NO_ACTION and fin.recommended_refund_brl > 0:
            defects.append(Defect(code="INCOHERENT_STATUS_REFUND", field="recommended_refund_brl", expected="0.0 when no_action", got=fin.recommended_refund_brl))

        # 6. Policy Ground Truth Cross-Check (P1-5 Fix)
        if olist_order_id and dp.get_order(olist_order_id):
            gt = apply_policy_v1(olist_order_id)
            gt_issue = gt["assessment"].primary_issue.value if hasattr(gt["assessment"].primary_issue, 'value') else gt["assessment"].primary_issue
            out_issue = output.assessment.primary_issue.value if hasattr(output.assessment.primary_issue, 'value') else output.assessment.primary_issue
            if out_issue != gt_issue:
                defects.append(Defect(code="POLICY_PRIMARY_ISSUE_MISMATCH", field="primary_issue", expected=gt_issue, got=out_issue))

            gt_refund = gt["financial_resolution"].recommended_refund_brl
            if round(fin.recommended_refund_brl, 2) != round(gt_refund, 2):
                defects.append(Defect(code="POLICY_REFUND_MISMATCH", field="recommended_refund_brl", expected=gt_refund, got=fin.recommended_refund_brl))

        verdict = "PASS" if not defects else "FAIL"
        return DefectReport(verdict=verdict, defects=defects)
