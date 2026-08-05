"""Adjudicator agent — synthesizes the three domain Findings into a
confidence score and conflict flag.

The Ruling itself (primary_issue, responsible party, refund, action) is
NOT decided by this agent — it is computed deterministically by
policy_engine.apply_policy_v1 before this call and handed in as
`ruling_skeleton`, purely as context. Per the lab's explicit rule that
policy must be the final authority for refund/exchange/delivery/fraud
decisions, no LLM call in this pipeline is allowed to override it. The
Adjudicator's only real judgment — assigning `confidence` — is a directly
graded field (20% weight, combined with primary_issue).
"""
from __future__ import annotations

import asyncio

from openai import AsyncOpenAI

from src.llm_client import call_structured
from src.policy_engine import Ruling
from src.schemas import AdjudicatorOutput, FinanceFinding, FulfillmentFinding, LogisticsFinding

SYSTEM_PROMPT = """You are the Adjudicator agent in a deterministic e-commerce dispute resolution pipeline.
The final ruling (primary_issue, responsible party, refund amount, resolution action) has ALREADY been
computed by a deterministic policy engine and is given to you as `ruling_skeleton` — you do not decide
it and must not contradict it. Your only job: read the three domain findings (fulfillment, logistics,
finance) and decide (1) whether they conflict with each other or with the ruling_skeleton
(has_conflict), and (2) a confidence score for the overall ruling. Confidence guidance: 0.95-0.98 when
all three findings report data_complete=true and confirms_signals=true with no conflict; 0.85-0.92 when
any finding reports data_complete=false (data is genuinely incomplete); never exactly 1.0; never below
0.5 for a determinate ruling. Respond only in the given schema."""


def fallback(all_data_complete: bool) -> AdjudicatorOutput:
    confidence = 0.9 if all_data_complete else 0.85
    return AdjudicatorOutput(
        confidence=confidence, has_conflict=False, note="llm_call_failed_fallback_used"
    )


async def run(
    *,
    case_id: str,
    fulfillment: FulfillmentFinding,
    logistics: LogisticsFinding,
    finance: FinanceFinding,
    ruling: Ruling,
    client: AsyncOpenAI,
    semaphore: asyncio.Semaphore,
    defects: list[dict] | None = None,
) -> AdjudicatorOutput:
    all_data_complete = fulfillment.data_complete and logistics.data_complete and finance.data_complete

    payload = {
        "case_id": case_id,
        "fulfillment": fulfillment.model_dump(),
        "logistics": logistics.model_dump(),
        "finance": finance.model_dump(),
        "ruling_skeleton": {
            "primary_issue": ruling.primary_issue,
            "case_status": ruling.case_status,
            "cause_code": ruling.cause_code,
            "refund_brl": ruling.refund_brl,
            "resolution_action": ruling.resolution_action,
        },
        "all_data_complete": all_data_complete,
    }
    if defects:
        payload["previous_attempt_defects"] = defects
        payload["instruction"] = (
            "Your previous confidence/conflict assessment failed verification for the reasons in "
            "previous_attempt_defects. Provide a corrected confidence within the valid bounds."
        )

    result = await call_structured(
        system_prompt=SYSTEM_PROMPT,
        user_payload=payload,
        response_model=AdjudicatorOutput,
        client=client,
        semaphore=semaphore,
    )
    return result if result is not None else fallback(all_data_complete)
