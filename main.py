"""
Main entry point - Process all 50 dispute cases.

Usage:
  python main.py

Outputs:
  - output/EC_001.json ... EC_050.json  (50 case results)
  - logging/trace.jsonl                 (agent trace log)
  - logging/metadata.json              (model & runtime info)
"""

import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from core.data_loader import DataStore
from core.schemas import CaseInput
from core.llm_client import LLMClient, LLM_MODEL_NAME, LLM_PARAMETER_SIZE
from agents.coordinator import CoordinatorAgent


# ── Configuration ──
INPUT_DIR = "input"
OUTPUT_DIR = "output"
LOGGING_DIR = "logging"
DATA_DIR = "data"
TOTAL_CASES = 50


def load_case_input(case_id: str) -> CaseInput:
    """Load and parse a case input JSON file."""
    filepath = os.path.join(INPUT_DIR, f"{case_id}.json")
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return CaseInput(**data)


def save_case_output(case_id: str, output: dict):
    """Save case output JSON to the output directory."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    filepath = os.path.join(OUTPUT_DIR, f"{case_id}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"  -> Saved {filepath}")


def save_trace(trace_entries: list):
    """Save trace log as JSONL to logging directory."""
    os.makedirs(LOGGING_DIR, exist_ok=True)
    filepath = os.path.join(LOGGING_DIR, "trace.jsonl")
    with open(filepath, "w", encoding="utf-8") as f:
        for entry in trace_entries:
            f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    print(f"\n-> Saved trace log: {filepath} ({len(trace_entries)} entries)")


def save_metadata(llm_client: LLMClient, runtime_seconds: float):
    """Save metadata JSON with model and runtime info."""
    os.makedirs(LOGGING_DIR, exist_ok=True)
    metadata = {
        "model": LLM_MODEL_NAME,
        "parameter_size": LLM_PARAMETER_SIZE,
        "framework": "custom-python-agents",
        "runtime": f"python-{sys.version_info.major}.{sys.version_info.minor}",
        "provider": llm_client.provider or "deterministic",
        "total_cases": TOTAL_CASES,
        "runtime_seconds": round(runtime_seconds, 2),
    }
    filepath = os.path.join(LOGGING_DIR, "metadata.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
    print(f"-> Saved metadata: {filepath}")


def main():
    """Main execution: process all 50 cases."""
    print("=" * 60)
    print("  Multi-Agent E-commerce Dispute Resolution System")
    print("=" * 60)
    print()

    start_time = time.time()

    # ── Initialize components ──
    print("[Init] Loading data store...")
    data_store = DataStore(data_dir=DATA_DIR)

    print("[Init] Initializing LLM client...")
    llm_client = LLMClient()

    print("[Init] Creating coordinator agent...")
    coordinator = CoordinatorAgent(data_store, llm_client)

    # ── Process all cases ──
    results = {}
    errors = []

    for i in range(1, TOTAL_CASES + 1):
        case_id = f"EC_{i:03d}"

        try:
            # Load input
            case_input = load_case_input(case_id)

            # Process through multi-agent pipeline
            output = coordinator.process_case(case_input)

            # Save output
            save_case_output(case_id, output)
            results[case_id] = output["assessment"]["primary_issue"]

        except Exception as e:
            print(f"\n[ERROR] processing {case_id}: {e}")
            errors.append((case_id, str(e)))
            import traceback
            traceback.print_exc()

    # ── Save trace and metadata ──
    elapsed = time.time() - start_time

    save_trace(coordinator.get_all_traces())
    save_metadata(llm_client, elapsed)

    # ── Summary ──
    print("\n" + "=" * 60)
    print("  SUMMARY")
    print("=" * 60)
    print(f"  Total cases:  {TOTAL_CASES}")
    print(f"  Successful:   {len(results)}")
    print(f"  Errors:       {len(errors)}")
    print(f"  Runtime:      {elapsed:.1f}s")
    print()

    # Issue distribution
    from collections import Counter
    issue_counts = Counter(results.values())
    print("  Issue distribution:")
    for issue, count in issue_counts.most_common():
        print(f"    {issue}: {count}")

    if errors:
        print("\n  Errors:")
        for case_id, err in errors:
            print(f"    {case_id}: {err}")

    print("\n" + "=" * 60)
    print("  Done! Output files saved to output/")
    print("=" * 60)


if __name__ == "__main__":
    main()
