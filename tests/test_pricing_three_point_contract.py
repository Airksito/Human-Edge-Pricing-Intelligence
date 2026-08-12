import unittest

from kyo.pricing.application.evaluation import frontend_result
from kyo.pricing.domain.service import recommend_from_scenarios


class PricingThreePointContractTest(unittest.TestCase):
    def setUp(self):
        self.scenarios = [
            {"spread": 3.0, "probability": 0.85, "expected_revenue": 2.55},
            {"spread": 6.0, "probability": 0.66, "expected_revenue": 3.96},
            {"spread": 9.0, "probability": 0.60, "expected_revenue": 5.40},
            {"spread": 18.0, "probability": 0.30, "expected_revenue": 5.40},
        ]

    def test_recommended_does_not_jump_to_a_low_acceptance_benchmark(self):
        recommendation = recommend_from_scenarios(
            {"min_spread": 1.0, "avg_spread": 18.0, "median_spread": 18.0},
            {"amount_usd": 1_000_000},
            18.0,
            self.scenarios,
        )

        self.assertEqual(recommendation["spread"], 6.0)
        self.assertGreaterEqual(recommendation["probability"], 0.66)

    def test_frontend_exposes_exactly_ordered_chargeable_points(self):
        result = frontend_result(
            {}, {}, {"amount_usd": 1_000_000, "proposed_spread": 6.0},
            0.66, self.scenarios[1], self.scenarios, 18.0, 0.66,
        )

        self.assertEqual(result["minimumChargeable"], 3.0)
        self.assertEqual(result["recommended"], 6.0)
        self.assertEqual(result["maximumChargeable"], 9.0)
        self.assertLessEqual(
            result["minimumChargeable"], result["recommended"],
        )
        self.assertLessEqual(result["recommended"], result["maximumChargeable"])
        self.assertEqual(result["pricingFloor"], result["minimumChargeable"])
        self.assertNotIn("defensibleFloor", result)


if __name__ == "__main__":
    unittest.main()
