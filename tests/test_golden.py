import json
import unittest
from pathlib import Path
from src.orchestrator import Orchestrator
from src.verifier import Verifier
from src.config import BASE_DIR


class TestGoldenFixturesAndPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.orchestrator = Orchestrator()
        cls.verifier = Verifier()
        cls.golden_path = BASE_DIR / "tests" / "golden.json"

    def test_golden_fixtures_execution(self):
        """Tests that all 10 Golden Fixture cases run end-to-end and pass Verification."""
        self.assertTrue(self.golden_path.exists())
        with open(self.golden_path, "r", encoding="utf-8") as f:
            golden_cases = json.load(f)

        self.assertEqual(len(golden_cases), 10)

        for case in golden_cases:
            case_id = case["case_id"]
            output = self.orchestrator.process_case(case, save_output=False)
            
            # Verify Output Schema & Rules via Verifier
            report = self.verifier.verify(output)
            self.assertEqual(
                report.verdict, "PASS",
                f"Case {case_id} failed verification: {[d.model_dump() for d in report.defects]}"
            )
            self.assertEqual(output["case_id"], case_id)
            self.assertIn("assessment", output)
            self.assertIn("primary_issue", output["assessment"])
            self.assertIn("case_status", output["assessment"])


if __name__ == "__main__":
    unittest.main()
