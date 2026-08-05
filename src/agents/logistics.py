"""Logistics agent — interprets delivered-vs-estimated timing facts.

Receives only pre-computed dates/booleans from tools.get_delivery_timeline
— dates are not ID-shaped, so no transcription-risk field is echoed back
into the graded output regardless.
"""
from __future__ import annotations

import asyncio

from openai import AsyncOpenAI

from src import tools
from src.data_plane import CaseFacts
from src.llm_client import call_structured
from src.schemas import LogisticsFinding

SYSTEM_PROMPT = """You are the Logistics agent in a deterministic e-commerce dispute resolution pipeline.
You receive delivery-timing facts that have ALREADY been computed by verified code from the source
database — treat every fact as ground truth, never contradict or restate it differently. Your job:
confirm whether the given lateness signal (delivered vs. estimated date) looks internally consistent
and whether the underlying data is complete enough (both dates present) to support a ruling. Never
perform arithmetic yourself, never re-derive the comparison. Respond only in the given schema."""


def fallback() -> LogisticsFinding:
    return LogisticsFinding(confirms_signals=True, data_complete=True, note="llm_call_failed_fallback_used")


async def run(
    *, case_id: str, facts: CaseFacts, client: AsyncOpenAI, semaphore: asyncio.Semaphore
) -> LogisticsFinding:
    delivery = tools.get_delivery_timeline(facts)

    payload = {
        "case_id": case_id,
        "delivered_at": delivery.delivered_at,
        "estimated_at": delivery.estimated_at,
        "data_available": delivery.data_available,
        "is_late": delivery.is_late,
        "days_late": delivery.days_late,
    }

    result = await call_structured(
        system_prompt=SYSTEM_PROMPT,
        user_payload=payload,
        response_model=LogisticsFinding,
        client=client,
        semaphore=semaphore,
    )
    return result if result is not None else fallback()
