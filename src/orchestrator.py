"""CLI entry point — deterministic orchestrator (no LLM logic lives here).

    python3 -m src.orchestrator --input input/ --output output/ \\
        --trace logging/trace.jsonl --metadata logging/metadata.json \\
        --data data/ --concurrency 8 [--case EC_0NN ...] [--dry-run]

Fan-out: within a case, Fulfillment/Logistics/Finance run concurrently
(asyncio.gather); across cases, every case's pipeline runs concurrently
too — the real request-rate limiting is the single shared semaphore inside
llm_client.call_structured, not any gather-level bound.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import platform
from pathlib import Path

from src.a2a import TraceWriter, now_iso
from src.agents import adjudicator, finance, fulfillment, intake, logistics
from src.data_plane import CaseFacts, DataPlane
from src.llm_client import MODEL_NAME, MODEL_PARAM_CLAIM, get_client
from src.policy_engine import PolicyEngineError, Ruling, apply_policy_v1, build_policy_signals
from src.verifier import check as verify_check
from src.writer import build_output_doc

CONFIDENCE_FLOOR = 0.5
CONFIDENCE_CEIL = 0.98


def _conservative_fallback_ruling(facts: CaseFacts) -> Ruling:
    """Last-resort safety net if apply_policy_v1 raises (should never
    happen on the 50 official cases — verified separately). Never skip
    writing a file; mark it for manual review instead."""
    item_total = round(sum(i.price for i in facts.items), 2) if facts.items else 0.0
    freight_total = round(sum(i.freight_value for i in facts.items), 2) if facts.items else 0.0
    payment_total = round(sum(p.payment_value for p in facts.payments), 2) if facts.payments else 0.0
    return Ruling(
        primary_issue="unsupported_late_claim",
        case_status="no_action",
        cause_code="DELIVERY_WITHIN_ESTIMATE",
        responsible_party_type=None,
        responsible_party_ids=(),
        refund_brl=0.0,
        resolution_action="reject_late_refund",
        item_total_brl=float(item_total),
        freight_total_brl=float(freight_total),
        payment_total_brl=float(payment_total),
    )


async def run_case(
    *,
    case_id: str,
    case_input: dict,
    dataplane: DataPlane,
    client,
    semaphore: asyncio.Semaphore,
    trace: TraceWriter,
    dry_run: bool,
) -> tuple[dict, bool]:
    order_id = case_input["customer_request"]["claimed_order_id"]
    message = case_input["customer_request"]["message"]

    facts = dataplane.load_case_facts(order_id)
    trace.emit(case_id, "orchestrator", "data_plane", "load_case_facts", {"order_id": order_id, "order_exists": facts.order_exists})

    try:
        signals = build_policy_signals(facts)
        ruling = apply_policy_v1(signals)
        needs_review_from_policy = False
    except PolicyEngineError as e:
        trace.emit(case_id, "policy_engine", "orchestrator", "policy_engine_error", {"error": str(e)})
        ruling = _conservative_fallback_ruling(facts)
        needs_review_from_policy = True

    trace.emit(case_id, "policy_engine", "orchestrator", "ruling", {"primary_issue": ruling.primary_issue, "cause_code": ruling.cause_code})

    if dry_run:
        intake_result = intake.fallback(message)
    else:
        intake_result = await intake.run(
            case_id=case_id, message=message, order_id_verified=facts.order_exists, client=client, semaphore=semaphore
        )
    trace.emit(case_id, "intake_agent", "orchestrator", "finding", intake_result.model_dump())

    if dry_run:
        fulfillment_result = fulfillment.fallback()
        logistics_result = logistics.fallback()
        finance_result = finance.fallback()
    else:
        fulfillment_result, logistics_result, finance_result = await asyncio.gather(
            fulfillment.run(case_id=case_id, facts=facts, client=client, semaphore=semaphore),
            logistics.run(case_id=case_id, facts=facts, client=client, semaphore=semaphore),
            finance.run(case_id=case_id, facts=facts, client=client, semaphore=semaphore),
        )
    trace.emit(case_id, "fulfillment_agent", "adjudicator_agent", "finding", fulfillment_result.model_dump())
    trace.emit(case_id, "logistics_agent", "adjudicator_agent", "finding", logistics_result.model_dump())
    trace.emit(case_id, "finance_agent", "adjudicator_agent", "finding", finance_result.model_dump())

    all_data_complete = fulfillment_result.data_complete and logistics_result.data_complete and finance_result.data_complete

    if dry_run:
        adjudicator_result = adjudicator.fallback(all_data_complete)
    else:
        adjudicator_result = await adjudicator.run(
            case_id=case_id, fulfillment=fulfillment_result, logistics=logistics_result,
            finance=finance_result, ruling=ruling, client=client, semaphore=semaphore,
        )
    trace.emit(case_id, "adjudicator_agent", "verifier", "ruling", {"confidence": adjudicator_result.confidence, "has_conflict": adjudicator_result.has_conflict})

    doc = build_output_doc(case_id=case_id, facts=facts, ruling=ruling, confidence=adjudicator_result.confidence)
    verify_result = verify_check(doc, facts, dataplane)
    trace.emit(case_id, "verifier", "orchestrator", "verify_result", {"verdict": verify_result.verdict, "defects": [d.to_dict() for d in verify_result.defects]})

    needs_review = needs_review_from_policy

    if verify_result.verdict == "FAIL":
        defect_dicts = [d.to_dict() for d in verify_result.defects]
        trace.emit(case_id, "verifier", "adjudicator_agent", "defect_report", {"defects": defect_dicts})

        if dry_run:
            adjudicator_result2 = adjudicator.fallback(all_data_complete)
        else:
            adjudicator_result2 = await adjudicator.run(
                case_id=case_id, fulfillment=fulfillment_result, logistics=logistics_result,
                finance=finance_result, ruling=ruling, client=client, semaphore=semaphore,
                defects=defect_dicts,
            )
        doc = build_output_doc(case_id=case_id, facts=facts, ruling=ruling, confidence=adjudicator_result2.confidence)
        verify_result2 = verify_check(doc, facts, dataplane)
        trace.emit(case_id, "verifier", "orchestrator", "verify_result_retry", {"verdict": verify_result2.verdict, "defects": [d.to_dict() for d in verify_result2.defects]})

        if verify_result2.verdict == "FAIL":
            clamped_confidence = min(max(adjudicator_result2.confidence, CONFIDENCE_FLOOR), CONFIDENCE_CEIL)
            doc = build_output_doc(case_id=case_id, facts=facts, ruling=ruling, confidence=clamped_confidence)
            needs_review = True
            trace.emit(case_id, "orchestrator", "orchestrator", "needs_review", {"defects": [d.to_dict() for d in verify_result2.defects]})

    return doc, needs_review


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="EC dispute resolution multi-agent orchestrator")
    parser.add_argument("--input", default="input")
    parser.add_argument("--output", default="output")
    parser.add_argument("--trace", default="logging/trace.jsonl")
    parser.add_argument("--metadata", default="logging/metadata.json")
    parser.add_argument("--data", default="data")
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--case", action="append", default=None, help="repeatable; if given, only these case_ids run")
    parser.add_argument("--dry-run", action="store_true", help="skip all LLM calls; use deterministic fallback everywhere")
    return parser.parse_args()


async def main_async(args: argparse.Namespace) -> None:
    dataplane = DataPlane.load(args.data)
    input_dir = Path(args.input)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.case:
        case_ids = args.case
    else:
        case_ids = sorted(p.stem for p in input_dir.glob("EC_*.json"))

    semaphore = asyncio.Semaphore(args.concurrency)
    client = None if args.dry_run else get_client()
    trace = TraceWriter()
    started_at = now_iso()

    async def process(case_id: str):
        case_path = input_dir / f"{case_id}.json"
        case_input = json.loads(case_path.read_text())
        cid = case_input["case_id"]
        doc, needs_review = await run_case(
            case_id=cid, case_input=case_input, dataplane=dataplane, client=client,
            semaphore=semaphore, trace=trace, dry_run=args.dry_run,
        )
        return cid, doc, needs_review

    results = await asyncio.gather(*(process(cid) for cid in case_ids), return_exceptions=True)

    pass_count = 0
    needs_review_ids: list[str] = []
    error_ids: list[tuple[str, str]] = []

    for case_id, result in zip(case_ids, results):
        if isinstance(result, Exception):
            error_ids.append((case_id, repr(result)))
            trace.emit(case_id, "orchestrator", "orchestrator", "fatal_error", {"error": repr(result)})
            continue
        cid, doc, needs_review = result
        (output_dir / f"{cid}.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
        if needs_review:
            needs_review_ids.append(cid)
        else:
            pass_count += 1

    finished_at = now_iso()
    trace.flush(args.trace, set(case_ids))

    metadata = {
        "model": MODEL_NAME,
        "param_size_claim": MODEL_PARAM_CLAIM,
        "framework": "plain Python + openai SDK (chat.completions.parse, Structured Outputs), no agent framework",
        "runtime": {"python_version": platform.python_version(), "os": platform.platform()},
        "last_run": {
            "mode": "dry_run" if args.dry_run else ("single_case" if args.case else "full"),
            "case_ids": case_ids,
            "concurrency": args.concurrency,
            "started_at": started_at,
            "finished_at": finished_at,
        },
    }
    Path(args.metadata).parent.mkdir(parents=True, exist_ok=True)
    Path(args.metadata).write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n")

    print(f"{pass_count}/{len(case_ids)} PASS, {len(needs_review_ids)} NEEDS_REVIEW: {needs_review_ids}")
    if error_ids:
        print(f"{len(error_ids)} ERRORS: {error_ids}")


def main() -> None:
    args = parse_args()
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
