"""Finance agent — interprets payment reconciliation facts.

Explicitly told is_zero_item_order up front so it never treats the 8
zero-item `unavailable` orders (payment > 0, no item rows) as a mismatch.
"""
from __future__ import annotations

import asyncio

from openai import AsyncOpenAI

from src import tools
from src.data_plane import CaseFacts
from src.llm_client import call_structured
from src.schemas import FinanceFinding

SYSTEM_PROMPT = """You are the Finance agent in a deterministic e-commerce dispute resolution pipeline.
You receive payment-reconciliation facts that have ALREADY been computed by verified code from the
source database (all sums, rounding, and tolerance checks are done in code) — treat every fact as
ground truth, never recompute or contradict it. If is_zero_item_order is true, that is a KNOWN, VALID
pattern (order was marked unavailable before any item was recorded) — do NOT treat it as a mismatch or
data quality problem. Your job: confirm whether the given reconciliation signal looks internally
consistent and whether the data is complete enough to support a ruling. Never do arithmetic yourself.
Respond only in the given schema."""


def fallback() -> FinanceFinding:
    return FinanceFinding(confirms_signals=True, data_complete=True, note="llm_call_failed_fallback_used")


async def run(
    *, case_id: str, facts: CaseFacts, client: AsyncOpenAI, semaphore: asyncio.Semaphore
) -> FinanceFinding:
    recon = tools.get_payment_reconciliation(facts)

    payload = {
        "case_id": case_id,
        "n_items": recon.n_items,
        "n_payment_rows": recon.n_payment_rows,
        "item_total_brl": recon.item_total_brl,
        "freight_total_brl": recon.freight_total_brl,
        "payment_total_brl": recon.payment_total_brl,
        "is_zero_item_order": recon.is_zero_item_order,
        "reconciled": recon.reconciled,
    }

    result = await call_structured(
        system_prompt=SYSTEM_PROMPT,
        user_payload=payload,
        response_model=FinanceFinding,
        client=client,
        semaphore=semaphore,
    )
    return result if result is not None else fallback()
