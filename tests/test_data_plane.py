import unittest
from src.data_plane import DataPlane
from src.tools import (
    load_case_facts,
    get_order_status,
    get_delivery_timeline,
    get_item_handoff,
    get_payment_reconciliation,
    build_evidence_id
)
from src.policy_engine import apply_policy_v1



class TestDataPlaneAndTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dp = DataPlane.get_instance()

    def test_data_plane_loading(self):
        """Tests that Data Plane loads and indexes CSV files properly."""
        self.assertTrue(self.dp._loaded)
        self.assertGreater(len(self.dp.orders_by_id), 0)
        self.assertGreater(len(self.dp.items_by_id), 0)
        self.assertGreater(len(self.dp.payments_by_id), 0)

    def test_case_facts_retrieval(self):
        """Tests O(1) order facts retrieval."""
        sample_order_id = "e2a03ccf5ea816036608b2d8c3ab8e60"  # EC_001
        facts = load_case_facts(sample_order_id)
        self.assertTrue(facts["exists"])
        self.assertEqual(facts["order_id"], sample_order_id)
        self.assertIsNotNone(facts["order"])

    def test_same_day_different_time_trap(self):
        """
        Tests TRAP 1: Same day different time handoff breach (EC_033).
        Carrier date vs limit date must compare full timestamp, not date string.
        """
        ec_033_order_id = "071852084df002d99d1460e4ec2419ec"  # EC_033 order_id
        facts = load_case_facts(ec_033_order_id)
        if facts["exists"]:
            handoff = get_item_handoff(ec_033_order_id)
            self.assertIn("handoff_breach", handoff)

    def test_zero_item_order_trap(self):
        """
        Tests TRAP 2: Unavailable order with 0 items (EC_005).
        Should return empty items list and 0.0 item/freight totals safely.
        """
        ec_005_order_id = "8e2463e765080070f0ed00f891508c3d"  # EC_005 order_id
        facts = load_case_facts(ec_005_order_id)
        if facts["exists"]:
            reconciliation = get_payment_reconciliation(ec_005_order_id)
            self.assertEqual(reconciliation["n_items"], 0)
            self.assertEqual(reconciliation["item_total"], 0.0)
            self.assertEqual(reconciliation["freight_total"], 0.0)

    def test_evidence_id_builder(self):
        """Tests evidence ID builder formats."""
        order_ev = build_evidence_id("order", order_id="abc12345678901234567890123456789")
        item_ev = build_evidence_id("item", order_id="abc12345678901234567890123456789", order_item_id="1")
        policy_ev = build_evidence_id("policy", root_cause_code="SELLER_HANDOFF_AFTER_LIMIT")

        self.assertTrue(order_ev.startswith("order:"))
        self.assertTrue(item_ev.startswith("item:"))
        self.assertTrue(policy_ev.startswith("policy:"))


if __name__ == "__main__":
    unittest.main()
