"""Fulfillment agent — interprets order status + seller handoff-timing facts.

Receives only pre-computed booleans/counts from the Data Plane (via
tools.get_order_status / tools.get_item_handoff) — never a raw order_id,
item_id, or seller_id string, so there is nothing ID-shaped for the model
to transcribe.
"""
from __future__ import annotations

import asyncio

from openai import AsyncOpenAI

from src import tools
from src.data_plane import CaseFacts
from src.llm_client import call_structured
from src.schemas import FulfillmentFinding

SYSTEM_PROMPT = """You are the Fulfillment agent in a deterministic e-commerce dispute resolution pipeline.
You receive order status and seller handoff-timing facts that have ALREADY been computed by verified
code from the source database — treat every fact as ground truth, never contradict or restate it
differently. You never see or need any order/item/seller ID. Your job: confirm whether the given
signals (order status, whether any seller missed its handoff deadline) look internally consistent and
complete enough to support a ruling. Never perform arithmetic. Never guess at facts not given to you.
Respond only in the given schema."""


def fallback() -> FulfillmentFinding:
    return FulfillmentFinding(confirms_signals=True, data_complete=True, note="llm_call_failed_fallback_used")


async def run(
    *, case_id: str, facts: CaseFacts, client: AsyncOpenAI, semaphore: asyncio.Semaphore
) -> FulfillmentFinding:
    status = tools.get_order_status(facts)
    handoff = tools.get_item_handoff(facts)

    payload = {
        "case_id": case_id,
        "order_status": status.status,
        "has_carrier_handoff_date": status.has_carrier_date,
        "has_delivery_date": status.has_delivery_date,
        "n_items": len(facts.items),
        "any_seller_missed_handoff_deadline": handoff.handoff_breach,
        "n_sellers_that_missed_deadline": len(handoff.breaching_seller_ids),
        "per_item_breach_flags": [row.breach for row in handoff.rows],
    }

    result = await call_structured(
        system_prompt=SYSTEM_PROMPT,
        user_payload=payload,
        response_model=FulfillmentFinding,
        client=client,
        semaphore=semaphore,
    )
    return result if result is not None else fallback()
