import unittest
from src.agents.intake import IntakeAgent
from src.schemas import CaseContext


class TestIntakeAgent(unittest.TestCase):
    def setUp(self):
        self.agent = IntakeAgent()

    def test_late_delivery_claim(self):
        """Tests NLU intent classification for late delivery complaint."""
        input_case = {
            "case_id": "EC_001",
            "customer_request": {
                "language": "vi",
                "message": "Tôi cho rằng đơn hàng được giao trễ. Hãy kiểm tra nguyên nhân và quyền lợi phù hợp.",
                "claimed_order_id": "e2a03ccf5ea816036608b2d8c3ab8e60"
            }
        }
        ctx = self.agent.run(input_case)
        self.assertIsInstance(ctx, CaseContext)
        self.assertEqual(ctx.case_id, "EC_001")
        self.assertEqual(ctx.order_id, "e2a03ccf5ea816036608b2d8c3ab8e60")
        self.assertEqual(ctx.claim_family, "late_delivery")
        self.assertTrue(ctx.order_id_verified)

    def test_order_not_completed_claim(self):
        """Tests NLU intent classification for unavailable / canceled order complaint."""
        input_case = {
            "case_id": "EC_005",
            "customer_request": {
                "language": "vi",
                "message": "Đơn hàng của tôi không thể hoàn thành và bị không sẵn có.",
                "claimed_order_id": "9a31fd9d697e9670777501f720773fd9"
            }
        }
        ctx = self.agent.run(input_case)
        self.assertEqual(ctx.claim_family, "order_not_completed")
        self.assertTrue(ctx.order_id_verified)


    def test_unverified_order_id(self):
        """Tests unverified order_id handling when order_id does not exist in CSV."""
        input_case = {
            "case_id": "EC_999",
            "customer_request": {
                "language": "vi",
                "message": "Đơn hàng của tôi bị trễ.",
                "claimed_order_id": "non_existent_order_id_12345"
            }
        }
        ctx = self.agent.run(input_case)
        self.assertFalse(ctx.order_id_verified)


if __name__ == "__main__":
    unittest.main()
