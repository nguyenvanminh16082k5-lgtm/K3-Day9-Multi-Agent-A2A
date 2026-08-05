from typing import Dict, Any, List
from src.agents.base import BaseAgent
from src.schemas import Ruling, AgentFinding, CaseContext
from src.policy_engine import apply_policy_v1


class AdjudicatorAgent(BaseAgent):
    """
    Agent ⑤ Adjudicator: Synthesizes domain findings, resolves conflicts, and applies policy engine.
    """
    def __init__(self):
        super().__init__(agent_name="adjudicator_agent", system_prompt="You adjudicate e-commerce dispute cases.")

    def run(self, context: CaseContext, findings: List[AgentFinding]) -> Ruling:
        order_id = context.order_id
        policy_result = apply_policy_v1(order_id)

        # Construct Ruling object
        ruling = Ruling(
            case_id=context.case_id,
            primary_issue=policy_result["assessment"].primary_issue,
            case_status=policy_result["assessment"].case_status,
            confidence=policy_result["assessment"].confidence,
            affected_entities=policy_result["affected_entities"],
            root_cause_analysis=policy_result["root_cause_analysis"],
            evidence_ids=policy_result["evidence_ids"],
            financial_resolution=policy_result["financial_resolution"],
            resolution_actions=policy_result["resolution_actions"],
            rationale=f"Resolved via EC_POLICY_V1 matrix for case {context.case_id}."
        )

        return ruling
