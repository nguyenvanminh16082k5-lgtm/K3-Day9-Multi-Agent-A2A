from typing import Dict, Any, List, Optional
from src.agents.base import BaseAgent
from src.schemas import Ruling, AgentFinding, CaseContext, DefectReport
from src.policy_engine import apply_policy_v1


ADJUDICATOR_SYSTEM_PROMPT = """
You are the Adjudicator Agent in an E-commerce Dispute Resolution Multi-Agent System.
Your task is to synthesize domain findings (Fulfillment, Logistics, Finance), identify conflicts, and produce the final Ruling:
1. Reconcile domain findings with EC_POLICY_V1 business rules.
2. Evaluate confidence score (0.95-0.98 for complete cases, 0.85-0.92 for 0-item edge cases).
3. If a DefectReport is provided from a previous verification failure, resolve the defects.
"""


class AdjudicatorAgent(BaseAgent):
    """
    Agent ⑤ Adjudicator: Synthesizes domain findings, resolves conflicts,
    applies policy engine, and constructs the official Ruling object.
    """
    def __init__(self):
        super().__init__(
            agent_name="adjudicator_agent",
            system_prompt=ADJUDICATOR_SYSTEM_PROMPT
        )

    def run(
        self,
        context: CaseContext,
        findings: List[AgentFinding],
        defect_report: Optional[DefectReport] = None
    ) -> Ruling:
        order_id = context.order_id
        policy_result = apply_policy_v1(order_id)

        conflicts = []
        # Check for potential conflicts across findings
        f_finding = next((f for f in findings if f.agent == "fulfillment_agent"), None)
        l_finding = next((f for f in findings if f.agent == "logistics_agent"), None)

        if f_finding and l_finding:
            if f_finding.signals.get("handoff_breach") and not l_finding.signals.get("is_late"):
                conflicts.append("Seller breached limit date but carrier delivered within estimate.")

        fallback_ruling = {
            "case_id": context.case_id,
            "primary_issue": policy_result["assessment"].primary_issue.value if hasattr(policy_result["assessment"].primary_issue, 'value') else policy_result["assessment"].primary_issue,
            "case_status": policy_result["assessment"].case_status.value if hasattr(policy_result["assessment"].case_status, 'value') else policy_result["assessment"].case_status,
            "confidence": policy_result["assessment"].confidence,
            "affected_entities": policy_result["affected_entities"].model_dump(),
            "root_cause_analysis": policy_result["root_cause_analysis"].model_dump(),
            "evidence_ids": policy_result["evidence_ids"],
            "financial_resolution": policy_result["financial_resolution"].model_dump(),
            "resolution_actions": [a.value if hasattr(a, 'value') else a for a in policy_result["resolution_actions"]],
            "rationale": f"Adjudicated case {context.case_id} via EC_POLICY_V1 priority rules.",
            "conflicts": conflicts
        }

        prompt = f"Case ID: {context.case_id}\nOrder ID: {order_id}\nFindings Count: {len(findings)}\nConflicts: {conflicts}"
        if defect_report:
            prompt += f"\nPrevious Verification Defects: {defect_report.model_dump()}"

        # Call LLM Provider (with fallback to fallback_ruling if offline/unconfigured API key)
        ruling = self.provider.generate_structured(
            prompt=prompt,
            response_schema=Ruling,
            system_prompt=self.system_prompt,
            fallback_data=fallback_ruling
        )

        return ruling
