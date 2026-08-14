"""Excel auditable cliente × fecha del modelo de Calendario."""

from __future__ import annotations

from io import BytesIO
import math

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from kyo.forecasting.application.service import FEATURES


EXPORT_COLUMNS = [
    "fecha", "dia_semana", "cu", "nombre_cliente", "canal", "operacion_real",
    "direccion_esperada", "producto_esperado", "monto_estimado_usd",
    *FEATURES,
    "prob_logreg", "prob_gradient_boosting", "prob_ensemble",
    "ranking_fecha", "modelo_usado", "clasificacion_50",
    "diferencia_gb_logreg",
]

PROBABILITY_COLUMNS = {
    "dow_rate", "cadence_due", "dom_rate", "wom_dow_rate",
    "prob_logreg", "prob_gradient_boosting", "prob_ensemble",
    "diferencia_gb_logreg",
}


def prepare_detailed_export(detail: pd.DataFrame) -> pd.DataFrame:
    """Completa las mismas 28 columnas del exportador autocontenido."""
    output = detail.copy()
    for column in EXPORT_COLUMNS:
        if column not in output:
            output[column] = pd.NA
    probability = pd.to_numeric(output["prob_ensemble"], errors="coerce")
    output["clasificacion_50"] = probability.ge(0.5).map(
        {True: "Probable", False: "No probable"}
    )
    output["diferencia_gb_logreg"] = (
        pd.to_numeric(output["prob_gradient_boosting"], errors="coerce")
        - pd.to_numeric(output["prob_logreg"], errors="coerce")
    )
    return output[EXPORT_COLUMNS].sort_values(
        ["fecha", "prob_ensemble", "cu"],
        ascending=[True, False, True],
    ).reset_index(drop=True)


def build_detailed_calendar_workbook(detail: pd.DataFrame) -> bytes:
    """Genera una sola hoja Calendario mediante escritura secuencial."""
    output = prepare_detailed_export(detail)
    stream = BytesIO()
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Calendario")
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "F2"

    widths = {
        "fecha": 13,
        "dia_semana": 13,
        "cu": 16,
        "nombre_cliente": 42,
        "canal": 22,
        "operacion_real": 15,
        "direccion_esperada": 18,
        "producto_esperado": 18,
        "monto_estimado_usd": 20,
        "modelo_usado": 43,
        "clasificacion_50": 17,
    }
    for index, header in enumerate(EXPORT_COLUMNS, 1):
        sheet.column_dimensions[get_column_letter(index)].width = widths.get(
            header, max(13, min(25, len(header) + 2))
        )

    header_cells = []
    for header in EXPORT_COLUMNS:
        cell = WriteOnlyCell(sheet, value=header)
        cell.fill = PatternFill("solid", fgColor="173D34")
        cell.font = Font(color="FFFFFF", bold=True, size=9)
        cell.alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=True
        )
        header_cells.append(cell)
    sheet.append(header_cells)

    for values in output.itertuples(index=False, name=None):
        row = []
        for header, value in zip(EXPORT_COLUMNS, values):
            cell = WriteOnlyCell(sheet, value=_excel_value(value))
            if header == "fecha":
                cell.number_format = "dd/mm/yyyy"
            elif header == "monto_estimado_usd":
                cell.number_format = '"$"#,##0'
            elif header in PROBABILITY_COLUMNS:
                cell.number_format = "0.0%"
            elif header == "clasificacion_50":
                cell.font = Font(
                    color="166534" if value == "Probable" else "991B1B",
                    bold=True,
                    size=9,
                )
            row.append(cell)
        sheet.append(row)

    sheet.auto_filter.ref = (
        f"A1:{get_column_letter(len(EXPORT_COLUMNS))}{len(output) + 1}"
    )
    workbook.save(stream)
    return stream.getvalue()


def _excel_value(value):
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if hasattr(value, "to_pydatetime"):
        return value.to_pydatetime()
    if hasattr(value, "item"):
        try:
            return value.item()
        except (TypeError, ValueError):
            pass
    return value
