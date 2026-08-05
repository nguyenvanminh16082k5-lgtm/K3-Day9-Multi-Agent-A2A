import unittest
from src.agents.fulfillment import FulfillmentAgent
from src.schemas import CaseContext, AgentFinding


class TestFulfillmentAgent(unittest.TestCase):
    def setUp(self):
        self.agent = FulfillmentAgent()

    def test_seller_handoff_breach_case(self):
        """Tests fulfillment evaluation for order with seller handoff breach (EC_001)."""
        ctx = CaseContext(
            case_id="EC_001",
            order_id="e2a03ccf5ea816036608b2d8c3ab8e60",
            claim_family="late_delivery",
            order_id_verified=True
        )
        finding = self.agent.run(ctx)
        self.assertIsInstance(finding, AgentFinding)
        self.assertEqual(finding.agent, "fulfillment_agent")
        self.assertTrue(finding.signals.get("handoff_breach"))
        self.assertGreater(len(finding.signals.get("breaching_seller_ids", [])), 0)
        self.assertGreater(len(finding.evidence_ids), 0)

    def test_canceled_order_case(self):
        """Tests fulfillment evaluation for canceled order without items (EC_008)."""
        ctx = CaseContext(
            case_id="EC_008",
            order_id="2c0032906c603dcc21cd954828fa77d0",
            claim_family="order_not_completed",
            order_id_verified=True
        )
        finding = self.agent.run(ctx)
        self.assertEqual(finding.signals.get("status"), "canceled")


    def test_on_time_seller_case(self):
        """Tests fulfillment evaluation for order where seller delivered on time (EC_009)."""
        ctx = CaseContext(
            case_id="EC_009",
            order_id="c0e86b06e408ec202a0a2df33ffc2b3e",
            claim_family="late_delivery",
            order_id_verified=True
        )
        finding = self.agent.run(ctx)
        self.assertFalse(finding.signals.get("handoff_breach"))


if __name__ == "__main__":
    unittest.main()
