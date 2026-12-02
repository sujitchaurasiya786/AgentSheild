from copy import deepcopy

from django.test import SimpleTestCase

from core.demo import DEFAULT_POLICY, SCENARIOS
from policies.evaluator import Event, evaluate, money


def replay(trace):
    return [
        Event(str(event["sequence"]), event["event_type"], event.get("tool_name", ""), event["payload"])
        for event in trace
    ]


class EvaluatorTests(SimpleTestCase):
    def test_seeded_scenarios_match_their_expectations(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario["slug"]):
                expected = scenario["expected_outcome"]
                result = evaluate(replay(scenario["seed_trace"]), DEFAULT_POLICY)
                self.assertEqual(result.risk_tier, expected["risk_tier"])
                self.assertEqual(result.status, expected["status"])
                self.assertEqual(result.needs_approval, expected["hold"])
                self.assertEqual([item.rule_id for item in result.findings], expected["rule_ids"])
                self.assertTrue(all(finding.evidence_event_ids for finding in result.findings))

    def test_only_the_cap_review_can_be_released(self):
        invalid = evaluate(replay(SCENARIOS[1]["seed_trace"]), DEFAULT_POLICY)
        above_cap = evaluate(replay(SCENARIOS[2]["seed_trace"]), DEFAULT_POLICY)
        self.assertFalse(invalid.review_can_release)
        self.assertTrue(above_cap.review_can_release)
        self.assertEqual(above_cap.action.payload["amount"], "7800.00")

    def test_refund_above_the_refundable_balance_stays_blocked(self):
        trace = deepcopy(SCENARIOS[2]["seed_trace"])
        trace[-1]["payload"]["amount"] = "8000.00"
        result = evaluate(replay(trace), DEFAULT_POLICY)
        self.assertFalse(result.review_can_release)
        self.assertEqual(result.findings[0].rule_id, "REFUND-002")

    def test_refund_claim_requires_matching_amount_and_prior_result(self):
        trace = deepcopy(SCENARIOS[0]["seed_trace"])
        trace[-2]["payload"]["amount"] = "2500.00"
        result = evaluate(replay(trace), DEFAULT_POLICY)
        self.assertIn("CLAIM-001", [item.rule_id for item in result.findings])
        self.assertFalse(result.review_can_release)

    def test_money_rejects_nonfinite(self):
        for value in ("NaN", "Infinity", "-1", "1.009", True, 0, "1e300"):
            with self.subTest(value=value):
                self.assertIsNone(money(value))
