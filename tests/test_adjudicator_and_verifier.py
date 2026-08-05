import unittest
from src.agents.adjudicator import AdjudicatorAgent
from src.verifier import Verifier
from src.schemas import CaseContext, AgentFinding, Ruling, DefectReport


class TestAdjudicatorAndVerifier(unittest.TestCase):
    def setUp(self):
        self.adjudicator = AdjudicatorAgent()
        self.verifier = Verifier()

    def test_adjudicator_ruling(self):
        """Tests Adjudicator Agent ruling creation from case context and domain findings."""
        ctx = CaseContext(
            case_id="EC_001",
            order_id="e2a03ccf5ea816036608b2d8c3ab8e60",
            claim_family="late_delivery",
            order_id_verified=True
        )
        dummy_findings = [
            AgentFinding(agent="fulfillment_agent", signals={"handoff_breach": True}, evidence_ids=["order:e2a03ccf5ea816036608b2d8c3ab8e60"]),
            AgentFinding(agent="logistics_agent", signals={"is_late": True, "days_late": 3.5}, evidence_ids=["order:e2a03ccf5ea816036608b2d8c3ab8e60"]),
            AgentFinding(agent="finance_agent", signals={"reconciled": True}, evidence_ids=["payment:e2a03ccf5ea816036608b2d8c3ab8e60:1"])
        ]
        ruling = self.adjudicator.run(ctx, dummy_findings)
        self.assertIsInstance(ruling, Ruling)
        self.assertEqual(ruling.case_id, "EC_001")
        self.assertGreater(ruling.confidence, 0.0)

    def test_verifier_pass(self):
        """Tests Verifier PASS verdict on valid ruling dictionary."""
        valid_ruling = {
            "case_id": "EC_001",
            "assessment": {
                "primary_issue": "late_delivery_seller",
                "case_status": "action_required",
                "confidence": 0.95
            },
            "affected_entities": {
                "order_ids": ["e2a03ccf5ea816036608b2d8c3ab8e60"],
                "item_ids": ["e2a03ccf5ea816036608b2d8c3ab8e60:1"],
                "seller_ids": ["f7496d659ca9fdaf323c0aae84176632"],
                "payment_ids": ["e2a03ccf5ea816036608b2d8c3ab8e60:1"]
            },
            "root_cause_analysis": {
                "ranked_causes": [{"cause_code": "SELLER_HANDOFF_AFTER_LIMIT", "rank": 1}],
                "responsible_parties": [{"party_type": "seller", "party_id": "f7496d659ca9fdaf323c0aae84176632"}]
            },
            "evidence_ids": [
                "order:e2a03ccf5ea816036608b2d8c3ab8e60",
                "item:e2a03ccf5ea816036608b2d8c3ab8e60:1",
                "payment:e2a03ccf5ea816036608b2d8c3ab8e60:1",
                "seller:f7496d659ca9fdaf323c0aae84176632",
                "policy:SELLER_HANDOFF_AFTER_LIMIT"
            ],
            "financial_resolution": {
                "currency": "BRL",
                "item_total_brl": 119.9,
                "freight_total_brl": 12.04,
                "payment_total_brl": 131.94,
                "recommended_refund_brl": 12.04
            },

            "resolution_actions": ["refund_freight"]
        }
        report = self.verifier.verify(valid_ruling)
        self.assertEqual(report.verdict, "PASS")
        self.assertEqual(len(report.defects), 0)

    def test_verifier_fail_invalid_evidence(self):
        """Tests Verifier FAIL verdict when an invalid evidence ID format is present."""
        invalid_ruling = {
            "case_id": "EC_001",
            "assessment": {
                "primary_issue": "late_delivery_seller",
                "case_status": "action_required",
                "confidence": 0.95
            },
            "affected_entities": {
                "order_ids": ["e2a03ccf5ea816036608b2d8c3ab8e60"],
                "item_ids": [],
                "seller_ids": [],
                "payment_ids": []
            },
            "root_cause_analysis": {
                "ranked_causes": [{"cause_code": "SELLER_HANDOFF_AFTER_LIMIT", "rank": 1}],
                "responsible_parties": [{"party_type": "seller", "party_id": "f7496d659ca9fdaf323c0aae84176632"}]
            },
            "evidence_ids": [
                "invalid_evidence_id_format_123"  # Malformed evidence ID
            ],
            "financial_resolution": {
                "currency": "BRL",
                "item_total_brl": 100.0,
                "freight_total_brl": 15.0,
                "payment_total_brl": 115.0,
                "recommended_refund_brl": 15.0
            },
            "resolution_actions": ["refund_freight"]
        }
        report = self.verifier.verify(invalid_ruling)
        self.assertEqual(report.verdict, "FAIL")
        self.assertGreater(len(report.defects), 0)


if __name__ == "__main__":
    unittest.main()
