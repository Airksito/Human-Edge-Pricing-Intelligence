import pandas as pd

from kyo.operations.application.payload import _build_all_quotes


def test_recent_feed_preserves_each_operated_pair_beyond_global_client_cap():
    rows = [
        {
            "cu": "A", "fecha_laboral": f"2026-08-{day:02d}", "producto": "Spot",
            "moneda": "USD/PEN", "tipo_ope": "Compra", "volumen_usd": 10_000,
            "spread": 10, "rof": 10,
        }
        for day in range(10, 15)
    ]
    rows.append({
        "cu": "A", "fecha_laboral": "2025-01-01", "producto": "Spot",
        "moneda": "EUR/USD", "tipo_ope": "Venta", "volumen_usd": 20_000,
        "spread": 0, "rof": 25,
    })

    quotes = _build_all_quotes(pd.DataFrame(rows), {"A": "Cliente A"}, per_client=2)

    assert any(quote["pair"] == "EUR/USD" for quote in quotes)
    eur = next(quote for quote in quotes if quote["pair"] == "EUR/USD")
    assert eur["rofPen"] == 25
    assert eur["spreadEconomic"] == 0
    assert eur["recordType"] == "operation"
    assert eur["status"] == "Aceptada"
    assert eur["accepted"] is True
