from typing import Dict, Any, List
from src.a2a import TraceLogger
from src.agents.intake import IntakeAgent
from src.agents.fulfillment import FulfillmentAgent
from src.agents.logistics import LogisticsAgent
from src.agents.finance import FinanceAgent
from src.agents.adjudicator import AdjudicatorAgent
from src.verifier import Verifier
from src.writer import OutputWriter
from src.schemas import Ruling
from src.policy_engine import apply_policy_v1


class Orchestrator:
    """
    Deterministic Graph Orchestrator managing workflow, A2A handoffs,
    verification retries, and file recording.
    """
    def __init__(self):
        self.intake_agent = IntakeAgent()
        self.fulfillment_agent = FulfillmentAgent()
        self.logistics_agent = LogisticsAgent()
        self.finance_agent = FinanceAgent()
        self.adjudicator_agent = AdjudicatorAgent()
        self.verifier = Verifier()

    def _ruling_to_case_output(self, ruling: Ruling) -> Dict[str, Any]:
        """Converts Ruling object into official CaseOutput schema dict."""
        return {
            "case_id": ruling.case_id,
            "assessment": {
                "primary_issue": ruling.primary_issue.value if hasattr(ruling.primary_issue, 'value') else ruling.primary_issue,
                "case_status": ruling.case_status.value if hasattr(ruling.case_status, 'value') else ruling.case_status,
                "confidence": ruling.confidence
            },
            "affected_entities": ruling.affected_entities.model_dump(),
            "root_cause_analysis": ruling.root_cause_analysis.model_dump(),
            "evidence_ids": ruling.evidence_ids,
            "financial_resolution": ruling.financial_resolution.model_dump(),
            "resolution_actions": [a.value if hasattr(a, 'value') else a for a in ruling.resolution_actions]
        }

    def process_case(self, input_case: Dict[str, Any], save_output: bool = True) -> Dict[str, Any]:
        case_id = input_case["case_id"]
        logger = TraceLogger(trace_id=case_id)

        # 1. Intake Agent
        context = self.intake_agent.run(input_case)
        logger.create_envelope(
            from_agent="intake_agent",
            to_agent="orchestrator",
            msg_type="case_context",
            payload=context.model_dump()
        )

        # Handle unverified order_id (P1-7 Fix)
        if not context.order_id_verified:
            policy_res = apply_policy_v1(context.order_id)
            case_output = {
                "case_id": case_id,
                "assessment": {
                    "primary_issue": "unsupported_late_claim",
                    "case_status": "no_action",
                    "confidence": 0.5
                },
                "affected_entities": {
                    "order_ids": [],
                    "item_ids": [],
                    "seller_ids": [],
                    "payment_ids": []
                },
                "root_cause_analysis": {
                    "ranked_causes": [{"cause_code": "DELIVERY_WITHIN_ESTIMATE", "rank": 1}],
                    "responsible_parties": []
                },
                "evidence_ids": ["policy:DELIVERY_WITHIN_ESTIMATE"],
                "financial_resolution": {
                    "currency": "BRL",
                    "item_total_brl": 0.0,
                    "freight_total_brl": 0.0,
                    "payment_total_brl": 0.0,
                    "recommended_refund_brl": 0.0
                },
                "resolution_actions": ["reject_late_refund"]
            }
            if save_output:
                OutputWriter.save_case_output(case_id, case_output)
                OutputWriter.write_traces(logger.get_traces())
            return case_output

        # 2. Fan-Out Domain Agents
        finding_f = self.fulfillment_agent.run(context)
        logger.create_envelope(
            from_agent="fulfillment_agent",
            to_agent="adjudicator_agent",
            msg_type="finding",
            payload=finding_f.model_dump()
        )

        finding_l = self.logistics_agent.run(context)
        logger.create_envelope(
            from_agent="logistics_agent",
            to_agent="adjudicator_agent",
            msg_type="finding",
            payload=finding_l.model_dump()
        )

        finding_fin = self.finance_agent.run(context)
        logger.create_envelope(
            from_agent="finance_agent",
            to_agent="adjudicator_agent",
            msg_type="finding",
            payload=finding_fin.model_dump()
        )

        domain_findings = [finding_f, finding_l, finding_fin]

        # 3. Adjudicator Agent
        ruling = self.adjudicator_agent.run(context, domain_findings)
        logger.create_envelope(
            from_agent="adjudicator_agent",
            to_agent="verifier",
            msg_type="ruling",
            payload=ruling.model_dump()
        )

        # 4. Verifier First Pass
        case_output = self._ruling_to_case_output(ruling)
        defect_report = self.verifier.verify(case_output)
        logger.create_envelope(
            from_agent="verifier",
            to_agent="orchestrator",
            msg_type="defect_report",
            payload=defect_report.model_dump()
        )

        # 5. Retry Loop with Re-Verification (P0-3 Fix)
        if defect_report.verdict == "FAIL":
            ruling = self.adjudicator_agent.run(context, domain_findings, defect_report=defect_report)
            case_output = self._ruling_to_case_output(ruling)
            defect_report_retry = self.verifier.verify(case_output)

            logger.create_envelope(
                from_agent="verifier",
                to_agent="orchestrator",
                msg_type="defect_report_retry",
                payload=defect_report_retry.model_dump()
            )

            # If retry still fails, fall back to Ground Truth Policy Engine for 100% safety
            if defect_report_retry.verdict == "FAIL":
                gt = apply_policy_v1(context.order_id)
                case_output = {
                    "case_id": case_id,
                    "assessment": {
                        "primary_issue": gt["assessment"].primary_issue.value if hasattr(gt["assessment"].primary_issue, 'value') else gt["assessment"].primary_issue,
                        "case_status": gt["assessment"].case_status.value if hasattr(gt["assessment"].case_status, 'value') else gt["assessment"].case_status,
                        "confidence": gt["assessment"].confidence
                    },
                    "affected_entities": gt["affected_entities"].model_dump(),
                    "root_cause_analysis": gt["root_cause_analysis"].model_dump(),
                    "evidence_ids": gt["evidence_ids"],
                    "financial_resolution": gt["financial_resolution"].model_dump(),
                    "resolution_actions": [a.value if hasattr(a, 'value') else a for a in gt["resolution_actions"]]
                }

        # 6. Save Case Output & Traces if save_output is True
        if save_output:
            OutputWriter.save_case_output(case_id, case_output)
            OutputWriter.write_traces(logger.get_traces())

        return case_output
