"""Pruebas rápidas de comportamiento preservado tras la migración."""

from __future__ import annotations

import unittest

from kyo.bootstrap import app
from kyo.pricing.domain.service import calculate_acceptance_probability, generate_spread_scenarios


class SmokeTest(unittest.TestCase):
    def test_public_api_contract_is_registered(self) -> None:
        paths = set(app.openapi()["paths"])
        expected = {
            "/api/health",
            "/api/data/state",
            "/api/pricing/simulate",
            "/api/quotes",
            "/api/market/context",
            "/api/marketpulse/insights",
            "/api/featured",
            "/api/reports/context",
            "/api/reports/analyze",
        }
        self.assertTrue(expected <= paths, expected - paths)

    def test_pricing_domain_is_bounded_and_builds_all_scenarios(self) -> None:
        profile = {"median_spread": 20, "total_transactions": 12}
        offer = {"amount_usd": 100_000, "proposed_spread": 20, "product": "Spot"}
        probability = calculate_acceptance_probability(profile, offer)
        scenarios = generate_spread_scenarios(profile, offer)
        self.assertGreaterEqual(probability, 0.05)
        self.assertLessEqual(probability, 0.95)
        self.assertEqual(14, len(scenarios))


if __name__ == "__main__":
    unittest.main()
