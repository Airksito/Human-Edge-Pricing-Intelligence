"""Exporta el perfil de un cliente a un .xlsx legible y bien formateado.

El frontend envía el objeto de cliente que ya tiene en memoria (mismo contrato
que consume la UI) más las notas de la sesión, de modo que el Excel refleje
exactamente lo que ve el trader en el perfil. El módulo no depende de FastAPI.
"""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

# Paleta alineada con la marca Human Edge (verde corporativo).
_HEADER_FILL = PatternFill("solid", fgColor="173D34")
_TITLE_FILL = PatternFill("solid", fgColor="05BE50")
_LABEL_FILL = PatternFill("solid", fgColor="EEF3F0")
_HEADER_FONT = Font(color="FFFFFF", bold=True)
_TITLE_FONT = Font(color="0E1726", bold=True, size=13)
_LABEL_FONT = Font(bold=True, color="3A4A55")
_THIN = Side(style="thin", color="D9E2DC")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)

_SCORE_LABELS = [
    ("price", "Sensibilidad al precio"),
    ("rel", "Profundidad de relación"),
    ("soph", "Sofisticación"),
    ("urg", "Urgencia"),
    ("neg", "Intensidad de negociación"),
    ("risk", "Apetito de riesgo"),
]


def _num(value: Any, default: float = 0.0) -> float:
    try:
        f = float(value)
        return f if f == f else default
    except (TypeError, ValueError):
        return default


def _spread_bps(node: Any) -> Any:
    if isinstance(node, dict):
        return node.get("bps")
    return node


def _style_header_row(ws, row: int, n_cols: int) -> None:
    for col in range(1, n_cols + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(vertical="center")
        cell.border = _BORDER


def _autofit(ws, widths: dict[int, int]) -> None:
    for idx, width in widths.items():
        ws.column_dimensions[get_column_letter(idx)].width = width


def _kv_sheet(ws, title: str, pairs: list[tuple[str, Any]]) -> None:
    """Escribe una hoja de pares etiqueta/valor con un título destacado."""
    ws.merge_cells("A1:B1")
    tcell = ws["A1"]
    tcell.value = title
    tcell.fill = _TITLE_FILL
    tcell.font = _TITLE_FONT
    tcell.alignment = Alignment(vertical="center", horizontal="left")
    ws.row_dimensions[1].height = 24
    r = 3
    for label, value in pairs:
        lc = ws.cell(row=r, column=1, value=label)
        lc.fill = _LABEL_FILL
        lc.font = _LABEL_FONT
        lc.border = _BORDER
        vc = ws.cell(row=r, column=2, value=("" if value is None else value))
        vc.border = _BORDER
        vc.alignment = Alignment(horizontal="left")
        r += 1
    _autofit(ws, {1: 32, 2: 46})
    ws.sheet_view.showGridLines = False


def _table_sheet(ws, headers: list[str], rows: list[list[Any]], widths: dict[int, int] | None = None) -> None:
    ws.append(headers)
    _style_header_row(ws, 1, len(headers))
    for row in rows:
        ws.append(["" if v is None else v for v in row])
    for r in range(2, len(rows) + 2):
        for c in range(1, len(headers) + 1):
            ws.cell(row=r, column=c).border = _BORDER
    ws.freeze_panes = "A2"
    if len(rows):
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
    if widths:
        _autofit(ws, widths)
    else:
        _autofit(ws, {i: 18 for i in range(1, len(headers) + 1)})
    ws.sheet_view.showGridLines = False


def build_client_profile_workbook(client: dict, notes: list[dict] | None = None,
                                  generated_by: str = "") -> bytes:
    """Construye el workbook del perfil de un cliente. Devuelve bytes .xlsx."""
    client = client or {}
    notes = notes or client.get("notes") or []
    stats = client.get("stats") or {}
    scores = client.get("scores") or {}
    activity = client.get("activity") or {}

    wb = Workbook()

    # --- Hoja 1: Perfil (identidad + KPIs) ---
    ws = wb.active
    ws.title = "Perfil"
    spread_range = ""
    if activity:
        mn = _spread_bps(activity.get("spreadMin"))
        mx = _spread_bps(activity.get("spreadMax"))
        if mn is not None or mx is not None:
            spread_range = f"mín {mn if mn is not None else '—'} · máx {mx if mx is not None else '—'} bps"
    pairs: list[tuple[str, Any]] = [
        ("Cliente", client.get("name") or client.get("cu")),
        ("CU", client.get("cu")),
        ("Sector", client.get("sector")),
        ("Segmento", client.get("segment")),
        ("Numero de contacto", client.get("phone")),
        ("Arquetipo", client.get("arch")),
        ("Par principal", client.get("pair") or stats.get("mainPair")),
        ("Producto principal", client.get("product") or stats.get("mainProduct")),
        ("Trader / Mesa", stats.get("mainTrader") or client.get("trader")),
        ("Ejecutivo", client.get("ejecutivo")),
        ("Cartera", client.get("cartera")),
        ("—", None),
        ("Transacciones (total)", stats.get("totalTransactions")),
        ("Volumen total (USD)", round(_num(stats.get("totalVolumeUSD")), 2)),
        ("Ticket promedio (USD)", round(_num(stats.get("avgTicketUSD")), 2)),
        ("ROF total (PEN)", round(_num(activity.get("totalRofPen", activity.get("totalRevenue"))), 2)),
        ("ROF últimos 3 meses (PEN)", round(_num(activity.get("totalRofPen3m", activity.get("totalRevenue3m"))), 2)),
        ("Spread mediana (bps)", stats.get("medianAccepted")),
        ("Spread promedio (bps)", stats.get("avgAcceptedSpread")),
        ("Umbral de riesgo (bps)", stats.get("spreadThreshold")),
        ("Rango de spread (12M)", spread_range),
        ("Tasa de aceptación (%)", stats.get("acceptanceRate")),
        ("Meses operados (12M)", activity.get("activeMonths12m")),
        ("Última operación", activity.get("lastOp")),
        ("Meses sin operar", activity.get("monthsSinceLast")),
        ("En riesgo", "Sí" if activity.get("risk") else "No"),
    ]
    _kv_sheet(ws, f"Perfil de cliente — {client.get('name') or client.get('cu') or ''}", pairs)

    # --- Hoja 2: Scores conductuales ---
    ws = wb.create_sheet("Scores")
    score_rows = [[label, round(_num(scores.get(key)), 0)] for key, label in _SCORE_LABELS]
    _table_sheet(ws, ["Dimensión", "Score (0–100)"], score_rows, widths={1: 32, 2: 16})

    # --- Hoja 3: Rango de spread ---
    ws = wb.create_sheet("Rango de spread")
    spread_rows = [
        ["Mínimo", _spread_bps(activity.get("spreadMin"))],
        ["Mediana", stats.get("medianAccepted")],
        ["Promedio", stats.get("avgAcceptedSpread")],
        ["Máximo", _spread_bps(activity.get("spreadMax"))],
        ["Umbral de riesgo", stats.get("spreadThreshold")],
        ["Mínimo (3M)", _spread_bps(activity.get("spreadMin3m"))],
        ["Promedio (3M)", _spread_bps(activity.get("spreadAvg3m"))],
        ["Máximo (3M)", _spread_bps(activity.get("spreadMax3m"))],
    ]
    _table_sheet(ws, ["Métrica", "bps"], spread_rows, widths={1: 24, 2: 14})

    # --- Hoja 4: Volumen mensual (12M) ---
    monthly = activity.get("monthly") or []
    if monthly:
        ws = wb.create_sheet("Volumen mensual")
        rows = [[m.get("month"), m.get("label"), "Sí" if m.get("active") else "No",
                 m.get("ops"), round(_num(m.get("volumeUsd")), 2)] for m in monthly]
        _table_sheet(ws, ["Mes", "Etiqueta", "Activo", "Operaciones", "Volumen USD"], rows,
                     widths={1: 12, 2: 12, 3: 10, 4: 14, 5: 20})

    # --- Hoja 5: Mix de productos ---
    product_mix = client.get("productMix") or []
    if product_mix:
        ws = wb.create_sheet("Mix de productos")
        rows = []
        for p in product_mix:
            if isinstance(p, dict):
                rows.append([p.get("product") or p.get("name"),
                             p.get("ops") or p.get("count"),
                             round(_num(p.get("pct") or p.get("share")), 1),
                             round(_num(p.get("volumeUsd") or p.get("volume")), 2)])
        if rows:
            _table_sheet(ws, ["Producto", "Operaciones", "Participación %", "Volumen USD"], rows,
                         widths={1: 18, 2: 14, 3: 16, 4: 20})

    # --- Hoja 6: Cotizaciones ---
    quotes = list(client.get("quotes") or [])
    rejected = list(client.get("rejectedQuoteNotes") or [])
    if quotes or rejected:
        ws = wb.create_sheet("Cotizaciones")
        rows = []
        for q in quotes:
            rows.append([q.get("date") or q.get("fecha"), q.get("product") or q.get("producto"),
                         q.get("tipo"), q.get("spreadQuoted") or q.get("spread"),
                         q.get("status") or q.get("estado"), q.get("reason") or q.get("motivo_rechazo")])
        for q in rejected:
            rows.append([q.get("date") or q.get("fecha"), q.get("product") or q.get("producto"),
                         q.get("tipo"), q.get("spread"), q.get("status") or "Rechazada",
                         q.get("reason") or q.get("motivo_rechazo") or q.get("text")])
        _table_sheet(ws, ["Fecha", "Producto", "Tipo", "Spread (bps)", "Estado", "Motivo"], rows,
                     widths={1: 14, 2: 14, 3: 10, 4: 14, 5: 14, 6: 40})

    # --- Hoja 7: Notas ---
    if notes:
        ws = wb.create_sheet("Notas")
        rows = [[n.get("date"), n.get("author"), n.get("type"),
                 ", ".join(n.get("tags") or []), n.get("text")] for n in notes]
        _table_sheet(ws, ["Fecha", "Autor", "Tipo", "Etiquetas", "Nota"], rows,
                     widths={1: 12, 2: 16, 3: 12, 4: 22, 5: 60})
        for r in range(2, len(rows) + 2):
            ws.cell(row=r, column=5).alignment = Alignment(wrap_text=True, vertical="top")

    # --- Pie de página con metadatos en la hoja Perfil ---
    perfil = wb["Perfil"]
    meta_row = perfil.max_row + 2
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    perfil.cell(row=meta_row, column=1, value="Generado").font = _LABEL_FONT
    perfil.cell(row=meta_row, column=2,
                value=f"{stamp}" + (f" · {generated_by}" if generated_by else ""))

    output = BytesIO()
    wb.save(output)
    return output.getvalue()
