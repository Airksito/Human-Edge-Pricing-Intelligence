"""Motor independiente para inspeccionar y consolidar operaciones FX."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
import math
import re
import unicodedata
from typing import Callable

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

try:
    from .portfolio_processing import (
        build_client_consolidated,
        build_portfolio_workbook,
        normalize_vpc,
    )
except ImportError:  # ejecución directa mediante launcher.py
    from portfolio_processing import (
        build_client_consolidated,
        build_portfolio_workbook,
        normalize_vpc,
    )


CHANNEL_GROUP_LABELS = {
    "mesa": "Mesa de dinero",
    "banca_negocio": "Banca negocio",
    "electronico": "Canal electrónico",
    "agencia": "Tienda / agencia",
    "telefonico": "Canal telefónico",
    "otros": "Otros canales",
    "sin_canal": "Sin canal",
    "todos": "Todos los canales",
}

CHANNEL_FIELDS = ("canal", "canal_atencion", "canal_general")
CHANNEL_FIELD_LABELS = {
    "canal": "Canal",
    "canal_atencion": "Canal de Atención",
    "canal_general": "Canal general (CANGEN)",
}
CHANNEL_SOURCE_ALIASES = {
    "canal": {"canal", "canal operacion", "canal de operacion"},
    "canal_atencion": {
        "canal de atencion", "canal atencion", "canal-de-atencion",
    },
    "canal_general": {
        "cangen", "canal general", "canal-general", "canal gen",
    },
}
# Índices base cero de las plantillas oficiales. Los encabezados tienen
# prioridad; la posición sólo rescata archivos con títulos alterados.
SCHEMA_CHANNEL_POSITIONS = {
    "empresa_corporativa": (("canal", 8),),   # I en el layout legado
    "banca_empresa": (("canal", 14),),        # O
    "banca_corpo": (("canal", 14),),          # O
    "banca_institucional": (("canal", 14),),  # O
    "banca_negocio": (("canal", 6), ("canal_atencion", 7)),  # G / H
}


def channel_group(value: object) -> str:
    key = column_key(value).upper()
    tokens = set(key.split())
    if not key:
        return "sin_canal"
    if is_md_channel(key):
        return "mesa"
    if {"BANCA", "NEGOCIO"}.issubset(tokens):
        return "banca_negocio"
    if tokens & {"DIGITAL", "APP", "WEB", "INTERNET", "ELECTRONICO", "ELECTRONICA", "CE"}:
        return "electronico"
    if tokens & {"TIENDA", "AGENCIA", "SUCURSAL", "OFICINA"}:
        return "agencia"
    if tokens & {"TELEFONO", "TELEFONICO", "TELEFONICA", "CALL", "CONTACT"}:
        return "telefonico"
    return "otros"


def normalize_channel_selection(values: object) -> set[str]:
    if values is None:
        return {"mesa"}
    candidates = [values] if isinstance(values, str) else list(values)
    aliases = {
        "md": "mesa", "mesa de dinero": "mesa",
        "banca negocio": "banca_negocio",
        "canal electronico": "electronico", "digital": "electronico",
        "tienda": "agencia", "sucursal": "agencia",
        "telefonica": "telefonico",
        "otro": "otros", "all": "todos", "*": "todos",
    }
    selected: set[str] = set()
    for value in candidates:
        raw = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
        friendly = column_key(value)
        key = aliases.get(friendly, raw)
        if key not in CHANNEL_GROUP_LABELS:
            raise ValueError(f"Canal no válido: {value}.")
        selected.add(key)
    return selected or {"mesa"}


def channel_matches_selection(value: object, selected: object) -> bool:
    groups = normalize_channel_selection(selected)
    return "todos" in groups or channel_group(value) in groups


def channel_display(value: object) -> str:
    group = channel_group(value)
    if group == "otros":
        return str(value or "").strip() or CHANNEL_GROUP_LABELS[group]
    return CHANNEL_GROUP_LABELS[group]


PORTFOLIO_LABELS = {
    "empresa": "Banca Empresa",
    "corporativa": "Banca Corporativa",
    "corpo": "Banca Corporativa",
    "institucional": "Banca Institucional",
    "vpc": "VPC",
    "banca_negocio": "Banca Negocio",
    "real_estate": "Banca Inmobiliaria",
    "otra": "Otra",
}
VALID_SCHEMAS = {
    "auto", "empresa_corporativa", "banca_empresa", "banca_corpo",
    "banca_negocio", "banca_institucional", "banca_negocio_real_estate",
}
SCHEMA_LABELS = {
    "empresa_corporativa": "Empresa / Corpo (genérico)",
    "banca_empresa": "Banca Empresa",
    "banca_corpo": "Banca Corporativa",
    "banca_negocio": "Banca Negocio",
    "banca_institucional": "Banca Institucional",
    "banca_negocio_real_estate": "Banca Inmobiliaria",
}
MAX_FILE_BYTES = 60 * 1024 * 1024

COLUMN_MAP = {
    "fecha laboral": "fecha_laboral",
    "feclaboral": "fecha_laboral",
    "fecha operacion": "fecha_laboral",
    "fecha de operacion": "fecha_laboral",
    "fecha": "fecha_laboral",
    "codigo unico": "cu",
    "cod unico": "cu",
    "codunico": "cu",
    "cu": "cu",
    "nombre cliente": "nombre_cliente",
    "nombre del cliente": "nombre_cliente",
    "nomcclie": "nombre_cliente",
    "cliente": "nombre_cliente",
    "grupo economico": "grupo_economico",
    "producto": "producto",
    "tipo transaccion": "producto",
    "moneda": "moneda",
    "par": "moneda",
    "tipo ope": "tipo_ope",
    "tipo op": "tipo_ope",
    "tipo operacion": "tipo_ope",
    "compra venta": "tipo_ope",
    "volumen usd": "volumen_usd",
    "monto usd": "volumen_usd",
    "importe usd": "volumen_usd",
    "notional usd": "volumen_usd",
    "volumen div": "volumen_div",
    # Mismos alias de ROF que el pipeline principal (kyo/operations/domain/catalog.py),
    # escritos en la forma que produce `column_key` (todo separador → espacio).
    "rof": "rof",
    "rof pen": "rof",
    "rof s": "rof",
    "rof soles": "rof",
    "rof en soles": "rof",
    "rof total": "rof",
    "r o f": "rof",
    "utilidad": "rof",
    "utilidad pen": "rof",
    "utilidad s": "rof",
    "utilidad soles": "rof",
    "utilidad total": "rof",
    "spread": "spread",
    "spread bps": "spread",
    "canal": "canal",
    "canal de atencion": "canal_atencion",
    "canal atencion": "canal_atencion",
    "ticket": "ticket",
    "numero ticket": "ticket",
    "trader": "trader",
    "cartera actual": "cartera",
    "trader cartera actual": "trader",
    "trader de la cartera actual": "trader",
    "cartera": "cartera",
    "nivel 1": "cartera",
    "ejecutivo": "ejecutivo",
    "sectorista": "ejecutivo",
    "nivel 2": "level2",
    "nivel 3": "level3",
    "structure": "structure",
    "typology group": "typology_group",
    "oficina": "oficina",
    "doc ruc": "doc_ruc",
    "num doc": "doc_ruc",
    "ruc": "doc_ruc",
    "cod murex": "cod_murex",
    "num ope": "num_ope",
    "num op": "num_ope",
    "codoperacion": "cod_operacion",
    "cangen": "canal_general",
    "flag": "flag",
    "usd pen": "usd_pen",
    "usd pentr": "usd_pen_tr",
    "div usd": "div_usd",
    "div usdtr": "div_usd_tr",
    "tc": "usd_pen",
    "tipo de cambio": "usd_pen",
    "cod told": "cod_told",
    "fecha cam": "fecha_cam",
    "hora": "hora",
}

REQUIRED_COLUMNS = ("fecha_laboral", "cu", "volumen_usd", "spread")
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
    "rof",
    "volumen_div",
    "usd_pen",
    "usd_pen_tr",
    "div_usd",
    "div_usd_tr",
]

NEGOCIO_MARKERS = {
    "doc ruc", "canal de atencion", "cod murex", "num ope",
    "fecha cam", "tipo transaccion", "nivel 1", "nivel 2", "nivel 3",
}
INMOBILIARIA_MARKERS = {
    "feclaboral", "sectorista", "cliente", "grupo economico", "codunico",
    "num doc", "cangen", "canal", "tipo op", "utilidad", "monto usd",
    "codoperacion", "num op", "producto", "spread", "flag",
}
INSTITUCIONAL_MARKERS = {"oficina", "sectorista", "structure"}
CORPO_MARKERS = {"typology group", "sectorista", "trader cartera actual"}
EMPRESA_MARKERS = {"nivel 3", "ejecutivo", "trader de la cartera actual"}


@dataclass(slots=True)
class NormalizedSource:
    frame: pd.DataFrame
    source_rows: int
    detected_schema: str
    header_row: int
    sheet_name: str
    warnings: list[str]


@dataclass(slots=True)
class ConsolidationResult:
    workbook: bytes
    files: int
    source_rows: int
    rows: int
    clients: int
    duplicates_removed: int
    file_summaries: list[dict]


def inspect_operation_file(
    content: bytes,
    filename: str,
    schema: str = "auto",
    portfolio: str = "",
    include_all_channels: bool = False,
) -> dict:
    if str(portfolio).lower() == "vpc" or "vpc" in column_key(filename):
        frame, metadata = normalize_vpc(content, filename)
        return {
            "filename": filename,
            "sourceRows": metadata["filas_origen"],
            "validRows": len(frame),
            "detectedSchema": metadata["formato_detectado"],
            "headerRow": metadata["fila_encabezado"],
            "sheetName": metadata["hoja"],
            "columns": list(frame.columns),
            "dateStart": None,
            "dateEnd": None,
            "warnings": [],
            "suggestedPortfolio": "vpc",
            "channelColumns": [],
        }
    channel_columns = inspect_channel_values(content, filename, schema)
    normalized = normalize_source(
        content,
        filename,
        schema,
        selected_channels={"todos"} if include_all_channels else None,
    )
    dates = normalized.frame.get("fecha_laboral", pd.Series(dtype="datetime64[ns]")).dropna()
    return {
        "filename": filename,
        "sourceRows": normalized.source_rows,
        "validRows": len(normalized.frame),
        "detectedSchema": normalized.detected_schema,
        "headerRow": normalized.header_row + 1,
        "sheetName": normalized.sheet_name,
        "columns": list(normalized.frame.columns),
        "dateStart": dates.min().date().isoformat() if not dates.empty else None,
        "dateEnd": dates.max().date().isoformat() if not dates.empty else None,
        "warnings": normalized.warnings,
        "suggestedPortfolio": suggest_portfolio(filename),
        "channelColumns": channel_columns,
    }


def inspect_channel_values(
    content: bytes, filename: str, schema: str = "auto"
) -> list[dict]:
    """Lista los contenidos de canal antes de aplicar cualquier filtro."""
    raw, _, _ = load_best_table(content, filename)
    requested = str(schema or "auto").strip().lower()
    if requested not in VALID_SCHEMAS:
        raise ValueError(f"{filename}: formato seleccionado no válido.")
    detected = detect_schema(raw.columns)
    validate_schema_choice(filename, requested, detected)
    effective = detected if requested == "auto" else requested
    raw, sources = ensure_channel_source_columns(raw, effective)
    inventory: list[dict] = []
    for field in CHANNEL_FIELDS:
        if field not in raw.columns:
            continue
        series = raw[field].astype("string").str.strip()
        series = series[series.notna() & ~series.str.lower().isin(
            {"", "nan", "none", "null", "<na>"}
        )]
        counts = series.value_counts(dropna=True)
        source = sources.get(field, {})
        inventory.append({
            "field": field,
            "label": CHANNEL_FIELD_LABELS[field],
            "sourceColumn": source.get("sourceColumn", field),
            "columnLetter": source.get("columnLetter", ""),
            "detectedBy": source.get("detectedBy", "header"),
            "values": [
                {"value": str(value), "key": column_key(value), "count": int(count)}
                for value, count in counts.items()
            ],
        })
    return inventory


def consolidate_operation_files(
    sources: list[tuple],
    progress_callback: Callable[[int | None, str, int], None] | None = None,
    *,
    blank_client_names: bool = False,
    selected_channels: object = None,
) -> ConsolidationResult:
    if not sources:
        raise ValueError("Agrega al menos un detalle de operaciones.")
    if len(sources) > 30:
        raise ValueError("Puedes consolidar hasta 30 archivos por descarga.")

    frames: list[pd.DataFrame] = []
    vpc_frames: list[pd.DataFrame] = []
    summaries: list[dict] = []
    total_source_rows = 0

    for source_index, source in enumerate(sources):
        if len(source) not in {4, 5}:
            raise ValueError("Cada fuente necesita archivo, nombre, cartera y formato.")
        content, filename, portfolio_type, schema = source[:4]
        selected_channel_values = source[4] if len(source) == 5 else None
        if progress_callback:
            progress_callback(source_index, "Leyendo y normalizando", 5)
        portfolio_key = str(portfolio_type or "").strip().lower()
        if portfolio_key not in PORTFOLIO_LABELS:
            raise ValueError(f"{filename}: selecciona un tipo de cartera válido.")
        if portfolio_key == "vpc":
            vpc_frame, vpc_meta = normalize_vpc(content, filename)
            vpc_frames.append(vpc_frame)
            total_source_rows += int(vpc_meta["filas_origen"])
            summaries.append({
                "tipo_cartera": "VPC",
                **vpc_meta,
            })
            if progress_callback:
                progress_callback(source_index, "VPC normalizado", 30)
            continue
        normalized = normalize_source(
            content,
            filename,
            schema,
            selected_channels=selected_channels,
            selected_channel_values=selected_channel_values,
        )
        frame = normalized.frame.copy()
        frame.insert(0, "archivo_origen", filename)
        frame.insert(0, "tipo_cartera", PORTFOLIO_LABELS[portfolio_key])
        frames.append(frame)
        total_source_rows += normalized.source_rows
        summaries.append({
            "tipo_cartera": PORTFOLIO_LABELS[portfolio_key],
            "archivo": filename,
            "hoja": normalized.sheet_name,
            "fila_encabezado": normalized.header_row + 1,
            "formato_detectado": normalized.detected_schema,
            "filas_origen": normalized.source_rows,
            "filas_consolidadas": len(frame),
            "advertencias": " · ".join(normalized.warnings),
        })
        if progress_callback:
            progress_callback(source_index, "Detalle normalizado", 30)

    if not frames:
        raise ValueError("Agrega al menos un Detalle de Operaciones además del VPC.")
    if len(vpc_frames) > 1:
        raise ValueError("Carga un solo archivo VPC por consolidado.")

    consolidated = pd.concat(frames, ignore_index=True, sort=False)
    data_columns = [column for column in consolidated.columns if column != "archivo_origen"]
    before = len(consolidated)
    consolidated = consolidated.drop_duplicates(subset=data_columns, keep="first")
    duplicates_removed = before - len(consolidated)

    ordered = [column for column in CORE_COLUMNS if column in consolidated.columns]
    ordered += [column for column in consolidated.columns if column not in ordered]
    consolidated = consolidated[ordered]
    sort_columns = [c for c in ("fecha_laboral", "tipo_cartera", "cu") if c in consolidated]
    if sort_columns:
        consolidated = consolidated.sort_values(sort_columns, kind="stable")
    consolidated = consolidated.reset_index(drop=True)

    clients = int(consolidated["cu"].nunique()) if "cu" in consolidated else 0
    totals = {
        "generado_en": datetime.now().isoformat(timespec="seconds"),
        "archivos": len(sources),
        "filas_origen": total_source_rows,
        "operaciones_finales": len(consolidated),
        "clientes_unicos": clients,
        "duplicados_eliminados": duplicates_removed,
    }
    if vpc_frames:
        if progress_callback:
            progress_callback(None, "Cruzando operaciones con VPC", 42)
        vpc = vpc_frames[0]
        client_consolidated, data_as_of, data_as_of_base = (
            build_client_consolidated(consolidated, vpc)
        )
        clients = len(client_consolidated)
        totals["clientes_unicos"] = clients
        totals["data_as_of"] = data_as_of
        totals["data_as_of_base"] = data_as_of_base
        totals["filas_consolidado_clientes"] = len(client_consolidated)
        workbook = build_portfolio_workbook(
            (
                _with_blank_client_names(client_consolidated)
                if blank_client_names else client_consolidated
            ),
            (
                _with_blank_client_names(consolidated)
                if blank_client_names else consolidated
            ),
            _with_blank_client_names(vpc) if blank_client_names else vpc,
            summaries,
            totals,
            progress_callback=(
                (lambda phase, percent: progress_callback(None, phase, percent))
                if progress_callback else None
            ),
        )
        result_rows = len(client_consolidated)
    else:
        if progress_callback:
            progress_callback(None, "Escribiendo Excel", 60)
        workbook_frame = (
            _with_blank_client_names(consolidated)
            if blank_client_names else consolidated
        )
        workbook = build_workbook(workbook_frame, summaries, totals)
        result_rows = len(consolidated)
    if progress_callback:
        progress_callback(None, "Listo para descargar", 100)
    return ConsolidationResult(
        workbook=workbook,
        files=len(sources),
        source_rows=total_source_rows,
        rows=result_rows,
        clients=clients,
        duplicates_removed=duplicates_removed,
        file_summaries=summaries,
    )


def _with_blank_client_names(frame: pd.DataFrame) -> pd.DataFrame:
    """Vacía nombres de clientes al exportar sin retirar sus columnas."""
    client_name_keys = {
        "cliente",
        "nombre cliente",
        "nombre del cliente",
        "nombre completo",
    }
    matching = [
        column for column in frame.columns
        if column_key(column) in client_name_keys
    ]
    if not matching:
        return frame
    output = frame.copy()
    for column in matching:
        output[column] = None
    return output


def normalize_source(
    content: bytes,
    filename: str,
    schema: str = "auto",
    selected_channels: object = None,
    selected_channel_values: object = None,
) -> NormalizedSource:
    if not content:
        raise ValueError(f"{filename}: el archivo está vacío.")
    if len(content) > MAX_FILE_BYTES:
        raise ValueError(f"{filename}: supera el máximo de 60 MB.")
    schema = str(schema or "auto").strip().lower()
    if schema not in VALID_SCHEMAS:
        raise ValueError(f"{filename}: formato seleccionado no válido.")

    raw, sheet_name, header_row = load_best_table(content, filename)
    source_rows = len(raw)
    detected_schema = detect_schema(raw.columns)
    validate_schema_choice(filename, schema, detected_schema)

    effective_schema = detected_schema if schema == "auto" else schema
    raw, _ = ensure_channel_source_columns(raw, effective_schema)
    warnings: list[str] = []
    frame = rename_columns(raw, warnings)
    if effective_schema == "banca_institucional" and "ejecutivo" in frame:
        if "trader" not in frame:
            frame["trader"] = frame["ejecutivo"]
        else:
            frame["trader"] = frame["trader"].where(
                frame["trader"].notna(), frame["ejecutivo"]
            )
    if effective_schema == "banca_negocio_real_estate":
        if "nombre_cliente" in frame:
            frame["cliente_legal"] = frame["nombre_cliente"]
        if "grupo_economico" in frame:
            group_text = frame["grupo_economico"].astype("string").str.strip()
            valid_group = group_text.notna() & ~group_text.str.lower().isin(
                {"", "0", "0.0", "nan", "none", "null"}
            )
            legal = frame.get("cliente_legal", frame.get("nombre_cliente"))
            frame["nombre_cliente"] = frame["grupo_economico"].where(
                valid_group, legal
            )
        if "ejecutivo" in frame:
            if "trader" not in frame:
                frame["trader"] = frame["ejecutivo"]
            else:
                frame["trader"] = frame["trader"].where(
                    frame["trader"].notna(), frame["ejecutivo"]
                )
        frame["cartera"] = "BANCA INMOBILIARIA"
    missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
    if missing:
        pretty = ", ".join(missing)
        raise ValueError(f"{filename}: faltan columnas requeridas: {pretty}.")

    frame = coerce_types(frame, warnings)
    channel_columns = [column for column in CHANNEL_FIELDS if column in frame]
    if not channel_columns:
        raise ValueError(
            f"{filename}: no se detectó Canal, Canal de Atención ni CANGEN "
            "para aplicar el filtro solicitado."
        )
    selected = normalize_channel_selection(selected_channels)
    keep_md = pd.Series(False, index=frame.index)
    exact_selection = _normalize_exact_channel_values(selected_channel_values)
    if exact_selection is not None:
        if not any(exact_selection.values()):
            raise ValueError(f"{filename}: selecciona al menos un contenido de canal.")
        for column in channel_columns:
            allowed = exact_selection.get(column, set())
            if allowed:
                keep_md |= frame[column].apply(column_key).isin(allowed)
    else:
        for column in channel_columns:
            keep_md |= frame[column].apply(
                lambda value: channel_matches_selection(value, selected)
            )
    removed_channel = int((~keep_md).sum())
    if removed_channel:
        warnings.append(f"{removed_channel} filas fuera de los canales seleccionados")
    frame = frame.loc[keep_md].copy()
    display = pd.Series(None, index=frame.index, dtype="object")
    for column in channel_columns:
        raw = frame[column]
        usable = raw.notna() & raw.astype("string").str.strip().ne("")
        selected_here = (
            raw.apply(column_key).isin(exact_selection.get(column, set()))
            if exact_selection is not None
            else raw.apply(lambda value: channel_matches_selection(value, selected))
        )
        display = display.where(
            display.notna() | ~usable | ~selected_here, raw
        )
    frame["canal"] = display.apply(channel_display)

    before_invalid = len(frame)
    frame = frame[
        frame["fecha_laboral"].notna()
        & frame["cu"].notna()
        & (frame["volumen_usd"].fillna(0) > 0)
    ].copy()
    invalid = before_invalid - len(frame)
    if invalid:
        warnings.append(f"{invalid} filas inválidas")
    if frame.empty:
        raise ValueError(
            f"{filename}: no quedaron operaciones válidas para los canales seleccionados."
        )

    frame = normalize_products_and_pairs(frame).reset_index(drop=True)
    return NormalizedSource(
        frame=frame,
        source_rows=source_rows,
        detected_schema=detected_schema,
        header_row=header_row,
        sheet_name=sheet_name,
        warnings=warnings,
    )


def _normalize_exact_channel_values(values: object) -> dict[str, set[str]] | None:
    if values is None:
        return None
    if not isinstance(values, dict):
        raise ValueError("La selección de contenidos de canal no es válida.")
    return {
        field: {
            column_key(value) for value in (values.get(field) or [])
            if column_key(value)
        }
        for field in CHANNEL_FIELDS
    }


def ensure_channel_source_columns(
    frame: pd.DataFrame, effective_schema: str
) -> tuple[pd.DataFrame, dict[str, dict]]:
    """Canoniza las fuentes de canal conservando columna y método de detección."""
    output = frame.copy()
    source_positions = output.attrs.get("source_column_positions", {})
    sources: dict[str, dict] = {}
    renames: dict[object, str] = {}
    for field, keys in CHANNEL_SOURCE_ALIASES.items():
        normalized_keys = {column_key(key) for key in keys}
        matches = [
            (index, column) for index, column in enumerate(output.columns)
            if column_key(column) in normalized_keys
        ]
        if matches:
            index, column = matches[0]
            source_index = int(source_positions.get(column, index))
            renames[column] = field
            sources[field] = {
                "sourceColumn": str(column),
                "columnLetter": get_column_letter(source_index + 1),
                "detectedBy": "header",
            }

    for field, index in SCHEMA_CHANNEL_POSITIONS.get(effective_schema, ()):
        if field in sources:
            continue
        candidates = [
            column for current_index, column in enumerate(output.columns)
            if int(source_positions.get(column, current_index)) == index
        ]
        if not candidates:
            continue
        column = candidates[0]
        # No pisar una columna que ya fue asignada a otra fuente canónica.
        if column in renames:
            continue
        renames[column] = field
        sources[field] = {
            "sourceColumn": str(column),
            "columnLetter": get_column_letter(index + 1),
            "detectedBy": f"posición {effective_schema}",
        }
    if renames:
        output = output.rename(columns=renames)
    return output, sources


def load_best_table(content: bytes, filename: str) -> tuple[pd.DataFrame, str, int]:
    lower = filename.lower()
    if lower.endswith(".csv"):
        return load_csv(content)
    if not lower.endswith((".xlsx", ".xls", ".xlsm")):
        raise ValueError(f"{filename}: formato no soportado. Usa .xlsx, .xls, .xlsm o .csv.")
    try:
        book = pd.ExcelFile(BytesIO(content))
    except Exception as exc:
        raise ValueError(f"{filename}: no se pudo abrir el Excel ({exc}).") from exc

    best: tuple[int, pd.DataFrame, str, int] | None = None
    for sheet_name in book.sheet_names:
        try:
            preview = book.parse(sheet_name=sheet_name, header=None, nrows=20)
            header_row, score = find_header_row(preview)
            frame = book.parse(sheet_name=sheet_name, header=header_row)
            candidate = (score, frame, str(sheet_name), header_row)
            if best is None or candidate[0] > best[0]:
                best = candidate
        except Exception:
            continue
    if best is None:
        raise ValueError(f"{filename}: no se encontró una hoja legible.")
    _, frame, sheet_name, header_row = best
    return clean_raw_frame(frame), sheet_name, header_row


def load_csv(content: bytes) -> tuple[pd.DataFrame, str, int]:
    best: tuple[int, pd.DataFrame, int] | None = None
    for encoding in ("utf-8-sig", "latin-1", "cp1252"):
        for separator in (",", ";", "\t", "|"):
            try:
                preview = pd.read_csv(
                    BytesIO(content), sep=separator, encoding=encoding,
                    header=None, nrows=20, dtype=str,
                )
                if preview.shape[1] < 3:
                    continue
                header_row, score = find_header_row(preview)
                frame = pd.read_csv(
                    BytesIO(content), sep=separator, encoding=encoding,
                    header=header_row, decimal="," if separator == ";" else ".",
                )
                candidate = (score, frame, header_row)
                if best is None or candidate[0] > best[0]:
                    best = candidate
            except Exception:
                continue
    if best is None:
        raise ValueError("No se pudo leer el CSV. Prueba guardándolo como .xlsx.")
    _, frame, header_row = best
    return clean_raw_frame(frame), "CSV", header_row


def find_header_row(preview: pd.DataFrame) -> tuple[int, int]:
    best_row, best_score = 0, -1
    known = set(COLUMN_MAP)
    for index, row in preview.iterrows():
        keys = {column_key(value) for value in row.tolist() if pd.notna(value)}
        score = len(keys & known)
        if score > best_score:
            best_row, best_score = int(index), score
    return best_row, best_score


def clean_raw_frame(frame: pd.DataFrame) -> pd.DataFrame:
    source_positions = {column: index for index, column in enumerate(frame.columns)}
    frame = frame.dropna(axis=0, how="all").dropna(axis=1, how="all")
    frame = frame.loc[:, ~frame.columns.duplicated(keep="first")]
    frame = frame.reset_index(drop=True)
    frame.attrs["source_column_positions"] = {
        column: source_positions[column]
        for column in frame.columns if column in source_positions
    }
    return frame


def rename_columns(frame: pd.DataFrame, warnings: list[str]) -> pd.DataFrame:
    renamed = frame.rename(columns={c: COLUMN_MAP.get(column_key(c), c) for c in frame.columns})
    if renamed.columns.duplicated().any():
        keep_indexes: list[int] = []
        chosen: dict[str, int] = {}
        for index, name in enumerate(renamed.columns):
            non_null = int(renamed.iloc[:, index].notna().sum())
            if name not in chosen:
                chosen[name] = index
                keep_indexes.append(index)
            elif non_null > int(renamed.iloc[:, chosen[name]].notna().sum()):
                keep_indexes[keep_indexes.index(chosen[name])] = index
                chosen[name] = index
        renamed = renamed.iloc[:, sorted(keep_indexes)]
        warnings.append("Se resolvieron columnas equivalentes duplicadas")
    return renamed


def coerce_types(frame: pd.DataFrame, warnings: list[str]) -> pd.DataFrame:
    frame = frame.copy()
    frame["fecha_laboral"] = parse_dates(frame["fecha_laboral"])
    for column in (
        "volumen_usd", "volumen_div", "spread", "rof", "usd_pen",
        "usd_pen_tr", "div_usd", "div_usd_tr",
    ):
        if column in frame:
            frame[column] = parse_numbers(frame[column])
    for column in frame.select_dtypes(include=["object", "string"]).columns:
        frame[column] = frame[column].astype("string").str.strip().replace({"": pd.NA})
    frame["cu"] = frame["cu"].apply(format_cu)
    return frame


def parse_dates(values: pd.Series) -> pd.Series:
    text = values.astype(str).str.strip()
    iso = text.str.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}", na=False)
    result = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
    if iso.any():
        result.loc[iso] = pd.to_datetime(
            values.loc[iso],
            errors="coerce",
            dayfirst=False,
            format="mixed",
        )
    if (~iso).any():
        result.loc[~iso] = pd.to_datetime(
            values.loc[~iso],
            errors="coerce",
            dayfirst=True,
            format="mixed",
        )
    return result


def parse_numbers(values: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(values):
        return pd.to_numeric(values, errors="coerce")
    raw = values.astype(str).str.strip()
    # Negativo contable: (150) es -150, no 150.
    accounting_negative = raw.str.match(r"^\(.*\)$", na=False)
    text = raw.str.replace(r"[^0-9,.-]", "", regex=True)
    european = text.str.match(r"^-?\d{1,3}(?:\.\d{3})+(?:,\d+)?$", na=False)
    text.loc[european] = text.loc[european].str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    text.loc[~european] = text.loc[~european].str.replace(",", "", regex=False)
    numbers = pd.to_numeric(text, errors="coerce")
    return numbers.mask(accounting_negative & numbers.gt(0), -numbers)


def format_cu(value):
    if pd.isna(value):
        return None
    text = str(value).strip()
    if text.endswith(".0"):
        text = text[:-2]
    return text.zfill(10)[-10:] if text.isdigit() else text or None


def normalize_products_and_pairs(frame: pd.DataFrame) -> pd.DataFrame:
    if "producto" in frame:
        products = frame["producto"].astype("string").str.strip().str.lower()
        mapping = {
            "spot": "Spot", "fx spot": "Spot", "trading": "Spot",
            "forward": "Forward", "fx forward": "Forward", "swap": "Swap",
        }
        frame["producto"] = products.map(mapping).fillna(frame["producto"])
        frame = frame[~products.isin({"opciones", "irs", "ndf"}).fillna(False)]
    if "moneda" in frame:
        frame["moneda"] = frame["moneda"].apply(
            lambda v: "EUR/PEN" if "EUR" in str(v).upper() else "USD/PEN"
        )
    return frame


def detect_schema(columns) -> str:
    keys = {column_key(c) for c in columns}
    inmobiliaria_hits = keys & INMOBILIARIA_MARKERS
    if {"feclaboral", "cliente", "grupo economico", "codunico"}.issubset(keys) and len(inmobiliaria_hits) >= 8:
        return "banca_negocio_real_estate"
    if len(keys & INSTITUCIONAL_MARKERS) >= 3:
        return "banca_institucional"
    if len(keys & CORPO_MARKERS) >= 2:
        return "banca_corpo"
    if len(keys & EMPRESA_MARKERS) >= 2:
        return "banca_empresa"
    negocio_unique = {
        "canal de atencion", "fecha cam", "num ope", "tipo transaccion"
    }
    if len(keys & NEGOCIO_MARKERS) >= 2 and keys & negocio_unique:
        return "banca_negocio"
    return "empresa_corporativa"


def validate_schema_choice(filename: str, requested: str, detected: str) -> None:
    """Rechaza conflictos claros sin bloquear el rescate posicional manual.

    La detección genérica puede ser consecuencia de encabezados dañados; en ese
    único caso se respeta la banca elegida por el usuario y se usan sus letras.
    """
    if requested == "auto" or requested == detected:
        return
    if detected == "empresa_corporativa" and requested != "empresa_corporativa":
        return
    raise ValueError(
        f"{filename}: el formato seleccionado es {SCHEMA_LABELS.get(requested, requested)}, "
        f"pero las columnas corresponden a {SCHEMA_LABELS.get(detected, detected)}. "
        "Usa Detección automática o selecciona la banca correcta."
    )


def suggest_portfolio(filename: str) -> str:
    key = column_key(filename)
    if "inmobiliaria" in key or ("real" in key and "estate" in key):
        return "real_estate"
    if "negocio" in key:
        return "banca_negocio"
    if "corpo" in key:
        return "corporativa"
    if "institucional" in key:
        return "institucional"
    if "vpc" in key:
        return "vpc"
    if "empresa" in key:
        return "empresa"
    return "otra"


def column_key(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-zA-Z0-9]+", " ", text).strip().lower()
    return re.sub(r"\s+", " ", text)


def normalize_channel(value: object) -> str:
    return column_key(value).upper()


def is_md_channel(value: str) -> bool:
    tokens = set(value.split())
    return value == "MD" or "MD" in tokens or "MESA DE DINERO" in value


def build_workbook(consolidated: pd.DataFrame, summaries: list[dict], totals: dict) -> bytes:
    output = BytesIO()
    workbook = Workbook(write_only=True)
    consolidated_sheet = workbook.create_sheet("Consolidado")
    consolidated_sheet.freeze_panes = "A2"
    set_widths(consolidated_sheet, consolidated)
    append_header(consolidated_sheet, list(consolidated.columns))
    for row in consolidated.itertuples(index=False, name=None):
        consolidated_sheet.append([excel_value(value) for value in row])
    if len(consolidated.columns):
        last = get_column_letter(len(consolidated.columns))
        consolidated_sheet.auto_filter.ref = f"A1:{last}{len(consolidated) + 1}"

    summary_frame = pd.DataFrame(summaries)
    summary_sheet = workbook.create_sheet("Resumen")
    append_header(summary_sheet, list(totals.keys()))
    summary_sheet.append(list(totals.values()))
    summary_sheet.append([])
    append_header(summary_sheet, list(summary_frame.columns))
    for row in summary_frame.itertuples(index=False, name=None):
        summary_sheet.append([excel_value(value) for value in row])
    set_widths(summary_sheet, summary_frame)
    workbook.save(output)
    return output.getvalue()


def append_header(sheet, headers: list[str]) -> None:
    cells = []
    for header in headers:
        cell = WriteOnlyCell(sheet, value=header)
        cell.fill = PatternFill("solid", fgColor="038539")
        cell.font = Font(color="FFFFFF", bold=True, size=9)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cells.append(cell)
    sheet.append(cells)


def set_widths(sheet, frame: pd.DataFrame) -> None:
    for index, column in enumerate(frame.columns, 1):
        sample = [str(column), *[str(v) for v in frame[column].head(200).dropna().tolist()]]
        sheet.column_dimensions[get_column_letter(index)].width = min(max(max(map(len, sample), default=10) + 2, 12), 42)


def excel_value(value):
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
            return value
    return value
