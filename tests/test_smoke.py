"""Pruebas rápidas de comportamiento preservado tras la migración."""

from __future__ import annotations

import unittest

from kyo.bootstrap import app
from kyo.market.application.tradesense import build_tradesense
from kyo.pricing.domain.service import calculate_acceptance_probability, generate_spread_scenarios


class SmokeTest(unittest.TestCase):
    def test_public_api_contract_is_registered(self) -> None:
        paths = set(app.openapi()["paths"])
        expected = {
            "/api/health",
            "/api/data/state",
            "/api/pricing/simulate",
            "/api/pricing/export",
            "/api/quotes",
            "/api/market/context",
            "/api/tradesense/refresh",
            "/api/reports/targets",
            "/api/featured",
            "/api/reports/context",
            "/api/reports/analyze",
            "/api/data/consolidate",
            "/api/featured/export-detailed",
        }
        self.assertTrue(expected <= paths, expected - paths)
        self.assertFalse(any(path.startswith("/api/marketpulse") for path in paths))

    def test_generative_ai_endpoints_are_retired(self) -> None:
        paths = set(app.openapi()["paths"])
        retired = {"/api/ai/notes-summary", "/api/local-ai/status",
                   "/api/local-ai/bootstrap", "/api/quotes/parse"}
        self.assertEqual(set(), retired & paths)

    def test_tradesense_uses_only_client_operations_and_quotes(self) -> None:
        result = build_tradesense(
            [{
                "cu": "CU1", "name": "Cliente Uno", "scores": {"price": 90},
                "stats": {"totalVolumeUSD": 30_000_000, "acceptanceRate": 45},
            }],
            operations=[{"cu": "CU1"}],
            quotes=[{"cu": "CU1", "status": "Rechazada"}],
        )
        self.assertTrue(result["leads"])
        self.assertTrue(all("marketPulseIds" not in lead for lead in result["leads"]))

    def test_pricing_domain_is_bounded_and_builds_all_scenarios(self) -> None:
        profile = {"median_spread": 20, "total_transactions": 12}
        offer = {"amount_usd": 100_000, "proposed_spread": 20, "product": "Spot"}
        probability = calculate_acceptance_probability(profile, offer)
        scenarios = generate_spread_scenarios(profile, offer)
        self.assertGreaterEqual(probability, 0.05)
        self.assertLessEqual(probability, 0.95)
        self.assertGreaterEqual(len(scenarios), 5)
        self.assertLessEqual(len(scenarios), 20)


if __name__ == "__main__":
    unittest.main()
