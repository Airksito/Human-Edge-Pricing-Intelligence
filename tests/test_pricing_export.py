from io import BytesIO

from openpyxl import load_workbook

from kyo.pricing.application.export import build_pricing_workbook


def _find_value(sheet, label):
    for row in sheet.iter_rows():
        for cell in row:
            if cell.value == label:
                return sheet.cell(cell.row, cell.column + 1).value
    raise AssertionError(f"No se encontró {label!r}")


def test_pricing_export_is_one_sheet_and_contains_relevant_sections():
    body = build_pricing_workbook({
        "generatedAt": "2026-07-31T10:00:00",
        "generatedBy": "Trader Uno",
        "client": {
            "name": "Cliente Prueba", "cu": "0000123", "sector": "Industria",
            "pair": "USD/PEN", "scores": {"price": 80, "rel": 65},
            "stats": {
                "mainTrader": "Mesa FX", "totalTransactions": 24,
                "totalVolumeUSD": 5_000_000, "avgTicketUSD": 250_000,
                "acceptanceRate": 72, "medianAccepted": 12,
            },
            "activity": {"activeMonths12m": 8, "totalRevenue": 22_000},
        },
        "params": {
            "product": "Spot", "tipo": "Compra", "volumeUSD": 1_000_000,
            "spread": 14, "spot": 3.72, "impliedTc": 3.7252,
            "urgency": "Normal", "channel": "Mesa de dinero", "rof": 1_400,
        },
        "result": {
            "decision": "Negocia", "probability": 0.58, "confidence": 0.81,
            "benchmark": 12, "recommended": 13, "conservative": 10,
            "aggressive": 16, "expRevenue": 812, "maxRevenue": 1_400,
            "recRevenue": 900, "drivers": [{"label": "Historial", "val": -0.2}],
            "relationshipRisk": {"score": 35, "level": "Medio"},
            "counteroffer": {"prob": 0.55, "counter": 12, "concession": 2},
            "productRecommendation": {
                "title": "Oportunidad de cobertura con Forward",
                "message": "Evalúa ofrecer un Forward.",
                "compressionVsBenchmark": 0.12,
            },
        },
        "rangeTcs": {"conservative": 3.723, "recommended": 3.724, "aggressive": 3.726},
        "lastQuotes": [{"date": "2026-07-30", "product": "Spot", "spreadQuoted": 12, "status": "Aceptada"}],
        "notes": [{"date": "2026-07-29", "author": "Trader Uno", "type": "General", "text": "Prefiere cotizar temprano."}],
    })

    workbook = load_workbook(BytesIO(body), data_only=True)
    assert workbook.sheetnames == ["Cotizador"]
    sheet = workbook["Cotizador"]
    values = {cell.value for row in sheet.iter_rows() for cell in row if cell.value}
    assert {
        "1. Cliente", "2. Parámetros de la cotización",
        "3. Resultado y recomendación", "4. Rango recomendado",
        "5. Drivers de la recomendación", "6. Perfil e histórico del cliente",
        "7. Scores conductuales", "9. Últimas cotizaciones",
        "10. Notas del cliente",
    } <= values
    assert _find_value(sheet, "Cliente") == "Cliente Prueba"
    assert _find_value(sheet, "Spread propuesto (bps)") == 14
    assert _find_value(sheet, "Probabilidad de aceptación") == 0.58
    assert _find_value(sheet, "ROF recomendado (PEN)") == 900
    assert _find_value(sheet, "Oportunidad de producto") == "Oportunidad de cobertura con Forward"
