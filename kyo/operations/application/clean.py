"""pipeline/clean.py — DataFrame crudo → columnas canónicas, tipos correctos."""

from __future__ import annotations
import logging
import re
import unicodedata

import pandas as pd

from kyo.operations.domain import catalog
from kyo.operations.domain.models import CleanResult, IngestResult
from kyo.shared.domain.channel import (
    channel_display,
    channel_key,
    channel_matches_selection,
    is_mesa_channel,
    normalize_channel_selection,
)
from kyo.shared.domain.fx import (
    currency_code,
    display_from_canonical,
    infer_canonical_rate,
    market_pair,
    quote_convention,
)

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

CHANNEL_FIELDS = ("canal", "canal_atencion", "canal_general")
CHANNEL_SOURCE_ALIASES = {
    "canal": {"canal", "canal operacion", "canal de operacion"},
    "canal_atencion": {"canal de atencion", "canal atencion"},
    "canal_general": {"cangen", "canal general", "canal gen"},
}
SCHEMA_CHANNEL_POSITIONS = {
    SCHEMA_EMPRESA: (("canal", 8),),
    SCHEMA_EMPRESA_DETALLE: (("canal", 14),),
    SCHEMA_CORPO: (("canal", 14),),
    SCHEMA_INSTITUCIONAL: (("canal", 14),),
    SCHEMA_NEGOCIO: (("canal", 6), ("canal_atencion", 7)),
}


def normalize(
    ingest: IngestResult,
    schema_hint: str | None = SCHEMA_AUTO,
    selected_channels: object = None,
) -> CleanResult:
    df = ingest.df.copy()
    warnings: list[str] = []
    requested_schema = _normalize_schema_hint(schema_hint)
    detected_schema, schema_confidence = _detect_schema(df.columns)
    effective_schema = detected_schema if requested_schema == SCHEMA_AUTO else requested_schema
    _validate_schema_hint(requested_schema, detected_schema, schema_confidence, df.columns)

    df = _ensure_channel_source_columns(df, effective_schema)
    df, missing = _rename_columns(df, warnings)
    df = _apply_schema_roles(df, effective_schema)
    df = _repair_mojibake(df)
    df = _coerce_types(df, warnings)
    channel_selection = normalize_channel_selection(selected_channels)
    df, channel_dropped = _filter_channels(df, warnings, channel_selection)
    rows_after_channel_filter = len(df)
    df = _normalize_products(df)
    df = _normalize_pairs(df)
    df = _derive_fx_economics(df, warnings)
    before_invalid = len(df)
    df = _drop_invalid(df, warnings)
    invalid_dropped = before_invalid - len(df)

    date_range = _date_range(df)
    meta = {
        "source_rows": ingest.row_count,
        "clean_rows": len(df),
        "rows_after_channel_filter": rows_after_channel_filter,
        "dropped_non_md_channel": channel_dropped,
        "dropped_unselected_channel": channel_dropped,
        "selected_channels": sorted(channel_selection),
        "dropped_invalid_rows": invalid_dropped,
        "warnings": warnings,
        "missing_columns": missing,
        "requested_schema": requested_schema,
        "detected_schema": detected_schema,
        "effective_schema": effective_schema,
        "schema_confidence": schema_confidence,
        "date_range": date_range,
        "latest_date": date_range[1] if date_range else None,
        "fx_quality": _fx_quality_summary(df),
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
        "inmobiliaria": SCHEMA_NEGOCIO_REAL_ESTATE,
        "banca_inmobiliaria": SCHEMA_NEGOCIO_REAL_ESTATE,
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
        # En Banca Inmobiliaria CLIENTE es la sociedad/proyecto, mientras que el
        # agrupador comercial principal es GRUPO ECONOMICO. Ambos se conservan.
        if "nombre_cliente" in df.columns:
            df["cliente_legal"] = df["nombre_cliente"]
        if "grupo_economico" in df.columns:
            group_text = df["grupo_economico"].astype("string").str.strip()
            valid_group = group_text.notna() & ~group_text.str.lower().isin(
                {"", "0", "0.0", "nan", "none", "null"}
            )
            legal = df.get("cliente_legal", df.get("nombre_cliente"))
            df["nombre_cliente"] = df["grupo_economico"].where(valid_group, legal)
        if "ejecutivo" in df.columns:
            if "trader" not in df.columns:
                df["trader"] = df["ejecutivo"]
            else:
                df["trader"] = df["trader"].where(
                    df["trader"].notna(), df["ejecutivo"]
                )
        df["cartera"] = "BANCA INMOBILIARIA"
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

    # El ROF no es obligatorio (el layout reducido histórico no lo trae), pero
    # perderlo vacía el margen en todas las vistas. Antes desaparecía sin avisar.
    if "rof" not in df.columns:
        warnings.append(
            "El libro no trae una columna ROF reconocible (ROF, ROF PEN, "
            "UTILIDAD…): el margen en PEN quedará vacío en perfiles, "
            "cotizaciones y Cotizador"
        )

    required = {"fecha_laboral", "cu", "volumen_usd", "spread"}
    missing = [c for c in required if c not in df.columns]
    if not any(column in df.columns for column in CHANNEL_FIELDS):
        missing.append("canal/canal_atencion/canal_general")
    if missing:
        warnings.append(f"Columnas requeridas ausentes: {missing}")
    return df, missing


_EMPTY_TEXT = ("", "nan", "none", "nat", "null", "-", "n/a", "na", "s/d")

_NUMERIC_LABELS = {
    "volumen_usd": "Volumen USD", "volumen_div": "Volumen DIV",
    "spread": "Spread", "rof": "ROF", "usd_pen": "USD/PEN",
    "usd_pen_tr": "USD/PENTR", "div_usd": "DIV/USD", "div_usd_tr": "DIV/USDTR",
}


def _parse_money(raw: object) -> float:
    """Rescata un importe que ``pd.to_numeric`` no pudo interpretar.

    Los exports bancarios entregan a veces las cifras como texto: con símbolo
    de moneda (``S/ 1,116.00``), miles en convención US o ES, espacio duro como
    separador, o negativos contables entre paréntesis.
    """
    text = str(raw).strip()
    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1]
    text = re.sub(r"[^\d,.\-]", "", text)
    if not re.search(r"\d", text):
        return float("nan")
    last_comma, last_dot = text.rfind(","), text.rfind(".")
    if last_comma > -1 and last_dot > -1:
        # Con ambos separadores presentes, el de más a la derecha es el decimal.
        if last_comma > last_dot:
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif last_comma > -1:
        # Sólo comas: agrupación de miles si sigue el patrón 1,234,567.
        text = (
            text.replace(",", "")
            if re.fullmatch(r"-?\d{1,3}(,\d{3})+", text)
            else text.replace(",", ".")
        )
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", text):
        text = text.replace(".", "")
    try:
        value = float(text)
    except ValueError:
        return float("nan")
    return -value if negative else value


def _to_number(values: pd.Series) -> pd.Series:
    """Numeriza una columna de importes sin cambiar lo que ya se leía bien.

    Sólo se reinterpretan las celdas que ``pd.to_numeric`` descarta, así que un
    ``3.750`` sigue siendo 3.75 y nunca se confunde con una agrupación de miles.
    """
    if pd.api.types.is_numeric_dtype(values):
        return pd.to_numeric(values, errors="coerce")
    parsed = pd.to_numeric(values, errors="coerce")
    text = values.astype(str).str.strip().str.lower()
    salvageable = parsed.isna() & values.notna() & ~text.isin(_EMPTY_TEXT)
    if salvageable.any():
        parsed.loc[salvageable] = values.loc[salvageable].map(_parse_money)
    return parsed


def _non_empty_mask(values: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(values):
        return values.notna()
    text = values.astype(str).str.strip().str.lower()
    return values.notna() & ~text.isin(_EMPTY_TEXT)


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
            had_value = _non_empty_mask(df[col])
            df[col] = _to_number(df[col])
            # Una celda con contenido que no se puede numerizar desaparece del
            # pipeline en silencio: el margen y el spread se vacían sin señal.
            lost = int((had_value & df[col].isna()).sum())
            if lost:
                warnings.append(
                    f"{lost} filas con {_NUMERIC_LABELS.get(col, col)} no "
                    "numérico: se ignoran en spreads y márgenes"
                )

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


def _filter_channels(
    df: pd.DataFrame,
    warnings: list[str],
    selected_channels: object = None,
) -> tuple[pd.DataFrame, int]:
    selected = normalize_channel_selection(selected_channels)
    channel_columns = [column for column in CHANNEL_FIELDS if column in df.columns]
    if not channel_columns:
        warnings.append(
            "No se pudo filtrar por canal porque no existe Canal, "
            "Canal de Atención ni CANGEN"
        )
        return df, 0
    before = len(df)
    keep = pd.Series(False, index=df.index)
    for column in channel_columns:
        keep |= df[column].apply(
            lambda value: channel_matches_selection(value, selected)
        )
    dropped = int(before - keep.sum())
    if dropped:
        warnings.append(f"{dropped} filas descartadas por canal no seleccionado")
    df = df[keep].copy()
    if len(df):
        display = pd.Series(None, index=df.index, dtype="object")
        for column in channel_columns:
            raw = df[column]
            usable = raw.notna() & raw.astype("string").str.strip().ne("")
            selected_here = raw.apply(
                lambda value: channel_matches_selection(value, selected)
            )
            display = display.where(
                display.notna() | ~usable | ~selected_here, raw
            )
        df["canal"] = display.apply(channel_display)
    return df.reset_index(drop=True), dropped


def _filter_md_channel(df: pd.DataFrame, warnings: list[str]) -> tuple[pd.DataFrame, int]:
    """Compatibilidad para consumidores históricos que filtran únicamente MD."""
    return _filter_channels(df, warnings, {"mesa"})


# Alias conservados para los consumidores/tests historicos; la definicion vive
# en shared/domain porque la comparte la calibracion de aceptacion.
_channel_key = channel_key


def _is_md_channel(key: str) -> bool:
    return is_mesa_channel(key)


def _normalize_pairs(df: pd.DataFrame) -> pd.DataFrame:
    if "moneda" not in df.columns:
        df["moneda_source"] = "USD/PEN"
        df["currency_code"] = "USD"
        df["moneda"] = "USD/PEN"
        df["quote_convention"] = "pen_per_usd"
        return df
    df["moneda_source"] = df["moneda"]
    df["currency_code"] = df["moneda_source"].apply(currency_code)
    df["moneda"] = df["currency_code"].apply(market_pair)
    df["quote_convention"] = df["currency_code"].apply(quote_convention)
    return df


def _ensure_channel_source_columns(df: pd.DataFrame, schema: str) -> pd.DataFrame:
    """Recupera fuentes de canal por encabezado y layout bancario oficial."""
    output = df.copy()
    renames: dict[object, str] = {}
    assigned: set[str] = set()
    for field, aliases in CHANNEL_SOURCE_ALIASES.items():
        matches = [
            column for column in output.columns
            if _column_key(column) in aliases
        ]
        if matches:
            renames[matches[0]] = field
            assigned.add(field)
    for field, index in SCHEMA_CHANNEL_POSITIONS.get(schema, ()):
        if field in assigned or index >= len(output.columns):
            continue
        column = output.columns[index]
        if column in renames:
            continue
        renames[column] = field
        assigned.add(field)
    return output.rename(columns=renames) if renames else output


def _derive_fx_economics(df: pd.DataFrame, warnings: list[str]) -> pd.DataFrame:
    """Añade unidades canónicas sin destruir las columnas recibidas.

    ``spread`` queda como la medida efectiva que consume el pipeline; el valor
    del libro permanece en ``spread_source`` y el recalculado explícito en
    ``spread_bps_economic``.
    """
    df = df.copy()
    source_spread = pd.to_numeric(
        df["spread"] if "spread" in df.columns else pd.Series(index=df.index, dtype=float),
        errors="coerce",
    )
    df["spread_source"] = source_spread
    rof = pd.to_numeric(
        df["rof"] if "rof" in df.columns else pd.Series(index=df.index, dtype=float),
        errors="coerce",
    )
    volume_usd = pd.to_numeric(
        df["volumen_usd"] if "volumen_usd" in df.columns else pd.Series(index=df.index, dtype=float),
        errors="coerce",
    )
    economic = pd.Series(float("nan"), index=df.index, dtype=float)
    economic_mask = rof.ge(0) & volume_usd.gt(0)
    economic.loc[economic_mask] = (
        rof.loc[economic_mask] / volume_usd.loc[economic_mask] * 10_000.0
    )
    df["spread_bps_economic"] = economic
    # En USD/PEN la columna Spread del libro ya está en la unidad canónica del
    # proyecto (ROF PEN por USD ×10.000), así que es el dato bueno y manda en
    # las cuatro bancas. Recalcularla desde ROF sustituía un dato publicado por
    # uno derivado y dejaba sin spread las filas con ROF vacío o negativo.
    # En divisas la columna Spread viene en la convención del par y no es
    # comparable entre monedas: ahí el ROF sobre el volumen es la única medida
    # homogénea, y una fila con ROF inválido se queda sin spread en vez de
    # reutilizar silenciosamente el valor del libro.
    is_divisa_row = df["currency_code"].ne("USD")
    effective = source_spread.where(~is_divisa_row, economic)
    # Formatos sin columna Spread —o con la celda vacía— sólo pueden apoyarse
    # en el ROF; no hay dato de libro que preservar.
    df["spread"] = effective.where(effective.notna(), economic)

    for source, audit in (("div_usd", "div_usd_source"),
                          ("div_usd_tr", "div_usd_tr_source")):
        values = pd.to_numeric(
            df[source] if source in df.columns else pd.Series(index=df.index, dtype=float),
            errors="coerce",
        )
        df[audit] = values

    volume_div = pd.to_numeric(
        df["volumen_div"] if "volumen_div" in df.columns else pd.Series(index=df.index, dtype=float),
        errors="coerce",
    )
    client_canonical = pd.Series(float("nan"), index=df.index, dtype=float)
    valid_amounts = volume_usd.gt(0) & volume_div.gt(0)
    client_canonical.loc[valid_amounts] = (
        volume_usd.loc[valid_amounts] / volume_div.loc[valid_amounts]
    )
    df["client_rate_usd_per_div"] = client_canonical

    desk_rates = []
    orientations = []
    raw_client_canonical = []
    for idx in df.index:
        code = df.at[idx, "currency_code"]
        client = client_canonical.at[idx]
        raw_client, _ = infer_canonical_rate(df.at[idx, "div_usd_source"], code, client)
        desk, orientation = infer_canonical_rate(df.at[idx, "div_usd_tr_source"], code, client)
        raw_client_canonical.append(raw_client)
        desk_rates.append(desk)
        orientations.append(orientation)
    df["div_usd_normalized"] = raw_client_canonical
    df["desk_rate_usd_per_div"] = desk_rates
    df["fx_rate_orientation"] = orientations
    df["client_rate_display"] = [
        display_from_canonical(rate, code)
        for rate, code in zip(client_canonical, df["currency_code"])
    ]
    df["desk_rate_display"] = [
        display_from_canonical(rate, code)
        for rate, code in zip(df["desk_rate_usd_per_div"], df["currency_code"])
    ]

    usd_pen = pd.to_numeric(
        df["usd_pen"] if "usd_pen" in df.columns else pd.Series(index=df.index, dtype=float),
        errors="coerce",
    )
    usd_pen_tr = pd.to_numeric(
        df["usd_pen_tr"] if "usd_pen_tr" in df.columns else pd.Series(index=df.index, dtype=float),
        errors="coerce",
    )
    mixed_leg = is_divisa_row & usd_pen.gt(0) & usd_pen_tr.gt(0)
    df["mixed_leg"] = mixed_leg.fillna(False)

    flags = []
    client_rate_mismatch = pd.Series(False, index=df.index, dtype=bool)
    for idx in df.index:
        row_flags = []
        if not volume_usd.at[idx] > 0:
            row_flags.append("invalid_volume_usd")
        if is_divisa_row.at[idx] and not volume_div.at[idx] > 0:
            row_flags.append("invalid_volume_div")
        if pd.notna(rof.at[idx]) and rof.at[idx] < 0:
            row_flags.append("negative_rof")
        if pd.isna(economic.at[idx]):
            row_flags.append("economic_spread_unavailable")
        if is_divisa_row.at[idx] and not pd.notna(df.at[idx, "desk_rate_usd_per_div"]):
            row_flags.append("invalid_div_usd_tr")
        if mixed_leg.at[idx]:
            row_flags.append("mixed_leg")
        raw_normalized = df.at[idx, "div_usd_normalized"]
        canonical = client_canonical.at[idx]
        if (
            is_divisa_row.at[idx] and pd.notna(raw_normalized) and pd.notna(canonical)
            and canonical > 0 and abs(raw_normalized / canonical - 1.0) > 0.01
        ):
            row_flags.append("client_rate_mismatch")
            client_rate_mismatch.at[idx] = True
        flags.append(",".join(row_flags))
    df["fx_quality_flags"] = flags

    # Los detalles de Banca Empresa rotulan las operaciones multimoneda como
    # ``DIVISAS``. Comercialmente pertenecen al motor Spot; se conserva el
    # producto original para auditoría y solo se normaliza la familia aquí.
    spot = (
        df.get("producto", pd.Series("Spot", index=df.index))
        .astype(str).str.strip().str.lower()
        .isin(("spot", "trading", "divisas"))
    )
    valid_spread = economic.gt(0) & ~mixed_leg.fillna(False)
    valid_rate = (
        valid_spread & client_canonical.gt(0)
        & pd.to_numeric(df["desk_rate_usd_per_div"], errors="coerce").gt(0)
        & ~client_rate_mismatch
    )
    df["eligible_divisa_spread"] = (is_divisa_row & spot & valid_spread).fillna(False)
    df["eligible_divisa_rate"] = (is_divisa_row & spot & valid_rate).fillna(False)

    fx_rows = int(is_divisa_row.sum())
    excluded = int((is_divisa_row & ~df["eligible_divisa_spread"]).sum())
    if fx_rows:
        warnings.append(
            f"Divisas Spot: {fx_rows - excluded} filas válidas para spread y "
            f"{excluded} excluidas del modelo por calidad/doble pierna"
        )
    return df


def _fx_quality_summary(df: pd.DataFrame) -> dict:
    if "currency_code" not in df.columns:
        return {"rows": 0, "currencies": [], "eligibleSpread": 0, "eligibleRate": 0}
    divisa = df["currency_code"].astype(str).ne("USD")
    return {
        "rows": int(divisa.sum()),
        "currencies": sorted(df.loc[divisa, "currency_code"].dropna().astype(str).unique().tolist()),
        "eligibleSpread": int(df.get("eligible_divisa_spread", pd.Series(False, index=df.index)).sum()),
        "eligibleRate": int(df.get("eligible_divisa_rate", pd.Series(False, index=df.index)).sum()),
        "mixedLeg": int(df.get("mixed_leg", pd.Series(False, index=df.index)).sum()),
    }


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
