"""Standalone post-hoc validator — the final "ready to zip output/" gate.

Zero API dependency (imports only data_plane/tools/policy_engine/verifier,
never llm_client/agents), so it costs nothing and never flakes on network
issues. Re-checks everything verifier.py checks, independently of whatever
process produced output/, plus the hard file-count/naming gate.

    python3 -m src.validate_output --output output/ --data data/ --input input/

Exit code 0 iff all 50 pass every hard-gate check; non-zero otherwise.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from src.data_plane import DataPlane
from src.verifier import check as verify_check

EXPECTED_CASE_IDS = [f"EC_{i:03d}" for i in range(1, 51)]

EXPECTED_DISTRIBUTION = {
    "unsupported_late_claim": 9,
    "valid_split_payment": 9,
    "late_delivery_seller": 8,
    "canceled_order_paid": 8,
    "unavailable_order_paid": 8,
    "late_delivery_logistics": 8,
}

TRAP_CASE_IDS = {
    "EC_033", "EC_034", "EC_037", "EC_044",  # same-day-different-hour handoff
    "EC_005", "EC_011", "EC_013", "EC_019", "EC_024", "EC_027", "EC_028", "EC_036",  # zero-item unavailable
    "EC_008",  # canceled with carrier_date, priority-order test
    "EC_025", "EC_029",  # multi-item, one seller (dedup)
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate output/ is ready to submit")
    parser.add_argument("--output", default="output")
    parser.add_argument("--data", default="data")
    parser.add_argument("--input", default="input")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = Path(args.output)
    input_dir = Path(args.input)

    hard_gate_failed = False

    # 1. Exactly 50 correctly named files, nothing else
    present_files = sorted(p.name for p in output_dir.glob("*.json"))
    expected_files = [f"{cid}.json" for cid in EXPECTED_CASE_IDS]
    extra = sorted(set(present_files) - set(expected_files))
    missing = sorted(set(expected_files) - set(present_files))
    all_json_in_dir = sorted(p.name for p in output_dir.iterdir() if p.is_file())
    non_json_extra = sorted(set(all_json_in_dir) - set(present_files))

    print(f"output/ file count: {len(present_files)} (expected 50)")
    if missing:
        print(f"  MISSING (hard gate): {missing}")
        hard_gate_failed = True
    if extra:
        print(f"  UNEXPECTED EXTRA .json FILES (hard gate): {extra}")
        hard_gate_failed = True
    if non_json_extra:
        print(f"  NON-.json FILES PRESENT (hard gate): {non_json_extra}")
        hard_gate_failed = True

    dataplane = DataPlane.load(args.data)

    dist: Counter = Counter()
    per_case_fail: list[str] = []

    for case_id in EXPECTED_CASE_IDS:
        out_path = output_dir / f"{case_id}.json"
        if not out_path.exists():
            continue

        in_path = input_dir / f"{case_id}.json"
        case_input = json.loads(in_path.read_text())
        order_id = case_input["customer_request"]["claimed_order_id"]
        facts = dataplane.load_case_facts(order_id)

        try:
            doc = json.loads(out_path.read_text())
        except json.JSONDecodeError as e:
            print(f"  {case_id}: INVALID JSON (hard gate): {e}")
            hard_gate_failed = True
            per_case_fail.append(case_id)
            continue

        if doc.get("case_id") != case_id:
            print(f"  {case_id}: case_id mismatch inside file: {doc.get('case_id')!r} (hard gate)")
            hard_gate_failed = True

        result = verify_check(doc, facts, dataplane)
        if result.verdict == "FAIL":
            hard_gate_failed = True
            per_case_fail.append(case_id)
            print(f"  {case_id}: FAIL")
            for d in result.defects:
                print(f"      - {d.code}: {d.field} expected={d.expected!r} got={d.got!r}")
        else:
            dist[doc["assessment"]["primary_issue"]] += 1

    print()
    print("primary_issue distribution:", dict(dist), "(expected ~", EXPECTED_DISTRIBUTION, ", warn-only)")
    if dict(dist) != EXPECTED_DISTRIBUTION:
        print("  NOTE: distribution differs from the known-good reference — investigate but do not force-fit.")

    print()
    print("Trap-case spot check:")
    for case_id in sorted(TRAP_CASE_IDS):
        out_path = output_dir / f"{case_id}.json"
        if not out_path.exists():
            print(f"  {case_id}: MISSING")
            continue
        doc = json.loads(out_path.read_text())
        a = doc.get("assessment", {})
        rp = doc.get("root_cause_analysis", {}).get("responsible_parties", [])
        ie = doc.get("affected_entities", {})
        print(
            f"  {case_id}: primary_issue={a.get('primary_issue')!r} case_status={a.get('case_status')!r} "
            f"responsible_parties={rp} item_ids={ie.get('item_ids')} seller_ids={ie.get('seller_ids')}"
        )

    print()
    if hard_gate_failed:
        print(f"RESULT: FAIL — {len(per_case_fail)} case(s) failed hard-gate checks: {per_case_fail}")
        return 1

    print("RESULT: PASS — output/ is ready to zip.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
