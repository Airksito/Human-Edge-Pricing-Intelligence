from datetime import date

import pandas as pd

from kyo.clients.domain.activity import build_client_activity


def test_activity_exposes_spread_statistics_per_spot_pair():
    clean = pd.DataFrame([
        {"cu": "A", "fecha_laboral": "2026-06-10", "producto": "Spot", "moneda": "USD/PEN", "tipo_ope": "Compra", "volumen_usd": 100_000, "spread": 20, "rof": 200},
        {"cu": "A", "fecha_laboral": "2026-07-10", "producto": "Spot", "moneda": "EUR/USD", "tipo_ope": "Venta", "volumen_usd": 200_000, "spread": 8, "rof": 160},
        {"cu": "A", "fecha_laboral": "2026-08-10", "producto": "Spot", "moneda": "EUR/USD", "tipo_ope": "Venta", "volumen_usd": 300_000, "spread": 12, "rof": 360},
    ])

    activity = build_client_activity(clean, today=date(2026, 8, 13))["A"]

    assert activity["spreadAvg"]["bps"] == 20
    assert activity["spreadsByPair"]["USD/PEN"]["spreadAvg"]["bps"] == 20
    eur = activity["spreadsByPair"]["EUR/USD"]
    assert eur["spreadMin"]["bps"] == 8
    assert eur["spreadAvg"]["bps"] == 10
    assert eur["spreadMax"]["bps"] == 12
    assert eur["spreadAvg3m"]["bps"] == 10
    assert eur["operations"] == 2
    assert eur["totalOps"] == 2
    assert eur["volumeUsd"] == 500_000
    assert eur["totalRofPen"] == 520
    assert eur["compraOps"] == 0
    assert eur["ventaOps"] == 2
    by_month = {row["month"]: row for row in eur["annualMonthly"]}
    assert by_month["2026-07"]["volumeUsd"] == 200_000
    assert by_month["2026-08"]["rofPen"] == 360
    assert by_month["2026-08"]["spreadAvgBps"] == 12


def test_non_spot_fx_products_do_not_contaminate_pair_spread_history():
    clean = pd.DataFrame([
        {"cu": "A", "fecha_laboral": "2026-08-10", "producto": "Spot", "moneda": "EUR/USD", "tipo_ope": "Venta", "volumen_usd": 100_000, "spread": 10, "rof": 100},
        {"cu": "A", "fecha_laboral": "2026-08-11", "producto": "Forward", "moneda": "EUR/USD", "tipo_ope": "Venta", "volumen_usd": 100_000, "spread": 70, "rof": 700},
    ])

    eur = build_client_activity(clean, today=date(2026, 8, 13))["A"]["spreadsByPair"]["EUR/USD"]

    assert eur["spreadAvg"]["bps"] == 10
    assert eur["operations"] == 1


def test_annual_monthly_contains_solarized_rof_by_month():
    clean = pd.DataFrame([
        {"cu": "A", "fecha_laboral": "2025-08-10", "producto": "Spot", "moneda": "USD/PEN", "tipo_ope": "Compra", "volumen_usd": 100_000, "spread": 20, "rof": 250},
        {"cu": "A", "fecha_laboral": "2026-08-10", "producto": "Spot", "moneda": "USD/PEN", "tipo_ope": "Compra", "volumen_usd": 200_000, "spread": 10, "rof": 375},
    ])

    activity = build_client_activity(clean, today=date(2026, 8, 13))["A"]
    by_month = {row["month"]: row for row in activity["annualMonthly"]}

    assert by_month["2025-08"]["rofPen"] == 250
    assert by_month["2026-08"]["rofPen"] == 375
    assert by_month["2026-07"]["rofPen"] == 0


def test_pair_keeps_operated_volume_when_row_is_not_eligible_for_pricing():
    clean = pd.DataFrame([
        {"cu": 123, "fecha_laboral": "2026-08-10", "producto": "Spot", "moneda": "EUR/USD", "tipo_ope": "Compra", "volumen_usd": 100_000, "volumen_div": 90_000, "spread": 15, "rof": 150, "eligible_divisa_spread": False},
    ])

    eur = build_client_activity(clean, today=date(2026, 8, 13))["123"]["spreadsByPair"]["EUR/USD"]

    assert eur["totalOps"] == 1
    assert eur["volumeUsd"] == 100_000
    assert eur["volumeDiv"] == 90_000
    assert eur["totalRofPen"] == 150
    assert eur["operations"] == 0
    assert eur["spreadAvg"]["bps"] is None
