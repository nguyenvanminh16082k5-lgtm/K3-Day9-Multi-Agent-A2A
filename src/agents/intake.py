"""Intake agent — reads the Vietnamese complaint, classifies claim_family.

claim_family is routing/trace metadata ONLY. It is never read by
apply_policy_v1 or any other agent's ruling logic, and it never gates
which domain agents run (Fulfillment/Logistics/Finance always run for
every case). This is the deliberate fix for the documented trap: 25 of the
50 cases mention "giao trễ" (late delivery) but 9 of those are actually
not late — trusting the customer's framing would misclassify them.
"""
from __future__ import annotations

import asyncio

from openai import AsyncOpenAI

from src.llm_client import call_structured
from src.schemas import IntakeOutput

SYSTEM_PROMPT = """You are the Intake agent in a deterministic e-commerce dispute resolution pipeline.
You read a Vietnamese-language customer complaint and classify what the customer is complaining about.
This classification is for internal routing and logging only — it will NEVER be used to determine
the final ruling or refund, so classify based on what the customer says, even if their claim later
turns out to be factually wrong. Never invent facts about the order. Respond only in the given schema."""


def fallback(message: str) -> IntakeOutput:
    return IntakeOutput(claim_family="other", note="llm_call_failed_fallback_used")


async def run(
    *, case_id: str, message: str, order_id_verified: bool, client: AsyncOpenAI, semaphore: asyncio.Semaphore
) -> IntakeOutput:
    result = await call_structured(
        system_prompt=SYSTEM_PROMPT,
        user_payload={
            "case_id": case_id,
            "customer_message": message,
            "claimed_order_id_verified_to_exist": order_id_verified,
        },
        response_model=IntakeOutput,
        client=client,
        semaphore=semaphore,
    )
    return result if result is not None else fallback(message)
