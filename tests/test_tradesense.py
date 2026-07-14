"""TradeSense scoring and HTTP contract after retiring external signals."""

from __future__ import annotations

import inspect
import unittest

from fastapi.testclient import TestClient

from kyo.bootstrap import app
from kyo.market.application.tradesense import build_tradesense


CLIENT = {
    "cu": "CU-TS-1",
    "name": "Cliente TradeSense",
    "product": "Spot",
    "scores": {"price": 80, "soph": 80, "rel": 50, "urg": 50},
    "stats": {
        "totalVolumeUSD": 9_000_000,
        "acceptanceRate": 80,
        "totalTransactions": 20,
    },
    "productMix": {"Forward": 5},
}


class TradeSenseTest(unittest.TestCase):
    def test_representative_base_scores_and_confidence_are_stable(self) -> None:
        result = build_tradesense(
            [CLIENT],
            operations=[{"cu": CLIENT["cu"]}],
            quotes=[{"cu": CLIENT["cu"], "status": "Rechazada"}],
            use_ai=False,
        )
        by_priority = {lead["priority"]: lead for lead in result["leads"]}

        self.assertEqual(69.0, by_priority["P1"]["score"])
        self.assertEqual(0.72, by_priority["P1"]["confidence"])
        self.assertEqual(80.0, by_priority["P2"]["score"])
        self.assertEqual(0.68, by_priority["P2"]["confidence"])
        self.assertTrue(all("marketPulseIds" not in lead for lead in result["leads"]))

    def test_domain_and_http_contract_reject_legacy_marketpulse_input(self) -> None:
        self.assertNotIn("marketpulse", inspect.signature(build_tradesense).parameters)

        client = TestClient(app)
        response = client.post(
            "/api/tradesense/refresh",
            json={"clients": [CLIENT], "operations": [], "quotes": [], "useAI": False},
        )
        self.assertEqual(200, response.status_code)
        self.assertTrue(response.json()["ok"])
        self.assertTrue(response.json()["leads"])

        legacy = client.post(
            "/api/tradesense/refresh",
            json={"clients": [CLIENT], "marketpulse": [], "useAI": False},
        )
        self.assertEqual(422, legacy.status_code)


if __name__ == "__main__":
    unittest.main()
