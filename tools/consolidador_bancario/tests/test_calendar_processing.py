from datetime import date
from pathlib import Path
import sys
import unittest

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from calendar_processing import (  # noqa: E402
    build_training_set_fast,
    calendar_engine,
    predict_featured_calendar_detailed_fast,
    train_featured_models_fast,
)


def operations() -> pd.DataFrame:
    rows = []
    days = pd.bdate_range("2026-01-02", "2026-05-29")
    for index, day in enumerate(days):
        if index % 3 == 0:
            rows.append(
                {
                    "cu": "C1",
                    "nombre_cliente": "Cliente 1",
                    "fecha_laboral": day,
                    "volumen_usd": 100_000 + index,
                    "tipo_ope": "Compra",
                    "producto": "Spot",
                }
            )
        if index % 5 == 0:
            rows.append(
                {
                    "cu": "C2",
                    "nombre_cliente": "Cliente 2",
                    "fecha_laboral": day,
                    "volumen_usd": 250_000 + index,
                    "tipo_ope": "Venta",
                    "producto": "Forward",
                }
            )
    return pd.DataFrame(rows)


class CalendarOptimizationTests(unittest.TestCase):
    def test_fast_training_features_match_original_engine(self):
        clean = operations()
        original = calendar_engine.build_training_set(clean)
        optimized = build_training_set_fast(clean)
        pd.testing.assert_frame_equal(
            optimized,
            original,
            check_exact=False,
            rtol=1e-14,
            atol=1e-14,
        )

    def test_fast_predictions_match_original_engine(self):
        clean = operations()
        original_model = calendar_engine.train_featured_models(clean)
        optimized_model = train_featured_models_fast(clean)
        original = calendar_engine.predict_featured_calendar_detailed(
            clean,
            original_model,
            date(2026, 6, 1),
            date(2026, 6, 5),
            recent_months=6,
        )
        optimized = predict_featured_calendar_detailed_fast(
            clean,
            optimized_model,
            date(2026, 6, 1),
            date(2026, 6, 5),
            recent_months=6,
        )
        pd.testing.assert_frame_equal(
            optimized,
            original,
            check_exact=False,
            rtol=1e-12,
            atol=1e-12,
        )


if __name__ == "__main__":
    unittest.main()
