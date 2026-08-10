"""pipeline/clean.py — DataFrame crudo → columnas canónicas, tipos correctos."""

from __future__ import annotations
import logging
import re
import unicodedata

import pandas as pd

from kyo.operations.domain import catalog
from kyo.operations.domain.models import CleanResult, IngestResult

logger = logging.getLogger("kyo.clean")


SCHEMA_AUTO = "auto"
SCHEMA_EMPRESA = "empresa_corporativa"
SCHEMA_NEGOCIO = "banca_negocio"
SCHEMA_NEGOCIO_REAL_ESTATE = "banca_negocio_real_estate"
SCHEMA_CORPO = "banca_corpo"
SCHEMA_EMPRESA_DETALLE = "banca_empresa"
SCHEMA_INSTITUCIONAL = "banca_institucional"
VALID_SCHEMA_HINTS = {
    SCHEMA_AUTO,
    SCHEMA_EMPRESA,
    SCHEMA_NEGOCIO,
    SCHEMA_NEGOCIO_REAL_ESTATE,
    SCHEMA_CORPO,
    SCHEMA_EMPRESA_DETALLE,
    SCHEMA_INSTITUCIONAL,
}

BANCA_NEGOCIO_SIGNATURE = {
    "fecha laboral", "nombre cliente", "doc / ruc", "cu", "moneda",
    "tipo ope", "canal de atencion", "ticket", "spread", "volumen usd",
    "rof", "usd/pen", "usd/pentr", "div/usd", "volumen div",
    "trader", "nivel 1", "nivel 2", "nivel 3", "ejecutivo",
    "cod murex", "num ope", "fecha cam", "hora", "tipo transaccion",
}

BANCA_NEGOCIO_MARKERS = {
    "doc / ruc", "canal de atencion", "cod murex", "num ope",
    "fecha cam", "tipo transaccion", "nivel 1", "nivel 2", "nivel 3",
}

BANCA_NEGOCIO_REAL_ESTATE_MARKERS = {
    "feclaboral", "sectorista", "cliente", "grupo economico", "codunico",
    "num_doc", "cangen", "canal", "tipo_op", "utilidad", "monto_usd",
    "codoperacion", "num_op", "producto", "spread", "flag",
}

BANCA_INSTITUCIONAL_MARKERS = {"oficina", "sectorista", "structure"}
BANCA_CORPO_MARKERS = {"typology_group", "sectorista", "trader cartera actual"}
BANCA_EMPRESA_MARKERS = {
    "nivel 3", "ejecutivo", "trader de la cartera actual",
}


def normalize(ingest: IngestResult, schema_hint: str | None = SCHEMA_AUTO) -> CleanResult:
    df = ingest.df.copy()
    warnings: list[str] = []
    requested_schema = _normalize_schema_hint(schema_hint)
    detected_schema, schema_confidence = _detect_schema(df.columns)
    effective_schema = detected_schema if requested_schema == SCHEMA_AUTO else requested_schema
    _validate_schema_hint(requested_schema, detected_schema, schema_confidence, df.columns)

    df, missing = _rename_columns(df, warnings)
    df = _apply_schema_roles(df, effective_schema)
    df = _repair_mojibake(df)
    df = _coerce_types(df, warnings)
    df, channel_dropped = _filter_md_channel(df, warnings)
    rows_after_channel_filter = len(df)
    df = _normalize_products(df)
    df = _normalize_pairs(df)
    before_invalid = len(df)
    df = _drop_invalid(df, warnings)
    invalid_dropped = before_invalid - len(df)

    date_range = _date_range(df)
    meta = {
        "source_rows": ingest.row_count,
        "clean_rows": len(df),
        "rows_after_channel_filter": rows_after_channel_filter,
        "dropped_non_md_channel": channel_dropped,
        "dropped_invalid_rows": invalid_dropped,
        "warnings": warnings,
        "missing_columns": missing,
        "requested_schema": requested_schema,
        "detected_schema": detected_schema,
        "effective_schema": effective_schema,
        "schema_confidence": schema_confidence,
        "date_range": date_range,
        "latest_date": date_range[1] if date_range else None,
    }

    return CleanResult(
        df=df,
        warnings=warnings,
        missing_columns=missing,
        row_count=len(df),
        date_range=date_range,
        traders=sorted(df["trader"].dropna().unique().tolist()) if "trader" in df else [],
        carteras=sorted(df["cartera"].dropna().unique().tolist()) if "cartera" in df else [],
        meta=meta,
    )


# ------------------------------------------------------------------

# El export del libro corrompe las vocales acentuadas/Ñ de la columna Nombre Cliente
# (COMPA¬IA → COMPAÑIA, DäLARES → DÓLARES, PER§ → PERÚ, L¥NEA → LÍNEA,
#  EL©CTRICA → ELÉCTRICA, N¿ → N°). Estos glifos no aparecen legítimamente en
# razones sociales peruanas en mayúsculas, así que el reemplazo es seguro.
_MOJIBAKE_MAP = str.maketrans({"¬": "Ñ", "ä": "Ó", "§": "Ú", "¥": "Í", "©": "É", "¿": "°"})


def _repair_mojibake(df: pd.DataFrame) -> pd.DataFrame:
    text_cols = [
        c for c in (
            "nombre_cliente", "grupo_economico", "cliente_legal", "cartera",
            "ejecutivo",
        ) if c in df.columns
    ]
    for col in text_cols:
        df[col] = df[col].apply(lambda v: v.translate(_MOJIBAKE_MAP) if isinstance(v, str) else v)
    return df


def _column_key(col: object) -> str:
    text = unicodedata.normalize("NFKD", str(col)).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"\s+", " ", text.replace("\n", " ")).strip().lower()
    return text


def _detect_schema(columns) -> tuple[str, float]:
    keys = {_column_key(c) for c in columns}
    real_estate_hits = keys & BANCA_NEGOCIO_REAL_ESTATE_MARKERS
    if {
        "grupo economico", "codunico", "monto_usd", "codoperacion"
    }.issubset(keys) and len(real_estate_hits) >= 8:
        return SCHEMA_NEGOCIO_REAL_ESTATE, round(
            len(real_estate_hits) / len(BANCA_NEGOCIO_REAL_ESTATE_MARKERS), 3
        )
    if len(keys & BANCA_INSTITUCIONAL_MARKERS) >= 3:
        return SCHEMA_INSTITUCIONAL, 1.0
    if (
        "typology_group" in keys
        and len(keys & BANCA_CORPO_MARKERS) >= 2
    ):
        return SCHEMA_CORPO, round(len(keys & BANCA_CORPO_MARKERS) / 3, 3)
    if (
        "trader de la cartera actual" in keys
        and len(keys & BANCA_EMPRESA_MARKERS) >= 2
    ):
        return SCHEMA_EMPRESA_DETALLE, round(len(keys & BANCA_EMPRESA_MARKERS) / 3, 3)
    hits = len(keys & BANCA_NEGOCIO_SIGNATURE)
    confidence = hits / max(len(BANCA_NEGOCIO_SIGNATURE), 1)
    has_unique_markers = bool(keys & {"doc / ruc", "fecha cam", "cod murex", "num ope", "tipo transaccion"})
    if confidence >= 0.55 and has_unique_markers:
        return "banca_negocio", round(confidence, 3)
    return "empresa_corporativa", round(confidence, 3)


def _normalize_schema_hint(schema_hint: str | None) -> str:
    key = _column_key(schema_hint or SCHEMA_AUTO).replace(" ", "_")
    aliases = {
        "": SCHEMA_AUTO,
        "auto": SCHEMA_AUTO,
        "automatico": SCHEMA_AUTO,
        "automático": SCHEMA_AUTO,
        "empresa": SCHEMA_EMPRESA,
        "corporativa": SCHEMA_EMPRESA,
        "empresa_corporativa": SCHEMA_EMPRESA,
        "banca_empresa": SCHEMA_EMPRESA_DETALLE,
        "banca_corporativa": SCHEMA_EMPRESA,
        "corpo": SCHEMA_CORPO,
        "banca_corpo": SCHEMA_CORPO,
        "empresa_detalle": SCHEMA_EMPRESA_DETALLE,
        "institucional": SCHEMA_INSTITUCIONAL,
        "banca_institucional": SCHEMA_INSTITUCIONAL,
        "negocio": SCHEMA_NEGOCIO,
        "banca_negocio": SCHEMA_NEGOCIO,
        "negocio_real_estate": SCHEMA_NEGOCIO_REAL_ESTATE,
        "banca_negocio_real_estate": SCHEMA_NEGOCIO_REAL_ESTATE,
        "real_estate": SCHEMA_NEGOCIO_REAL_ESTATE,
        "realestate": SCHEMA_NEGOCIO_REAL_ESTATE,
    }
    if key not in aliases:
        raise ValueError(f"Formato de archivo no soportado: {schema_hint}")
    return aliases[key]


def _validate_schema_hint(requested_schema: str, detected_schema: str, confidence: float, columns) -> None:
    if requested_schema == SCHEMA_AUTO:
        return
    keys = {_column_key(c) for c in columns}
    negocio_hits = keys & BANCA_NEGOCIO_MARKERS
    if requested_schema == SCHEMA_NEGOCIO and len(negocio_hits) < 2:
        missing = sorted(BANCA_NEGOCIO_MARKERS - keys)[:5]
        raise ValueError(
            "El archivo no parece ser Banca Negocio. "
            f"Faltan marcadores como: {', '.join(missing)}"
        )
    if requested_schema == SCHEMA_EMPRESA and detected_schema == SCHEMA_NEGOCIO and confidence >= 0.55:
        raise ValueError(
            "El archivo parece ser Banca Negocio, pero se seleccionó Empresa / Corporativa. "
            "Cambia el formato a Auto o Banca Negocio."
        )
    explicit = {
        SCHEMA_CORPO, SCHEMA_EMPRESA_DETALLE, SCHEMA_INSTITUCIONAL,
        SCHEMA_NEGOCIO_REAL_ESTATE,
    }
    if requested_schema in explicit and detected_schema != requested_schema:
        raise ValueError(
            f"El archivo parece ser {detected_schema}, pero se seleccionó "
            f"{requested_schema}. Usa Auto o revisa las columnas."
        )


def _apply_schema_roles(df: pd.DataFrame, schema: str) -> pd.DataFrame:
    """Resuelve campos cuyo rol depende de la banca."""
    if schema == SCHEMA_INSTITUCIONAL and "ejecutivo" in df.columns:
        if "trader" not in df.columns:
            df["trader"] = df["ejecutivo"]
        else:
            df["trader"] = df["trader"].where(df["trader"].notna(), df["ejecutivo"])
    if schema == SCHEMA_NEGOCIO_REAL_ESTATE:
        # En Real Estate CLIENTE es la sociedad operativa, mientras que el
        # agrupador comercial principal es GRUPO ECONOMICO. Ambos se conservan.
        if "nombre_cliente" in df.columns:
            df["cliente_legal"] = df["nombre_cliente"]
        if "grupo_economico" in df.columns:
            df["nombre_cliente"] = df["grupo_economico"]
        if "ejecutivo" in df.columns:
            if "trader" not in df.columns:
                df["trader"] = df["ejecutivo"]
            else:
                df["trader"] = df["trader"].where(
                    df["trader"].notna(), df["ejecutivo"]
                )
        if "cartera" not in df.columns:
            df["cartera"] = "REAL ESTATE"
        else:
            df["cartera"] = df["cartera"].fillna("REAL ESTATE")
    return df


def _rename_columns(df: pd.DataFrame, warnings: list[str]) -> tuple[pd.DataFrame, list[str]]:
    rename = {}
    column_map = {_column_key(k): v for k, v in catalog.COLUMN_MAP.items()}
    for col in df.columns:
        key = _column_key(col)
        if key in column_map:
            rename[col] = column_map[key]
    df = df.rename(columns=rename)

    # Varias columnas del Excel pueden mapear al mismo nombre canónico
    # (p.ej. "Trader Cartera Actual" + "Nivel 1" → "cartera"). Quedarnos con
    # la que tenga más datos para evitar columnas duplicadas (df[col] → DataFrame).
    if df.columns.duplicated().any():
        keep_idx = []
        seen: dict[str, int] = {}
        for i, name in enumerate(df.columns):
            non_null = int(df.iloc[:, i].notna().sum())
            if name not in seen:
                seen[name] = i
                keep_idx.append(i)
            elif non_null > int(df.iloc[:, seen[name]].notna().sum()):
                # Reemplazar la elegida por esta (tiene más datos)
                keep_idx[keep_idx.index(seen[name])] = i
                seen[name] = i
        dropped = [c for j, c in enumerate(df.columns) if j not in keep_idx]
        if dropped:
            warnings.append(f"Columnas canónicas duplicadas resueltas: {sorted(set(dropped))}")
        df = df.iloc[:, sorted(keep_idx)]

    required = {"fecha_laboral", "cu", "volumen_usd", "spread", "canal"}
    missing = [c for c in required if c not in df.columns]
    if missing:
        warnings.append(f"Columnas requeridas ausentes: {missing}")
    return df, missing


def _coerce_types(df: pd.DataFrame, warnings: list[str]) -> pd.DataFrame:
    if "fecha_laboral" in df.columns:
        df["fecha_laboral"] = _parse_mixed_dates(df["fecha_laboral"])
        bad = df["fecha_laboral"].isna().sum()
        if bad:
            warnings.append(f"{bad} filas con fecha inválida eliminadas")

    for col in (
        "volumen_usd", "volumen_div", "spread", "rof", "usd_pen",
        "usd_pen_tr", "div_usd", "div_usd_tr",
    ):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    str_cols = [
        col for col in df.columns
        if pd.api.types.is_object_dtype(df[col]) or pd.api.types.is_string_dtype(df[col])
    ]
    for col in str_cols:
        df[col] = df[col].astype(str).str.strip().replace({"nan": None, "None": None, "": None})

    # Estándar único del proyecto: CU de 10 dígitos.
    if "cu" in df.columns:
        def _fmt_cu(v):
            if v is None or str(v) in ("None", "nan", ""):
                return None
            s = str(v).strip()
            # Quitar decimales si es entero flotante ("60657.0" → "60657")
            if s.endswith(".0"):
                s = s[:-2]
            if s.isdigit():
                s = s.zfill(10)[-10:]
            return s
        df["cu"] = df["cu"].apply(_fmt_cu)
    return df


def _parse_mixed_dates(values: pd.Series) -> pd.Series:
    text = values.astype(str).str.strip()
    iso_mask = text.str.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:\s|T|$)", na=False)
    out = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
    if iso_mask.any():
        out.loc[iso_mask] = pd.to_datetime(
            values.loc[iso_mask],
            errors="coerce",
            dayfirst=False,
            format="mixed",
        )
    if (~iso_mask).any():
        out.loc[~iso_mask] = pd.to_datetime(
            values.loc[~iso_mask],
            errors="coerce",
            dayfirst=True,
            format="mixed",
        )
    return out


def _normalize_products(df: pd.DataFrame) -> pd.DataFrame:
    if "producto" not in df.columns:
        return df
    product_text = df["producto"].astype("string").str.strip().str.lower()
    product_map = {
        "spot": "Spot", "fx spot": "Spot",
        "forward": "Forward", "fx forward": "Forward",
        "swap": "Swap",
        # "TRADING" en este libro son operaciones spot USD/PEN (liquidación inmediata,
        # con spread y TC transado). Se tratan como Spot en toda la app.
        "trading": "Spot",
    }
    original = df["producto"].where(df["producto"].notna(), "Spot")
    df["producto"] = product_text.map(product_map).fillna(original)
    excluded = {p.lower() for p in catalog.EXCLUDED_PRODUCTS}
    keep = ~df["producto"].astype("string").str.strip().str.lower().isin(excluded).fillna(False)
    return df[keep].reset_index(drop=True)


def _filter_md_channel(df: pd.DataFrame, warnings: list[str]) -> tuple[pd.DataFrame, int]:
    channel_columns = [
        column for column in ("canal", "canal_atencion") if column in df.columns
    ]
    if not channel_columns:
        warnings.append(
            "No se pudo filtrar por MD porque no existe Canal ni Canal de Atención"
        )
        return df, 0
    before = len(df)
    keep = pd.Series(False, index=df.index)
    for column in channel_columns:
        keep |= df[column].apply(_channel_key).apply(_is_md_channel)
    dropped = int(before - keep.sum())
    if dropped:
        warnings.append(f"{dropped} filas descartadas por canal distinto de MD")
    df = df[keep].copy()
    if len(df):
        df["canal"] = "Mesa de dinero"
    return df.reset_index(drop=True), dropped


def _channel_key(value: object) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^A-Za-z0-9]+", " ", text).strip().upper()
    return re.sub(r"\s+", " ", text)


def _is_md_channel(key: str) -> bool:
    if not key:
        return False
    tokens = set(key.split())
    return key == "MD" or "MD" in tokens or "MESA DE DINERO" in key


def _normalize_pairs(df: pd.DataFrame) -> pd.DataFrame:
    if "moneda" not in df.columns:
        return df
    def _map(val):
        if not val or str(val) in ("None", "nan"):
            return "USD/PEN"
        v = str(val).upper()
        if "EUR" in v: return "EUR/PEN"
        return "USD/PEN"
    df["moneda"] = df["moneda"].apply(_map)
    return df


def _drop_invalid(df: pd.DataFrame, warnings: list[str]) -> pd.DataFrame:
    n0 = len(df)
    for col in ("fecha_laboral", "cu"):
        if col in df.columns:
            df = df[df[col].notna()]
    if "volumen_usd" in df.columns:
        df = df[df["volumen_usd"].fillna(0) > 0]
    dropped = n0 - len(df)
    if dropped:
        warnings.append(f"{dropped} filas inválidas eliminadas")
    return df.reset_index(drop=True)


def _date_range(df: pd.DataFrame) -> tuple[str, str] | None:
    if "fecha_laboral" not in df.columns:
        return None
    dates = df["fecha_laboral"].dropna()
    if dates.empty:
        return None
    return (dates.min().date().isoformat(), dates.max().date().isoformat())
