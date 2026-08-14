"""Excel de una sola hoja con el estado visible del Cotizador."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


_DARK = "173D34"
_GREEN = "05BE50"
_PALE = "EEF3F0"
_BLUE = "EAF2FF"
_WHITE = "FFFFFF"
_INK = "0E1726"
_MUTED = "52616B"
_BORDER = Border(**{
    side: Side(style="thin", color="D9E2DC")
    for side in ("left", "right", "top", "bottom")
})


def _value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Sí" if value else "No"
    if isinstance(value, (dict, list, tuple)):
        return str(value)
    return value


def _at(node: dict, *path: str, default: Any = "") -> Any:
    current: Any = node
    for key in path:
        if not isinstance(current, dict):
            return default
        current = current.get(key)
    return default if current is None else current


def _bps(node: Any) -> Any:
    return node.get("bps", "") if isinstance(node, dict) else node


# La etiqueta `modelo_rf` desapareció: el RandomForest nunca fijó el precio, el
# número salía de una mediana plana por cliente. Nombrar bien el escalón evita
# que la mesa atribuya a un modelo lo que es historia del propio cliente.
_BENCHMARK_SOURCE_LABELS = {
    "cliente_ajustado": "Cliente · ajustado por ticket",
    "cliente_pool": "Cliente · elasticidad típica",
    "cliente_mediana": "Cliente · mediana histórica",
    "cartera": "Cartera",
    "fallback_default": "Genérico (sin datos)",
}


def _benchmark_source_label(source: Any) -> Any:
    return _BENCHMARK_SOURCE_LABELS.get(str(source or ""), source or "")


def _trend_label(trend: Any) -> str:
    if not isinstance(trend, dict):
        return ""
    direction = str(trend.get("direction") or "")
    return "" if direction == "sin_datos" else direction


def build_pricing_workbook(payload: dict) -> bytes:
    """Construye una hoja ``Cotizador`` con inputs, resultado y sustento."""
    client = payload.get("client") or {}
    params = payload.get("params") or {}
    result = payload.get("result") or {}
    stats = client.get("stats") or {}
    scores = client.get("scores") or {}
    activity = client.get("activity") or {}
    vol = result.get("vol") or payload.get("market") or {}
    forecast = vol.get("forecast") or {}

    wb = Workbook()
    ws = wb.active
    ws.title = "Cotizador"
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A4"
    widths = [27, 22, 3, 27, 22, 3, 27, 22]
    for idx, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(idx)].width = width

    ws.merge_cells("A1:H1")
    ws["A1"] = f"Cotizador — {client.get('name') or client.get('cu') or 'Cliente'}"
    ws["A1"].fill = PatternFill("solid", fgColor=_GREEN)
    ws["A1"].font = Font(color=_INK, bold=True, size=16)
    ws["A1"].alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 30
    ws.merge_cells("A2:H2")
    generated = payload.get("generatedAt") or datetime.now().isoformat(timespec="minutes")
    generated_by = payload.get("generatedBy") or ""
    ws["A2"] = f"Generado: {generated}" + (f" · {generated_by}" if generated_by else "")
    ws["A2"].font = Font(color=_MUTED, italic=True, size=10)

    row = 4

    def section(title: str) -> None:
        nonlocal row
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
        cell = ws.cell(row=row, column=1, value=title)
        cell.fill = PatternFill("solid", fgColor=_DARK)
        cell.font = Font(color=_WHITE, bold=True, size=11)
        cell.alignment = Alignment(vertical="center")
        ws.row_dimensions[row].height = 22
        row += 1

    def pairs(items: list[tuple[str, Any, str | None]]) -> None:
        nonlocal row
        slots = ((1, 2), (4, 5), (7, 8))
        for offset in range(0, len(items), 3):
            for (label, value, number_format), (label_col, value_col) in zip(
                items[offset:offset + 3], slots
            ):
                lc = ws.cell(row=row, column=label_col, value=label)
                lc.fill = PatternFill("solid", fgColor=_PALE)
                lc.font = Font(color=_MUTED, bold=True, size=9)
                lc.border = _BORDER
                vc = ws.cell(row=row, column=value_col, value=_value(value))
                vc.border = _BORDER
                vc.alignment = Alignment(vertical="top", wrap_text=True)
                if number_format and value not in (None, ""):
                    vc.number_format = number_format
            row += 1
        row += 1

    def table(headers: list[str], rows: list[list[Any]], formats: dict[int, str] | None = None) -> None:
        nonlocal row
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.fill = PatternFill("solid", fgColor=_BLUE)
            cell.font = Font(color=_INK, bold=True, size=9)
            cell.border = _BORDER
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        row += 1
        for values in rows:
            for col, value in enumerate(values, 1):
                cell = ws.cell(row=row, column=col, value=_value(value))
                cell.border = _BORDER
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                if formats and col in formats and value not in (None, ""):
                    cell.number_format = formats[col]
            row += 1
        row += 1

    section("1. Cliente")
    pairs([
        ("Cliente", client.get("name"), None), ("CU", client.get("cu"), "@"),
        ("Sector", client.get("sector"), None), ("Segmento", client.get("segment"), None),
        ("Arquetipo", client.get("arch"), None), ("Par principal", client.get("pair"), None),
        ("Ejecutivo", client.get("ejecutivo"), None), ("Cartera", client.get("cartera"), None),
        ("Trader principal", stats.get("mainTrader") or client.get("trader"), None),
    ])

    section("2. Parámetros de la cotización")
    pairs([
        ("Producto", params.get("product"), None), ("Tipo", params.get("tipo"), None),
        ("Moneda / par", params.get("pair") or client.get("pair"), None),
        ("Volumen USD", params.get("volumeUSD"), '$#,##0.00'),
        ("Volumen DIV", params.get("volumeDIV"), '#,##0.00'),
        ("Nominal preservado", params.get("volumeBasis"), None),
        ("Spread propuesto (bps)", params.get("spread"), '0.0'),
        ("TC base mesa (TR)", params.get("deskRate") or params.get("spot"), '0.000000'),
        ("TC cliente", params.get("impliedTc"), '0.000000'),
        ("Referencia USD/PEN", params.get("usdPenReference"), '0.0000'),
        ("Convención", params.get("quoteConvention"), None),
        ("Canal", params.get("channel"), None),
        ("ROF estimado (PEN)", params.get("rofPen") or params.get("rof"), '"S/" #,##0.00'),
    ])

    section("3. Resultado y recomendación")
    pairs([
        ("Decisión", result.get("decision"), None),
        ("Probabilidad de aceptación", result.get("probability"), '0.0%'),
        ("Confianza", result.get("confidence"), '0.0%'),
        ("Benchmark (bps)", result.get("benchmark"), '0.0'),
        ("Fuente benchmark", _benchmark_source_label(result.get("benchmark_source")), None),
        ("Tendencia del cliente", _trend_label(result.get("trend")), None),
        ("Tendencia (bps/mes)", _at(result, "trend", "bps_per_month"), '0.0'),
        ("Meses observados", _at(result, "trend", "months"), '0.0'),
        ("Confianza de la tendencia", _at(result, "trend", "confidence"), None),
        ("Oportunidad de producto", _at(result, "productRecommendation", "title"), None),
        ("Recomendación de Forward", _at(result, "productRecommendation", "message"), None),
        ("Compresión vs benchmark", _at(result, "productRecommendation", "compressionVsBenchmark"), '0.0%'),
        ("Fuente aceptación", result.get("acceptance_source"), None),
        ("Transacciones del cliente", _at(result, "client_data_points", "transactions"), '#,##0'),
        ("Cotizaciones etiquetadas", _at(result, "client_data_points", "labeled_quotes"), '#,##0'),
        ("Operaciones válidas del segmento", result.get("validOperations"), '#,##0'),
        ("Suficiencia de datos", result.get("dataSufficiency"), None),
        ("Confianza de datos", result.get("dataConfidence"), None),
        ("Flag de datos insuficientes", result.get("insufficientData"), None),
        ("Umbral de riesgo (bps)", result.get("threshold"), '0.0'),
        ("Riesgo de relación", _at(result, "relationshipRisk", "level"), None),
        ("Score riesgo de relación", _at(result, "relationshipRisk", "score"), '0'),
        ("Contraoferta esperada (bps)", _at(result, "counteroffer", "counter"), '0.0'),
        ("Probabilidad contraoferta", _at(result, "counteroffer", "prob"), '0.0%'),
        ("Concesión estimada (bps)", _at(result, "counteroffer", "concession"), '0.0'),
        ("ROF esperado (PEN)", result.get("expRevenue"), '"S/" #,##0.00'),
        ("ROF máximo (PEN)", result.get("maxRevenue"), '"S/" #,##0.00'),
        ("ROF recomendado (PEN)", result.get("recRevenue"), '"S/" #,##0.00'),
    ])

    range_tcs = payload.get("rangeTcs") or {}
    section("4. Rango recomendado")
    table(
        ["Escenario", "Spread (bps)", "TC implícito", "Lectura"],
        [
            ["Mínimo cobrable (Piso)", result.get("minimumChargeable", result.get("conservative")), range_tcs.get("conservative"), "Precio de alta aceptación (objetivo 85%)"],
            ["Recomendado", result.get("recommended"), range_tcs.get("recommended"), "Máximo ROF esperado con cierre conservador (mínimo 66%)"],
            ["Máximo cobrable (Techo)", result.get("maximumChargeable", result.get("aggressive")), range_tcs.get("aggressive"), "Mayor precio todavía cobrable (mínimo 60%)"],
        ],
        {2: '0.0', 3: '0.0000'},
    )

    drivers = result.get("drivers") or []
    if drivers:
        section("5. Drivers de la recomendación")
        table(
            ["Driver", "Impacto", "Dirección"],
            [[d.get("label"), d.get("val"), "A favor" if float(d.get("val") or 0) >= 0 else "En contra"] for d in drivers],
            {2: '0.00'},
        )

    section("6. Perfil e histórico del cliente")
    pairs([
        ("Transacciones totales", stats.get("totalTransactions"), '#,##0'),
        ("Volumen total USD", stats.get("totalVolumeUSD"), '$#,##0.00'),
        ("Ticket promedio USD", stats.get("avgTicketUSD"), '$#,##0.00'),
        ("Aceptación histórica", stats.get("acceptanceRate") / 100 if stats.get("acceptanceRate") is not None else "", '0.0%'),
        ("Spread mediana (bps)", stats.get("medianAccepted"), '0.0'),
        ("Spread promedio (bps)", stats.get("avgAcceptedSpread"), '0.0'),
        ("Spread mín. histórico", _bps(activity.get("spreadMin")), '0.0'),
        ("Spread máx. histórico", _bps(activity.get("spreadMax")), '0.0'),
        ("Spread mín. 3M", _bps(activity.get("spreadMin3m")), '0.0'),
        ("Spread prom. 3M", _bps(activity.get("spreadAvg3m")), '0.0'),
        ("Spread máx. 3M", _bps(activity.get("spreadMax3m")), '0.0'),
        ("Meses activos (12M)", activity.get("activeMonths12m"), '0'),
        ("Última operación", activity.get("lastOp"), None),
        ("Meses sin operar", activity.get("monthsSinceLast"), '0'),
        ("ROF total (PEN)", activity.get("totalRofPen", activity.get("totalRevenue")), '"S/" #,##0.00'),
    ])

    section("7. Scores conductuales")
    table(
        ["Dimensión", "Score (0–100)"],
        [[label, scores.get(key)] for key, label in (
            ("price", "Sensibilidad al precio"), ("rel", "Profundidad de relación"),
            ("soph", "Sofisticación"), ("urg", "Urgencia"),
            ("neg", "Intensidad de negociación"), ("risk", "Apetito de riesgo"),
        )],
        {2: '0'},
    )

    if vol:
        section("8. Contexto de mercado y volatilidad")
        pairs([
            ("Régimen", vol.get("regime"), None), ("Fuente", vol.get("source"), None),
            ("Volatilidad diaria", vol.get("dailyVolPct") / 100 if vol.get("dailyVolPct") is not None else "", '0.00%'),
            ("Volatilidad anualizada", vol.get("annualizedVolPct") / 100 if vol.get("annualizedVolPct") is not None else "", '0.00%'),
            ("Prima de volatilidad (bps)", vol.get("volPremiumBps"), '0.0'),
            ("Modelo forecast", forecast.get("model"), None),
            ("Forecast vol. diaria", forecast.get("forecastDailyVolPct") / 100 if forecast.get("forecastDailyVolPct") is not None else "", '0.00%'),
            ("Forecast vol. anual", forecast.get("forecastAnnualizedPct") / 100 if forecast.get("forecastAnnualizedPct") is not None else "", '0.00%'),
            ("Movimiento diario esperado (pips)", forecast.get("expectedDailyMovePips"), '0.0'),
            ("Tendencia de volatilidad", forecast.get("volTrend"), None),
        ])

    quotes = payload.get("lastQuotes") or []
    if quotes:
        section("9. Últimas cotizaciones")
        table(
            ["Fecha", "Producto", "Tipo", "Volumen USD", "Spread (bps)", "TC", "Estado", "Trader"],
            [[
                q.get("fecha") or q.get("date"), q.get("product") or q.get("producto"), q.get("tipo"),
                q.get("volumeUSD") or q.get("volumen_usd"), q.get("spreadQuoted") or q.get("spread"),
                q.get("tc"), q.get("status") or q.get("estado"), q.get("trader"),
            ] for q in quotes],
            {4: '$#,##0.00', 5: '0.0', 6: '0.0000'},
        )

    notes = payload.get("notes") or client.get("notes") or []
    if notes:
        section("10. Notas del cliente")
        table(
            ["Fecha", "Autor", "Tipo", "Etiquetas", "Nota"],
            [[n.get("date"), n.get("author"), n.get("type"), ", ".join(n.get("tags") or []), n.get("text")] for n in notes],
        )

    ws.auto_filter.ref = None
    ws.print_title_rows = "1:2"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    output = BytesIO()
    wb.save(output)
    return output.getvalue()
