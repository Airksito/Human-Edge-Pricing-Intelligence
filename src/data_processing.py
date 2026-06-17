"""Data loading, normalization and cleaning for KYO.

The uploaded Excel file is processed entirely here before it is used by the
interface, the model, the profiling engine and the simulator.
"""

import re
import sys
from io import BytesIO

import pandas as pd

from src.utils import coerce_numeric, strip_accents

# Canonical mapping from raw column names to internal snake_case names.
# The keys are normalized (accent-stripped, lowercased, collapsed) versions.
COLUMN_MAP = {
    "fecha laboral": "fecha_laboral",
    "fecha": "fecha_laboral",
    "cu": "cu",
    "codigo unico": "cu",
    "cod unico": "cu",
    "codunico": "cu",
    "codigo": "cu",
    "nombre cliente": "nombre_cliente",
    "nombre del cliente": "nombre_cliente",
    "cliente": "nombre_cliente",
    "razon social": "nombre_cliente",
    "producto": "producto",
    "moneda": "moneda",
    "tipo ope": "tipo_ope",
    "tipo de operacion": "tipo_ope",
    "tipo operacion": "tipo_ope",
    "tipo op": "tipo_ope",
    "structure": "structure",
    "rof": "rof",
    "volumen div": "volumen_div",
    "volumen usd": "volumen_usd",
    "spread": "spread",
    "spread bps": "spread",
    "margen": "spread",
    "margen bps": "spread",
    "usd/pen": "usd_pen",
    "div/usd": "div_usd",
    "usd/pentr": "usd_pentr",
    "div/usdtr": "div_usdtr",
    "canal": "canal",
    "doc / ruc": "doc_ruc",
    "doc/ruc": "doc_ruc",
    "doc ruc": "doc_ruc",
    "cod murex": "cod_murex",
    "cod told": "cod_told",
    "ticket": "ticket",
    "trader": "trader",
    "trader cartera actual": "cartera",
    "trader/cartera actual": "cartera",
    "trader actual": "cartera",
    # New portfolio schema (2026-06): cartera del trader + ejecutivo (sub-cartera).
    "cartera actual": "cartera",
    "cartera": "cartera",
    "ejecutivo": "ejecutivo",
    "nivel 1": "nivel1",
    "nivel 2": "nivel2",
    "nivel 3": "nivel3",
    "level 1": "nivel1",
    "level 2": "nivel2",
    "level3": "nivel3",
    "level 3": "nivel3",
}

# Canonical product catalog: every raw product collapses into one of these.
PRODUCT_CATALOG = ["Spot", "Forward", "Swap"]


def normalize_product(value) -> str | None:
    """Collapse a raw product name into the canonical catalog
    (Spot / Forward / Swap).

    Scope of the pricing copilot: **TRADING** counts as Spot. FORWARD and
    CROSS CURRENCY SWAP keep their category. Everything else returns None so
    the ingest excludes those rows."""
    low = strip_accents(str(value or "")).lower()
    if "swap" in low:  # CROSS CURRENCY SWAP → Swap (IRS has no "swap" token)
        return "Swap"
    if "fwd" in low or "forward" in low:
        return "Forward"
    if "spot" in low or "trading" in low:
        return "Spot"
    return None  # OPCIONES, IRS, etc. -> fila excluida


def normalize_currency_pair(value) -> str | None:
    """Map real-book currency labels like '10 - USD' into KYO pairs."""
    raw = strip_accents(str(value or "")).upper().strip()
    if not raw or raw in {"NAN", "NONE"}:
        return None
    match = re.search(r"\b([A-Z]{3})\b", raw)
    code = match.group(1) if match else raw.replace("-", "/").replace(" ", "")
    if code in {"USD", "DOL", "DOLAR"}:
        return "USD/PEN"
    if code in {"EUR", "JPY", "GBP"}:
        return f"{code}/PEN"
    if "/" in raw and len(raw.replace("/", "")) == 6:
        return raw.replace(" ", "")
    return "USD/PEN"

REQUIRED_COLUMNS = ["cu", "nombre_cliente", "producto", "spread"]

NUMERIC_COLUMNS = [
    "volumen_div",
    "volumen_usd",
    "spread",
    "usd_pen",
    "div_usd",
    "usd_pentr",
    "div_usdtr",
]

SENSITIVE_COLUMNS = ["doc_ruc", "rof", "cod_murex", "cod_told"]


def _normalize_key(name: str) -> str:
    """Normalize a column name for lookup in COLUMN_MAP."""
    key = strip_accents(str(name)).lower().strip()
    key = key.replace("\n", " ")
    key = re.sub(r"\s*/\s*", "/", key)  # normalize slashes spacing
    key = re.sub(r"\s+", " ", key)  # collapse spaces
    return key


def load_excel(file) -> pd.DataFrame:
    """Read an .xlsx or .xls file (or CSV) into a DataFrame.

    For .xlsx we prefer the `calamine` engine (Rust-backed, ~5-20x faster than
    openpyxl on large books) when python-calamine is installed, and fall back
    to openpyxl when it isn't — the upload works either way, just faster when
    the optional dependency is present.
    """
    name = getattr(file, "name", str(file)).lower()
    if name.endswith(".csv"):
        return _read_csv_flexible(file)

    engines = ["xlrd"] if name.endswith(".xls") else ["calamine", "openpyxl"]
    for engine in engines:
        try:
            if hasattr(file, "seek"):
                file.seek(0)
            return pd.read_excel(file, engine=engine)
        except ImportError:
            # Optional engine (calamine) not installed → try the next. Warn,
            # because openpyxl is ~8x slower and the upload feels slow on big books.
            sys.stderr.write(
                f"[data_processing] motor '{engine}' no disponible; usando el siguiente "
                f"(instala 'python-calamine' para acelerar la lectura de Excel)\n")
            continue
        except Exception as exc:
            sys.stderr.write(f"[data_processing] motor '{engine}' falló ({type(exc).__name__}: {exc}); probando el siguiente\n")
            continue
    # Last resort: let pandas infer the engine.
    if hasattr(file, "seek"):
        file.seek(0)
    return pd.read_excel(file)


def _read_csv_flexible(file) -> pd.DataFrame:
    """Read CSV exports with comma, semicolon, tab, or pipe separators.

    Excel in Spanish/regional settings often exports CSV with semicolons so
    decimal commas can remain inside numeric fields. Pandas' default comma
    separator reads those files as one big column, so we sniff the separator.
    """
    raw = file.read()
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    if hasattr(file, "seek"):
        file.seek(0)

    encodings = ["utf-8-sig", "utf-8", "latin-1"]
    separators = [None, ";", "\t", "|", ","]
    last_error = None

    for encoding in encodings:
        for sep in separators:
            try:
                df = pd.read_csv(
                    BytesIO(raw),
                    sep=sep,
                    engine="python",
                    encoding=encoding,
                )
                if len(df.columns) > 1:
                    return df
                # Keep a one-column result as a fallback if all attempts fail.
                fallback = df
            except Exception as exc:
                last_error = exc

    if "fallback" in locals():
        return fallback
    raise last_error or ValueError("No se pudo leer el CSV.")


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Rename columns to canonical snake_case names."""
    df = df.copy()
    renamed = {}
    for col in df.columns:
        key = _normalize_key(col)
        if key in COLUMN_MAP:
            renamed[col] = COLUMN_MAP[key]
        else:
            # Generic fallback: snake_case the original.
            fallback = re.sub(r"[^a-z0-9]+", "_", strip_accents(str(col)).lower()).strip("_")
            renamed[col] = fallback or "col"
    df = df.rename(columns=renamed)
    # Drop duplicated columns keeping the first occurrence.
    df = df.loc[:, ~df.columns.duplicated()]
    return df


def validate_required_columns(df: pd.DataFrame):
    """Return (ok, missing_required, missing_optional)."""
    present = set(df.columns)
    missing_required = [c for c in REQUIRED_COLUMNS if c not in present]
    all_known = set(COLUMN_MAP.values())
    missing_optional = sorted(all_known - present - set(REQUIRED_COLUMNS))
    ok = len(missing_required) == 0
    return ok, missing_required, missing_optional


def clean_transactions(df: pd.DataFrame) -> pd.DataFrame:
    """Clean and type-cast a normalized transaction DataFrame."""
    df = df.copy()

    # Numeric conversions where present.
    for col in NUMERIC_COLUMNS:
        if col in df.columns:
            df[col] = coerce_numeric(df[col])

    # Date conversion. dayfirst=True: the book is Peruvian (d/mm/yy, e.g.
    # 12/06/26 = 12-jun), and pandas would otherwise read day≤12 as month-first
    # (US) and scramble the dates → wrong activity/featured/heatmaps. On real
    # Excel datetime cells this flag is a no-op.
    if "fecha_laboral" in df.columns:
        df["fecha_laboral"] = pd.to_datetime(df["fecha_laboral"], errors="coerce", dayfirst=True)

    # Trim string identifiers.
    for col in ["cu", "nombre_cliente", "producto", "moneda", "tipo_ope", "canal",
                "trader", "cartera", "ejecutivo", "nivel1", "nivel2", "nivel3"]:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip()
            df[col] = df[col].replace({"nan": None, "None": None, "": None})

    # CU codes are "General" in Excel, so an all-digit code is inferred as a float
    # and stringifies to "21240792.0". Strip the trailing ".0" so the CU shows and
    # matches as the real identifier (a real decimal id would never end in .0).
    if "cu" in df.columns:
        df["cu"] = df["cu"].str.replace(r"\.0$", "", regex=True)

    # Canonical product catalog (Spot / Forward / Swap). The raw name is
    # preserved in producto_raw for traceability.
    if "producto" in df.columns:
        df["producto_raw"] = df["producto"]
        df["producto"] = df["producto"].map(lambda v: normalize_product(v) if v is not None else None)
    if "moneda" in df.columns:
        df["moneda_raw"] = df["moneda"]
        df["moneda"] = df["moneda"].map(normalize_currency_pair)
    if "tipo_ope" in df.columns:
        tipo_low = df["tipo_ope"].astype(str).map(lambda v: strip_accents(v).lower().strip())
        df["tipo_ope"] = tipo_low.map(lambda v: "Venta" if "venta" in v else "Compra" if "compra" in v else None)

    # Portfolio fallbacks: a book without Cartera Actual uses the trader name
    # as its cartera so the portfolio login keeps working with old files.
    if "trader" not in df.columns and "cartera" in df.columns:
        df["trader"] = df["cartera"]
    if "cartera" not in df.columns:
        df["cartera"] = df["trader"] if "trader" in df.columns else None
    else:
        fallback = df["trader"] if "trader" in df.columns else None
        df["cartera"] = df["cartera"].where(df["cartera"].notna(), fallback)
    if "ejecutivo" not in df.columns:
        df["ejecutivo"] = None

    # Flag rows missing critical fields.
    for col in REQUIRED_COLUMNS:
        if col not in df.columns:
            df[col] = None

    before = len(df)
    mask_valid = (
        df["cu"].notna()
        & df["nombre_cliente"].notna()
        & df["producto"].notna()
        & df["spread"].notna()
    )
    df_clean = df[mask_valid].copy()
    df_clean.attrs["rows_dropped"] = before - len(df_clean)
    # Of those dropped, how many were out-of-scope products (normalize_product
    # returned None for OPCIONES / IRS) vs genuinely missing data — so
    # the UI can explain *why* rows fell out instead of looking broken.
    if "producto_raw" in df.columns:
        df_clean.attrs["rows_excluded_product"] = int(
            (df["producto_raw"].notna() & df["producto"].isna()).sum()
        )

    # Reset index for clean downstream processing.
    df_clean = df_clean.reset_index(drop=True)
    return df_clean


def prepare_transaction_data(df: pd.DataFrame):
    """Full pipeline: normalize -> validate -> clean.

    Returns (clean_df, meta) where meta carries warnings and stats.
    """
    meta = {"warnings": [], "missing_required": [], "missing_optional": []}

    df = normalize_columns(df)
    ok, missing_required, missing_optional = validate_required_columns(df)
    meta["missing_required"] = missing_required
    meta["missing_optional"] = missing_optional

    if missing_optional:
        meta["warnings"].append(
            "Columnas opcionales ausentes: " + ", ".join(missing_optional)
        )
    if missing_required:
        meta["warnings"].append(
            "Faltan columnas críticas: " + ", ".join(missing_required)
        )

    clean = clean_transactions(df)
    meta["rows_dropped"] = clean.attrs.get("rows_dropped", 0)
    meta["rows_excluded_product"] = clean.attrs.get("rows_excluded_product", 0)
    meta["rows_processed"] = len(clean)

    excluded_prod = meta["rows_excluded_product"]
    if excluded_prod > 0:
        meta["warnings"].append(
            f"Se excluyeron {excluded_prod} filas por producto fuera de alcance "
            f"(solo se procesan TRADING/Spot, Forward y Swap)."
        )
    other_dropped = meta["rows_dropped"] - excluded_prod
    if other_dropped > 0:
        meta["warnings"].append(
            f"Se descartaron {other_dropped} filas sin CU, cliente, producto o spread."
        )

    # Summary statistics.
    if len(clean) > 0:
        meta["n_clients"] = clean["cu"].nunique()
        meta["n_products"] = clean["producto"].nunique()
        if "fecha_laboral" in clean.columns and clean["fecha_laboral"].notna().any():
            meta["date_min"] = clean["fecha_laboral"].min()
            meta["date_max"] = clean["fecha_laboral"].max()
        else:
            meta["date_min"] = meta["date_max"] = None
    else:
        meta["n_clients"] = 0
        meta["n_products"] = 0
        meta["date_min"] = meta["date_max"] = None

    meta["columns_used"] = [c for c in clean.columns if c not in SENSITIVE_COLUMNS]
    meta["columns_ignored"] = [c for c in SENSITIVE_COLUMNS if c in clean.columns]

    return clean, meta
