from __future__ import annotations

import unittest

import pandas as pd

from kyo.operations.presentation.api import _attach_forward_opportunities
from kyo.pricing.application.benchmark import build_benchmark_index
from kyo.shared.application.state import app_state


class ForwardOpportunityStateTest(unittest.TestCase):
    def test_state_attaches_forward_opportunity_using_typical_ticket(self):
        reference = pd.Timestamp("2026-06-30")
        rows = [
            {
                "cu": "A",
                "moneda": "USD/PEN",
                "spread": 26.0 - index * 0.7,
                "volumen_usd": 100_000,
                "fecha_laboral": reference - pd.Timedelta(days=round((9.0 - index * 0.38) * 30.4)),
            }
            for index in range(24)
        ]
        previous = app_state.benchmark_index
        try:
            app_state.benchmark_index = build_benchmark_index(pd.DataFrame(rows))
            payload = {
                "clients": [{
                    "cu": "A",
                    "product": "Spot",
                    "stats": {"avgTicketUSD": 100_000, "mainProduct": "Spot"},
                }]
            }

            _attach_forward_opportunities(payload)

            opportunity = payload["clients"][0]["forwardOpportunity"]
            self.assertEqual("Forward", opportunity["product"])
            self.assertEqual("switch", opportunity["action"])
            self.assertGreaterEqual(opportunity["compressionBpsPerMonth"], 1.0)
        finally:
            app_state.benchmark_index = previous


if __name__ == "__main__":
    unittest.main()
