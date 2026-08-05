import unittest
from src.agents.finance import FinanceAgent
from src.schemas import CaseContext, AgentFinding


class TestFinanceAgent(unittest.TestCase):
    def setUp(self):
        self.agent = FinanceAgent()

    def test_valid_split_payment_case(self):
        """Tests finance evaluation for valid split payment case (EC_004)."""
        ctx = CaseContext(
            case_id="EC_004",
            order_id="fd28a6dfe413804d0b89b7c9abf5b1f3",
            claim_family="duplicate_charge",
            order_id_verified=True
        )

        finding = self.agent.run(ctx)
        self.assertIsInstance(finding, AgentFinding)
        self.assertEqual(finding.agent, "finance_agent")
        self.assertGreaterEqual(finding.signals.get("n_rows", 0), 2)
        self.assertTrue(finding.signals.get("reconciled"))
        self.assertGreater(len(finding.evidence_ids), 0)

    def test_zero_item_order_case(self):
        """Tests finance evaluation for zero-item order (EC_005)."""
        ctx = CaseContext(
            case_id="EC_005",
            order_id="9a31fd9d697e9670777501f720773fd9",
            claim_family="order_not_completed",
            order_id_verified=True
        )
        finding = self.agent.run(ctx)
        self.assertEqual(finding.signals.get("n_items"), 0)
        self.assertEqual(finding.signals.get("item_total"), 0.0)
        self.assertEqual(finding.signals.get("freight_total"), 0.0)


if __name__ == "__main__":
    unittest.main()
