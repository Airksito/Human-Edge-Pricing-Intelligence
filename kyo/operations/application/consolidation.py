"""Normalización y consolidación de múltiples detalles de operaciones."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
import math

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from kyo.operations.application import clean, ingest


PORTFOLIO_LABELS = {
    "empresa": "Banca Empresa",
    "corpo": "Banca Corporativa",
    "institucional": "Banca Institucional",
    "vpc": "VPC",
    "banca_negocio": "Banca Negocio",
    "real_estate": "Banca Inmobiliaria",
    "otra": "Otra",
}
VALID_SCHEMAS = {
    "auto", "empresa_corporativa", "banca_empresa", "banca_corpo",
    "banca_negocio", "banca_institucional",
    "banca_negocio_real_estate",
}
CORE_COLUMNS = [
    "tipo_cartera",
    "archivo_origen",
    "fecha_laboral",
    "cu",
    "nombre_cliente",
    "grupo_economico",
    "cliente_legal",
    "producto",
    "moneda",
    "tipo_ope",
    "volumen_usd",
    "spread",
    "canal",
    "ticket",
    "trader",
    "cartera",
    "ejecutivo",
    "level2",
    "level3",
    "structure",
    "typology_group",
    "oficina",
]


@dataclass(slots=True)
class ConsolidationResult:
    workbook: bytes
    rows: int
    source_rows: int
    files: int
    duplicates_removed: int
    clients: int


def _validate_choice(value: str, allowed: set[str], label: str) -> str:
    key = str(value or "").strip().lower()
    if key not in allowed:
        choices = ", ".join(sorted(allowed))
        raise ValueError(f"{label} no válido: {value}. Opciones: {choices}.")
    return key


def consolidate_operation_files(
    sources: list[tuple[bytes, str, str, str]],
    selected_channels: object = None,
) -> ConsolidationResult:
    """Convierte N archivos heterogéneos en una tabla canónica y un Excel."""
    if not sources:
        raise ValueError("Agrega al menos un detalle de operaciones.")
    if any(str(source[2]).strip().lower() == "vpc" for source in sources):
        if all(str(source[2]).strip().lower() == "vpc" for source in sources):
            raise ValueError(
                "Agrega al menos un Detalle de Operaciones junto al archivo VPC."
            )
        # El cruce VPC es el mismo motor que usa el tool independiente. Así el
        # consolidado principal y el launcher bancario no divergen.
        from tools.consolidador_bancario.consolidation import (
            consolidate_operation_files as consolidate_with_vpc,
        )

        result = consolidate_with_vpc(
            sources, selected_channels=selected_channels
        )
        return ConsolidationResult(
            workbook=result.workbook,
            rows=result.rows,
            source_rows=result.source_rows,
            files=result.files,
            duplicates_removed=result.duplicates_removed,
            clients=result.clients,
        )

    frames: list[pd.DataFrame] = []
    summaries: list[dict] = []
    total_source_rows = 0

    for content, filename, portfolio_type, schema in sources:
        portfolio_key = _validate_choice(
            portfolio_type, set(PORTFOLIO_LABELS), "Tipo de cartera"
        )
        schema_key = _validate_choice(schema, VALID_SCHEMAS, "Formato")
        try:
            ingested = ingest.load(content, filename)
            normalized = clean.normalize(
                ingested,
                schema_hint=schema_key,
                selected_channels=selected_channels,
            )
        except Exception as exc:
            raise ValueError(f"{filename}: {exc}") from exc

        missing = list(normalized.meta.get("missing_columns") or [])
        if missing:
            raise ValueError(
                f"{filename}: faltan columnas requeridas: {', '.join(missing)}."
            )
        if normalized.df.empty:
            raise ValueError(
                f"{filename}: no quedaron operaciones válidas después de "
                "normalizar y aplicar los canales seleccionados."
            )

        frame = normalized.df.copy()
        frame.insert(0, "archivo_origen", filename)
        frame.insert(0, "tipo_cartera", PORTFOLIO_LABELS[portfolio_key])
        frames.append(frame)
        total_source_rows += int(ingested.row_count)
        summaries.append({
            "tipo_cartera": PORTFOLIO_LABELS[portfolio_key],
            "archivo": filename,
            "formato_solicitado": schema_key,
            "formato_detectado": normalized.meta.get("detected_schema", ""),
            "filas_origen": int(ingested.row_count),
            "filas_consolidadas": int(len(frame)),
            "filas_fuera_md": int(
                normalized.meta.get("dropped_non_md_channel") or 0
            ),
            "filas_fuera_canales": int(
                normalized.meta.get("dropped_unselected_channel") or 0
            ),
            "canales_seleccionados": ", ".join(
                normalized.meta.get("selected_channels") or []
            ),
            "advertencias": " · ".join(normalized.warnings),
        })

    consolidated = pd.concat(frames, ignore_index=True, sort=False)
    data_columns = [
        column for column in consolidated.columns
        if column != "archivo_origen"
    ]
    before_deduplication = len(consolidated)
    consolidated = consolidated.drop_duplicates(
        subset=data_columns, keep="first"
    ).reset_index(drop=True)
    duplicates_removed = before_deduplication - len(consolidated)

    ordered = [
        column for column in CORE_COLUMNS if column in consolidated.columns
    ]
    ordered.extend(
        column for column in consolidated.columns if column not in ordered
    )
    consolidated = consolidated[ordered].sort_values(
        [column for column in ("fecha_laboral", "tipo_cartera", "cu")
         if column in consolidated.columns],
        kind="stable",
    ).reset_index(drop=True)

    summary = pd.DataFrame(summaries)
    totals = pd.DataFrame([{
        "generado_en": datetime.now().isoformat(timespec="seconds"),
        "archivos": len(sources),
        "filas_origen": total_source_rows,
        "filas_consolidadas": len(consolidated),
        "duplicados_eliminados": duplicates_removed,
        "clientes_unicos": (
            int(consolidated["cu"].nunique())
            if "cu" in consolidated.columns else 0
        ),
    }])
    workbook = _build_workbook(consolidated, summary, totals)
    return ConsolidationResult(
        workbook=workbook,
        rows=len(consolidated),
        source_rows=total_source_rows,
        files=len(sources),
        duplicates_removed=duplicates_removed,
        clients=int(consolidated["cu"].nunique()) if "cu" in consolidated else 0,
    )


def _build_workbook(
    consolidated: pd.DataFrame,
    summary: pd.DataFrame,
    totals: pd.DataFrame,
) -> bytes:
    """Escribe en modo secuencial para escalar a cientos de miles de filas."""
    output = BytesIO()
    workbook = Workbook(write_only=True)

    consolidated_sheet = workbook.create_sheet("Consolidado")
    consolidated_sheet.freeze_panes = "A2"
    _set_widths(consolidated_sheet, consolidated)
    _append_header(consolidated_sheet, list(consolidated.columns))
    for row in consolidated.itertuples(index=False, name=None):
        consolidated_sheet.append([_excel_value(value) for value in row])
    if len(consolidated.columns):
        last_column = get_column_letter(len(consolidated.columns))
        consolidated_sheet.auto_filter.ref = (
            f"A1:{last_column}{len(consolidated) + 1}"
        )

    summary_sheet = workbook.create_sheet("Resumen")
    _set_widths(summary_sheet, pd.concat([totals, summary], axis=0))
    _append_header(summary_sheet, list(totals.columns))
    for row in totals.itertuples(index=False, name=None):
        summary_sheet.append([_excel_value(value) for value in row])
    summary_sheet.append([])
    summary_sheet.append([])
    _append_header(summary_sheet, list(summary.columns))
    for row in summary.itertuples(index=False, name=None):
        summary_sheet.append([_excel_value(value) for value in row])

    workbook.save(output)
    return output.getvalue()


def _append_header(ws, headers: list[str]) -> None:
    cells = []
    for value in headers:
        cell = WriteOnlyCell(ws, value=value)
        cell.fill = PatternFill("solid", fgColor="173D34")
        cell.font = Font(color="FFFFFF", bold=True, size=9)
        cell.alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=True
        )
        cells.append(cell)
    ws.append(cells)


def _set_widths(ws, frame: pd.DataFrame) -> None:
    ws.sheet_view.showGridLines = False
    sample = frame.head(250)
    for index, column in enumerate(frame.columns, 1):
        values = [column, *sample[column].tolist()]
        width = max(
            (len(str(value)) for value in values if pd.notna(value)),
            default=10,
        )
        ws.column_dimensions[get_column_letter(index)].width = min(
            max(width + 2, 12), 42
        )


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
