"""pipeline/clean.py — DataFrame crudo → columnas canónicas, tipos correctos."""

from __future__ import annotations
import logging

import pandas as pd

from kyo.operations.domain import catalog
from kyo.operations.domain.models import CleanResult, IngestResult

logger = logging.getLogger("kyo.clean")


def normalize(ingest: IngestResult) -> CleanResult:
    df = ingest.df.copy()
    warnings: list[str] = []

    df, missing = _rename_columns(df, warnings)
    df = _repair_mojibake(df)
    df = _coerce_types(df, warnings)
    df = _normalize_products(df)
    df = _normalize_pairs(df)
    df = _drop_invalid(df, warnings)

    date_range = _date_range(df)
    meta = {
        "source_rows": ingest.row_count,
        "clean_rows": len(df),
        "warnings": warnings,
        "missing_columns": missing,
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
    text_cols = [c for c in ("nombre_cliente", "cartera", "ejecutivo") if c in df.columns]
    for col in text_cols:
        df[col] = df[col].apply(lambda v: v.translate(_MOJIBAKE_MAP) if isinstance(v, str) else v)
    return df


def _rename_columns(df: pd.DataFrame, warnings: list[str]) -> tuple[pd.DataFrame, list[str]]:
    rename = {}
    for col in df.columns:
        key = col.strip().lower()
        if key in catalog.COLUMN_MAP:
            rename[col] = catalog.COLUMN_MAP[key]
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

    required = {"fecha_laboral", "cu", "volumen_usd", "spread"}
    missing = [c for c in required if c not in df.columns]
    if missing:
        warnings.append(f"Columnas requeridas ausentes: {missing}")
    return df, missing


def _coerce_types(df: pd.DataFrame, warnings: list[str]) -> pd.DataFrame:
    if "fecha_laboral" in df.columns:
        df["fecha_laboral"] = pd.to_datetime(df["fecha_laboral"], dayfirst=True, errors="coerce")
        bad = df["fecha_laboral"].isna().sum()
        if bad:
            warnings.append(f"{bad} filas con fecha inválida eliminadas")

    for col in ("volumen_usd", "spread", "usd_pen", "usd_pen_tr"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    str_cols = df.select_dtypes(include=["object"]).columns.tolist()
    for col in str_cols:
        df[col] = df[col].astype(str).str.strip().replace({"nan": None, "None": None, "": None})

    # Normalizar CU: strip .0, zero-pad a 7 dígitos (formato bancario peruano: "0060657")
    if "cu" in df.columns:
        def _fmt_cu(v):
            if v is None or str(v) in ("None", "nan", ""):
                return None
            s = str(v).strip()
            # Quitar decimales si es entero flotante ("60657.0" → "60657")
            if s.endswith(".0"):
                s = s[:-2]
            # Zero-pad a 7 dígitos si es numérico
            if s.isdigit() and len(s) < 7:
                s = s.zfill(7)
            return s
        df["cu"] = df["cu"].apply(_fmt_cu)
    return df


def _normalize_products(df: pd.DataFrame) -> pd.DataFrame:
    if "producto" not in df.columns:
        return df
    product_map = {
        "spot": "Spot", "fx spot": "Spot",
        "forward": "Forward", "fx forward": "Forward",
        "swap": "Swap",
        # "TRADING" en este libro son operaciones spot USD/PEN (liquidación inmediata,
        # con spread y TC transado). Se tratan como Spot en toda la app.
        "trading": "Spot",
    }
    df["producto"] = df["producto"].str.lower().map(product_map).fillna(df["producto"])
    excluded = {p.lower() for p in catalog.EXCLUDED_PRODUCTS}
    return df[~df["producto"].str.lower().isin(excluded)].reset_index(drop=True)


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


