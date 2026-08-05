import json
import unittest
import argparse
from pathlib import Path
from collections import Counter
from src.config import INPUT_DIR, OUTPUT_DIR, TRACE_FILE, METADATA_FILE
from src.orchestrator import Orchestrator
from src.writer import OutputWriter


def run_golden_check() -> None:
    """Runs automated acceptance tests on Golden Fixtures dataset."""
    print("Running Golden Fixtures Pipeline Verification...")
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromName("tests.test_golden")
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    if result.wasSuccessful():
        print("\nGolden Fixtures Verification PASSED successfully!")
    else:
        print("\nGolden Fixtures Verification FAILED!")


def run_pipeline(input_dir: Path = INPUT_DIR, limit: int = 0) -> None:
    print(f"Starting Multi-Agent Dispute Resolution Pipeline...")
    print(f"Input directory: {input_dir}")
    print(f"Output directory: {OUTPUT_DIR}")

    input_files = sorted(list(input_dir.glob("EC_*.json")))
    if limit > 0:
        input_files = input_files[:limit]

    if not input_files:
        print("No input files found!")
        return

    orchestrator = Orchestrator()
    # Clear trace file before fresh run to ensure trace log contains only latest run
    if TRACE_FILE.exists():
        TRACE_FILE.unlink()

    issue_distribution = Counter()
    processed_count = 0

    for file_path in input_files:
        with open(file_path, "r", encoding="utf-8") as f:
            input_case = json.load(f)

        case_output = orchestrator.process_case(input_case)
        primary_issue = case_output["assessment"]["primary_issue"]
        issue_distribution[primary_issue] += 1
        processed_count += 1
        print(f"Processed [{processed_count}/{len(input_files)}] {input_case['case_id']} -> {primary_issue}")

    OutputWriter.update_metadata(total_cases=processed_count)

    print("\n--- Pipeline Execution Summary ---")
    print(f"Total Cases Processed: {processed_count}")
    print("Primary Issue Distribution:")
    for issue, count in issue_distribution.items():
        print(f"  - {issue}: {count}")
    print(f"\nOutputs written to: {OUTPUT_DIR}")
    print(f"Trace log updated at: {TRACE_FILE}")
    print(f"Metadata file updated at: {METADATA_FILE}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Multi-Agent E-commerce Dispute Resolution CLI")
    parser.add_argument("--input", type=str, default=str(INPUT_DIR), help="Path to input JSON directory")
    parser.add_argument("--limit", type=int, default=0, help="Limit number of cases to process (0 for all)")
    parser.add_argument("--check-golden", action="store_true", help="Run Golden Fixtures verification test suite")
    args = parser.parse_args()

    if args.check_golden:
        run_golden_check()
    else:
        run_pipeline(input_dir=Path(args.input), limit=args.limit)
