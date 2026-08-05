import unittest
from src.agents.logistics import LogisticsAgent
from src.schemas import CaseContext, AgentFinding


class TestLogisticsAgent(unittest.TestCase):
    def setUp(self):
        self.agent = LogisticsAgent()

    def test_late_delivery_logistics_case(self):
        """Tests logistics evaluation for late delivery case (EC_009)."""
        ctx = CaseContext(
            case_id="EC_009",
            order_id="3aaee056441dcae251f360b1c71a7279",
            claim_family="late_delivery",
            order_id_verified=True
        )

        finding = self.agent.run(ctx)
        self.assertIsInstance(finding, AgentFinding)
        self.assertEqual(finding.agent, "logistics_agent")
        self.assertTrue(finding.signals.get("is_late"))
        self.assertGreater(finding.signals.get("days_late", 0), 0)

    def test_on_time_delivery_case(self):
        """Tests logistics evaluation for delivery within estimate (EC_002)."""
        ctx = CaseContext(
            case_id="EC_002",
            order_id="9673934335c09a87d0e3ecfca393c0bc",
            claim_family="late_delivery",
            order_id_verified=True
        )
        finding = self.agent.run(ctx)
        self.assertFalse(finding.signals.get("is_late"))
        self.assertEqual(finding.signals.get("days_late"), 0.0)


if __name__ == "__main__":
    unittest.main()
