#!/usr/bin/env python3
"""Modelo autocontenido que exporta un Calendario cliente × fecha a Excel."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
from pathlib import Path
import re
import sys
import tempfile
import unicodedata

import numpy as np
import pandas as pd
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


# ---------------------------------------------------------------------------
# Configuración de archivos
#
# Este es el único bloque que debe ajustarse cuando cambien la carpeta o los
# nombres de los insumos. Si la carpeta configurada no existe (por ejemplo, al
# copiar el script a otra máquina), se usa automáticamente inputs/ junto al
# propio script.

folderPath = Path(
    r"C:\Users\bp3651\OneDrive - Interbank\Documentos\Projects"
    r"\GenAIrator-AQS - B. Corpo\Script\inputs"
)

FILES = {
    "Empresa": "Detalle de Operaciones_Empresa.xlsx",
    "Corpo": "Detalle de Operaciones_Corpo.xlsx",
    "VPC": "Clientes-VPC.xlsx",
}

DEFAULT_FILE_KEY = "Empresa"

MODULE_DIR = Path(__file__).resolve().parent
INPUT_DIR = folderPath if folderPath.is_dir() else MODULE_DIR / "inputs"
OUTPUT_DIR = MODULE_DIR / "outputs"

# ---------------------------------------------------------------------------
# Modelo completo autocontenido

FEATURES = [
    "days_since_last", "ops_7d", "ops_30d", "ops_90d", "dow_rate",
    "month_end", "avg_gap_days", "ops_so_far", "log_avg_volume",
    "cadence_due", "dom_rate", "wom_dow_rate",
]
FEATURE_SCHEMA = tuple(FEATURES)
MIN_ROWS = 120
NEG_RATIO = 2
MAX_TRAIN_ROWS = 8000
GB_BASE_ESTIMATORS = 40
RECENT_MONTHS = 6
WEEKDAY_NAMES = [
    "lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo",
]
EXPORT_COLUMNS = [
    "fecha", "dia_semana", "cu", "nombre_cliente", "canal", "operacion_real",
    "direccion_esperada", "producto_esperado", "monto_estimado_usd",
    "days_since_last", "ops_7d", "ops_30d", "ops_90d", "dow_rate",
    "month_end", "avg_gap_days", "ops_so_far", "log_avg_volume",
    "cadence_due", "dom_rate", "wom_dow_rate", "prob_logreg",
    "prob_gradient_boosting", "prob_ensemble", "ranking_fecha",
    "modelo_usado", "clasificacion_50", "diferencia_gb_logreg",
]

COLUMN_MAP = {
    "fecha laboral": "fecha_laboral",
    "feclaboral": "fecha_laboral",
    "fecha": "fecha_laboral",
    "codigo unico": "cu",
    "codunico": "cu",
    "cu": "cu",
    "nombre cliente": "nombre_cliente",
    "nomcclie": "nombre_cliente",
    "cliente": "nombre_cliente",
    "producto": "producto",
    "moneda": "moneda",
    "tipo ope": "tipo_ope",
    "tipo op": "tipo_ope",
    "tipo de operacion": "tipo_ope",
    "tipo transaccion": "producto",
    "volumen usd": "volumen_usd",
    "monto usd": "volumen_usd",
    "volumen div": "volumen_div",
    "spread": "spread",
    "canal": "canal",
    "canal de atencion": "canal_atencion",
    "ticket": "ticket",
    "trader": "trader",
    "trader cartera actual": "trader",
    "trader de la cartera actual": "trader",
    "cartera actual": "cartera",
    "cartera": "cartera",
    "ejecutivo": "ejecutivo",
    "sectorista": "ejecutivo",
    "oficina": "oficina",
    "structure": "structure",
    "typology_group": "typology_group",
    "typology group": "typology_group",
    "usd/pen": "usd_pen",
    "tc": "usd_pen",
    "tipo de cambio": "usd_pen",
    "usd/pentr": "usd_pen_tr",
    "div/usd": "div_usd",
    "div/usdtr": "div_usd_tr",
    "nivel 1": "cartera",
    "nivel 2": "level2",
    "nivel 3": "level3",
    "doc / ruc": "doc_ruc",
    "doc/ruc": "doc_ruc",
    "ruc": "doc_ruc",
    "cod murex": "cod_murex",
    "num ope": "num_ope",
    "fecha cam": "fecha_cam",
    "hora": "hora",
    "rof": "rof",
}
EXCLUDED_PRODUCTS = {"opciones", "irs", "ndf"}

# El exportador puede trabajar aunque los encabezados cambien entre máquinas.
# Estos layouts siguen estrictamente el orden físico de las plantillas oficiales.
POSITIONAL_LAYOUTS = {
    "empresa_corporativa_11": [
        "fecha_laboral", "cu", "nombre_cliente", "producto", "moneda",
        "tipo_ope", "volumen_usd", "spread", "canal", "ticket", "trader",
    ],
    "banca_empresa_25": [
        "fecha_laboral", "cu", "nombre_cliente", "producto", "moneda",
        "tipo_ope", "rof", "volumen_div", "volumen_usd", "spread",
        "usd_pen", "div_usd", "usd_pen_tr", "div_usd_tr", "canal",
        "doc_ruc", "cod_murex", "cod_told", "ticket", "trader", "cartera",
        "level2", "level3", "ejecutivo", "structure",
    ],
    "banca_corpo_25": [
        "fecha_laboral", "cu", "nombre_cliente", "producto", "moneda",
        "tipo_ope", "rof", "volumen_div", "volumen_usd", "spread",
        "usd_pen", "div_usd", "usd_pen_tr", "div_usd_tr", "canal",
        "doc_ruc", "cod_murex", "cod_told", "ticket", "cartera",
        "level2", "ejecutivo", "structure", "typology_group", "trader",
    ],
    "banca_institucional_23": [
        "fecha_laboral", "cu", "nombre_cliente", "producto", "moneda",
        "tipo_ope", "rof", "volumen_div", "volumen_usd", "spread",
        "usd_pen", "div_usd", "usd_pen_tr", "div_usd_tr", "canal",
        "oficina", "cod_murex", "cod_told", "ticket", "cartera",
        "level2", "trader", "structure",
    ],
    "banca_negocio_27": [
        "fecha_laboral", "nombre_cliente", "doc_ruc", "cu", "moneda",
        "tipo_ope", "canal", "canal_atencion", "ticket", "spread",
        "volumen_usd", "rof", "usd_pen", "usd_pen_tr", "div_usd",
        "div_usd_tr", "volumen_div", "trader", "cartera", "level2",
        "level3", "ejecutivo", "cod_murex", "num_ope", "fecha_cam",
        "hora", "producto",
    ],
}


def _column_key(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode(
        "ascii", "ignore"
    ).decode("ascii")
    return re.sub(r"\s+", " ", text.replace("\n", " ")).strip().lower()


def _read_source(path: Path, sheet: str | None = None) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        for separator in (",", ";", "\t", "|"):
            for encoding in ("utf-8-sig", "latin-1", "cp1252"):
                try:
                    frame = pd.read_csv(
                        path,
                        sep=separator,
                        encoding=encoding,
                        decimal="," if separator == ";" else ".",
                        thousands="." if separator == ";" else ",",
                    )
                    if len(frame.columns) >= 3:
                        return frame
                except Exception:
                    continue
        raise ValueError("No se pudo interpretar el CSV.")
    return pd.read_excel(path, sheet_name=sheet or 0)


def _parse_mixed_dates(values: pd.Series) -> pd.Series:
    text = values.astype(str).str.strip()
    iso = text.str.match(
        r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:\s|T|$)", na=False
    )
    output = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
    if iso.any():
        output.loc[iso] = pd.to_datetime(
            values.loc[iso], errors="coerce", dayfirst=False
        )
    if (~iso).any():
        output.loc[~iso] = pd.to_datetime(
            values.loc[~iso], errors="coerce", dayfirst=True
        )
    return output


def _channel_key(value: object) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKD", str(value)).encode(
        "ascii", "ignore"
    ).decode("ascii")
    text = re.sub(r"[^A-Za-z0-9]+", " ", text).strip().upper()
    return re.sub(r"\s+", " ", text)


def _is_md_channel(value: object) -> bool:
    key = _channel_key(value)
    tokens = set(key.split())
    return key == "MD" or "MD" in tokens or "MESA DE DINERO" in key


def _positional_layout(
    schema: str, column_count: int, columns=None
) -> str | None:
    """Selecciona el layout usando únicamente el número/posición de columnas."""
    if schema == "banca_negocio":
        if column_count < 27:
            raise ValueError(
                "Banca Negocio requiere al menos 27 columnas en el orden oficial; "
                f"se encontraron {column_count}."
            )
        return "banca_negocio_27"
    if schema in {"empresa_corporativa", "banca_empresa"}:
        if column_count >= 25:
            return "banca_empresa_25"
        if column_count >= 11:
            return "empresa_corporativa_11"
        raise ValueError(
            "Empresa/Corporativa requiere al menos 11 columnas en el orden "
            f"oficial; se encontraron {column_count}."
        )
    if schema == "banca_corpo":
        if column_count < 25:
            raise ValueError("Banca Corpo requiere las 25 columnas oficiales.")
        return "banca_corpo_25"
    if schema == "banca_institucional":
        if column_count < 23:
            raise ValueError("Banca Institucional requiere las 23 columnas oficiales.")
        return "banca_institucional_23"
    if schema != "auto":
        raise ValueError(f"Esquema no soportado: {schema}")
    keys = {_column_key(column) for column in ([] if columns is None else columns)}
    if "canal de atencion" in keys or "tipo transaccion" in keys:
        return "banca_negocio_27"
    if "oficina" in keys and "sectorista" in keys:
        return "banca_institucional_23"
    if "typology_group" in keys or "typology group" in keys:
        return "banca_corpo_25"
    if "trader de la cartera actual" in keys:
        return "banca_empresa_25"
    if column_count >= 27:
        return "banca_negocio_27"
    if column_count >= 25:
        return "banca_empresa_25"
    if column_count >= 11:
        return "empresa_corporativa_11"
    return None


def map_columns_by_position(
    raw: pd.DataFrame, schema: str = "auto"
) -> tuple[pd.DataFrame, str]:
    """Renombra por índice físico, sin depender del texto del encabezado."""
    layout_name = _positional_layout(schema, len(raw.columns), raw.columns)
    if layout_name is None:
        return raw.copy(), "encabezados_fallback"
    layout = POSITIONAL_LAYOUTS[layout_name]
    mapped = raw.copy()
    columns = list(mapped.columns)
    columns[:len(layout)] = layout
    mapped.columns = columns
    return mapped, layout_name


def normalize_operations(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Normaliza un detalle Excel/CSV al esquema mínimo que usa el modelo."""
    source_rows = len(raw)
    rename = {
        column: COLUMN_MAP[_column_key(column)]
        for column in raw.columns
        if _column_key(column) in COLUMN_MAP
    }
    frame = raw.rename(columns=rename).copy()

    if frame.columns.duplicated().any():
        chosen: dict[str, int] = {}
        for index, name in enumerate(frame.columns):
            current = chosen.get(name)
            if current is None or frame.iloc[:, index].notna().sum() > frame.iloc[:, current].notna().sum():
                chosen[name] = index
        frame = frame.iloc[:, sorted(chosen.values())]

    required = {"fecha_laboral", "cu", "volumen_usd"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"Faltan columnas obligatorias: {', '.join(missing)}")

    frame["fecha_laboral"] = _parse_mixed_dates(frame["fecha_laboral"])
    for column in ("volumen_usd", "spread", "usd_pen", "usd_pen_tr"):
        if column in frame:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")

    text_columns = [
        column for column in frame.columns
        if pd.api.types.is_object_dtype(frame[column])
        or pd.api.types.is_string_dtype(frame[column])
    ]
    for column in text_columns:
        frame[column] = (
            frame[column].astype(str).str.strip()
            .replace({"nan": None, "None": None, "": None})
        )

    def format_cu(value: object) -> str | None:
        if value is None or str(value) in {"", "None", "nan"}:
            return None
        text = str(value).strip()
        if text.endswith(".0"):
            text = text[:-2]
        return text.zfill(10)[-10:] if text.isdigit() else text

    frame["cu"] = frame["cu"].map(format_cu)
    channel_columns = [
        column for column in ("canal", "canal_atencion") if column in frame
    ]
    if channel_columns:
        keep_md = pd.Series(False, index=frame.index)
        for column in channel_columns:
            keep_md |= frame[column].map(_is_md_channel)
        frame = frame[keep_md].copy()
        frame["canal"] = "Mesa de dinero"

    if "producto" not in frame:
        frame["producto"] = "Spot"
    products = frame["producto"].astype("string").str.strip().str.lower()
    product_map = {
        "spot": "Spot", "fx spot": "Spot", "trading": "Spot",
        "forward": "Forward", "fx forward": "Forward", "swap": "Swap",
    }
    frame["producto"] = products.map(product_map).fillna(frame["producto"])
    frame = frame[
        ~frame["producto"].astype("string").str.lower()
        .isin(EXCLUDED_PRODUCTS).fillna(False)
    ]

    if "moneda" in frame:
        frame["moneda"] = frame["moneda"].map(
            lambda value: "EUR/PEN"
            if value is not None and "EUR" in str(value).upper()
            else "USD/PEN"
        )

    frame = frame[
        frame["fecha_laboral"].notna()
        & frame["cu"].notna()
        & (frame["volumen_usd"].fillna(0) > 0)
    ].reset_index(drop=True)
    meta = {
        "source_rows": source_rows,
        "clean_rows": len(frame),
        "detected_schema": "detalle_operaciones",
        "date_range": (
            frame["fecha_laboral"].min().date().isoformat(),
            frame["fecha_laboral"].max().date().isoformat(),
        ) if len(frame) else None,
    }
    return frame, meta


def _client_frames(clean: pd.DataFrame) -> dict[str, pd.DataFrame]:
    frame = clean.copy()
    frame["fecha_laboral"] = pd.to_datetime(
        frame["fecha_laboral"], errors="coerce"
    )
    frame = frame[frame["fecha_laboral"].notna()]
    if "volumen_usd" not in frame:
        frame["volumen_usd"] = np.nan
    frame["volumen_usd"] = pd.to_numeric(
        frame["volumen_usd"], errors="coerce"
    )
    return {
        str(cu): group.sort_values("fecha_laboral")
        for cu, group in frame.groupby("cu")
    }


def _week_of_month(day: date) -> int:
    return min(5, ((day.day - 1) // 7) + 1)


def _cadence_due(days_since: int, average_gap: float) -> float:
    average_gap = max(float(average_gap or 1.0), 1.0)
    if days_since <= 0:
        return 0.0
    multiple = max(1, int(round(days_since / average_gap)))
    target = multiple * average_gap
    tolerance = max(2.0, average_gap * 0.18)
    aligned = float(np.exp(-((days_since - target) / tolerance) ** 2))
    maturity = min(1.0, days_since / average_gap)
    return max(0.0, min(1.0, aligned * maturity))


def _calendar_pattern_rates(
    operation_days: np.ndarray, day: date
) -> tuple[float, float]:
    if len(operation_days) == 0:
        return 0.0, 0.0
    dom_hits = sum(
        1 for operation_day in operation_days
        if abs(operation_day.day - day.day) <= 2
    )
    wom_dow_hits = sum(
        1 for operation_day in operation_days
        if _week_of_month(operation_day) == _week_of_month(day)
        and operation_day.weekday() == day.weekday()
    )
    count = float(len(operation_days))
    return dom_hits / count, wom_dow_hits / count


def _features_asof(
    operation_days: np.ndarray,
    day: date,
    dow_rates: np.ndarray,
    average_volume: float,
) -> dict | None:
    if len(operation_days) == 0:
        return None
    days_since = (day - operation_days[-1]).days
    gaps = (
        np.diff([value.toordinal() for value in operation_days])
        if len(operation_days) >= 2 else np.array([30.0])
    )
    average_gap = float(min(np.mean(gaps), 90.0))
    dom_rate, wom_dow_rate = _calendar_pattern_rates(operation_days, day)
    return {
        "days_since_last": min(days_since, 180),
        "ops_7d": int(np.sum(operation_days >= day - timedelta(days=7))),
        "ops_30d": int(np.sum(operation_days >= day - timedelta(days=30))),
        "ops_90d": int(np.sum(operation_days >= day - timedelta(days=90))),
        "dow_rate": float(dow_rates[day.weekday()]) if day.weekday() < 5 else 0.0,
        "month_end": 1.0 if day.day >= 25 else 0.0,
        "avg_gap_days": average_gap,
        "ops_so_far": float(min(len(operation_days), 500)),
        "log_avg_volume": float(np.log1p(max(average_volume, 0.0))),
        "cadence_due": _cadence_due(days_since, average_gap),
        "dom_rate": dom_rate,
        "wom_dow_rate": wom_dow_rate,
    }


def build_training_set(clean: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows: list[dict] = []
    for cu, group in _client_frames(clean).items():
        days = sorted({value.date() for value in group["fecha_laboral"]})
        if len(days) < 3:
            continue
        day_set = set(days)
        day_numbers = np.array([value.weekday() for value in days])
        dow_rates = np.array(
            [(day_numbers == weekday).mean() for weekday in range(7)]
        )
        average_volume = float(
            group["volumen_usd"].dropna().mean() or 0.0
        )
        negatives = [
            value for value in pd.bdate_range(days[0], days[-1]).date
            if value not in day_set
        ]
        negative_count = min(len(negatives), len(days) * NEG_RATIO)
        negatives = (
            list(rng.choice(np.array(negatives), size=negative_count, replace=False))
            if negative_count else []
        )
        operation_days = np.array(days)
        labeled_days = (
            [(value, 1) for value in days[1:]]
            + [(value, 0) for value in negatives]
        )
        for day, label in labeled_days:
            features = _features_asof(
                operation_days[operation_days < day],
                day,
                dow_rates,
                average_volume,
            )
            if features is None:
                continue
            rows.append({**features, "label": label, "cu": cu})
    return pd.DataFrame(rows)


def train_featured_models(clean: pd.DataFrame) -> dict:
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    dataset = build_training_set(clean)
    if len(dataset) < MIN_ROWS or dataset["label"].nunique() < 2:
        return {
            "trained": False,
            "rows": int(len(dataset)),
            "message": f"Historial insuficiente ({len(dataset)} filas).",
        }
    if len(dataset) > MAX_TRAIN_ROWS:
        fraction = MAX_TRAIN_ROWS / len(dataset)
        dataset = dataset.groupby(
            "label", group_keys=False, sort=False
        ).sample(frac=fraction, random_state=42)

    matrix = dataset[FEATURES].astype(float).to_numpy()
    labels = dataset["label"].astype(int).to_numpy()
    logreg = Pipeline([
        ("scale", StandardScaler()),
        ("clf", LogisticRegression(
            max_iter=400, C=1.0, class_weight="balanced"
        )),
    ])
    logreg.fit(matrix, labels)
    gradient_boosting = GradientBoostingClassifier(
        n_estimators=GB_BASE_ESTIMATORS,
        max_depth=3,
        learning_rate=0.08,
        subsample=0.9,
        random_state=42,
    )
    gradient_boosting.fit(matrix, labels)
    return {
        "trained": True,
        "logreg": logreg,
        "gb": gradient_boosting,
        "trainedAt": datetime.now().isoformat(timespec="seconds"),
        "rows": int(len(dataset)),
        "estimators": GB_BASE_ESTIMATORS,
        "features": list(FEATURE_SCHEMA),
        "message": (
            "Ensemble LogReg + GradientBoosting "
            f"({GB_BASE_ESTIMATORS} árboles) entrenado con "
            f"{len(dataset)} días-cliente."
        ),
    }


def _heuristic_prob(features: dict) -> float:
    monthly_rate = min(features["ops_30d"] / 22.0, 1.0)
    recency = np.exp(
        -features["days_since_last"]
        / max(features["avg_gap_days"], 1.0) * 0.7
    )
    base = (
        0.42 * monthly_rate
        + 0.30 * recency * features["dow_rate"] * 5
    )
    concentrated = (
        0.20 * float(features.get("cadence_due", 0.0))
        + 0.08 * min(float(features.get("dom_rate", 0.0)) * 3.0, 1.0)
    )
    return float(max(0.02, min(0.96, base + concentrated)))


def _direction_and_product(group: pd.DataFrame) -> tuple[str, str, float]:
    recent = group.tail(15)
    direction = "Compra"
    if "tipo_ope" in recent:
        values = recent["tipo_ope"].dropna().astype(str).str.lower()
        if len(values) and values.str.startswith("v").mean() > 0.5:
            direction = "Venta"
    product = "Spot"
    if "producto" in recent:
        products = recent["producto"].dropna().astype(str)
        if len(products):
            product = products.mode().iloc[0]
    volumes = recent.get("volumen_usd")
    amount = (
        float(volumes.dropna().median())
        if volumes is not None and len(volumes.dropna()) else 0.0
    )
    return direction, product, amount


def _dominant_channel(group: pd.DataFrame) -> str:
    """Canal más frecuente; en empate conserva el de la última operación."""
    if "canal" not in group:
        return ""
    values = group["canal"].astype("string").str.strip()
    usable = values[values.notna() & values.ne("")]
    if usable.empty:
        return ""
    counts = usable.value_counts()
    candidates = set(counts[counts == counts.max()].index.astype(str))
    for value in reversed(usable.astype(str).tolist()):
        if value in candidates:
            return value
    return str(usable.iloc[-1])


def _shift_model_months(day: date, months: int) -> date:
    total = day.year * 12 + day.month - 1 + months
    year, month0 = divmod(total, 12)
    month = month0 + 1
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    last_day = [
        31, 29 if leap else 28, 31, 30, 31, 30,
        31, 31, 30, 31, 30, 31,
    ][month - 1]
    return date(year, month, min(day.day, last_day))


def predict_featured_calendar_detailed(
    clean: pd.DataFrame,
    model_state: dict,
    start: date,
    end: date,
    *,
    recent_months: int | None = RECENT_MONTHS,
) -> pd.DataFrame:
    trained = bool(model_state.get("trained"))
    cutoff = (
        _shift_model_months(start, -recent_months)
        if recent_months else None
    )
    business_days = [
        value.date() if hasattr(value, "date") else value
        for value in pd.bdate_range(start, end)
    ]
    rows: list[dict] = []
    for cu, group in _client_frames(clean).items():
        days = sorted({value.date() for value in group["fecha_laboral"]})
        operation_days = np.array(days)
        past_start = operation_days[operation_days < start]
        if len(past_start) == 0:
            continue
        if cutoff is not None and past_start.max() < cutoff:
            continue
        day_numbers = np.array([value.weekday() for value in days])
        dow_rates = np.array(
            [(day_numbers == weekday).mean() for weekday in range(7)]
        )
        average_volume = float(
            group["volumen_usd"].dropna().mean() or 0.0
        )
        direction, product, amount = _direction_and_product(group)
        channel = _dominant_channel(group)
        names = (
            group["nombre_cliente"].dropna().astype(str)
            if "nombre_cliente" in group else pd.Series(dtype=str)
        )
        name = names.iloc[-1] if len(names) else ""
        day_set = set(days)
        for day in business_days:
            past = operation_days[operation_days < day]
            features = _features_asof(
                past, day, dow_rates, average_volume
            )
            if features is None:
                continue
            rows.append({
                "fecha": day,
                "dia_semana": WEEKDAY_NAMES[day.weekday()].capitalize(),
                "cu": cu,
                "nombre_cliente": name,
                "canal": channel,
                "operacion_real": int(day in day_set),
                "direccion_esperada": direction,
                "producto_esperado": product,
                "monto_estimado_usd": round(amount, 0),
                **{feature: float(features[feature]) for feature in FEATURES},
            })

    if not rows:
        return pd.DataFrame(columns=EXPORT_COLUMNS)
    output = pd.DataFrame(rows)
    matrix = output[FEATURES].astype(float).to_numpy()
    if trained:
        probability_lr = model_state["logreg"].predict_proba(matrix)[:, 1]
        probability_gb = model_state["gb"].predict_proba(matrix)[:, 1]
        probability = 0.5 * probability_lr + 0.5 * probability_gb
        model_used = "Ensemble 50% LogReg + 50% GradientBoosting"
    else:
        probability = np.array([
            _heuristic_prob(dict(zip(FEATURES, values)))
            for values in matrix
        ])
        probability_lr = np.full(len(output), np.nan)
        probability_gb = np.full(len(output), np.nan)
        model_used = "Heurística por historial insuficiente"
    output["prob_logreg"] = probability_lr
    output["prob_gradient_boosting"] = probability_gb
    output["prob_ensemble"] = np.clip(probability, 0.0, 0.99)
    output["ranking_fecha"] = (
        output.groupby("fecha")["prob_ensemble"]
        .rank(method="first", ascending=False).astype(int)
    )
    output["modelo_usado"] = model_used
    output["clasificacion_50"] = np.where(
        output["prob_ensemble"] >= 0.50, "Probable", "No probable"
    )
    output["diferencia_gb_logreg"] = (
        output["prob_gradient_boosting"] - output["prob_logreg"]
    )
    return output[EXPORT_COLUMNS].sort_values(
        ["fecha", "prob_ensemble", "cu"],
        ascending=[True, False, True],
    ).reset_index(drop=True)


NAVY = "173D34"
WHITE = "FFFFFF"
INK = "20312D"
LINE = "D7E1DE"


def _configured_input(file_key: str) -> Path:
    if file_key not in FILES:
        valid_keys = ", ".join(FILES)
        raise ValueError(
            f"Archivo configurado desconocido: {file_key}. Opciones: {valid_keys}."
        )
    path = INPUT_DIR / FILES[file_key]
    if not path.is_file():
        raise FileNotFoundError(
            f"No existe el archivo configurado '{file_key}': {path}"
        )
    return path


def _default_input(file_key: str | None = None) -> Path:
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    if file_key:
        return _configured_input(file_key)

    preferred = INPUT_DIR / FILES[DEFAULT_FILE_KEY]
    if preferred.is_file():
        return preferred

    candidates = [
        path for path in INPUT_DIR.iterdir()
        if (
            path.is_file()
            and path.suffix.lower() in {".xlsx", ".xls", ".csv"}
            and not path.name.startswith(("~$", "."))
        )
    ]
    if not candidates:
        raise FileNotFoundError(
            f"No hay archivos de operaciones en {INPUT_DIR}. "
            "Copia allí un .xlsx, .xls o .csv, o pasa una ruta explícita."
        )
    return max(candidates, key=lambda path: path.stat().st_mtime)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Exporta el Calendario con 12 features y probabilidades por cliente-fecha."
    )
    parser.add_argument(
        "input", nargs="?", type=Path,
        help="Detalle .xlsx/.xls/.csv. Default: archivo más reciente de inputs/.",
    )
    parser.add_argument(
        "--file-key",
        choices=tuple(FILES),
        help=(
            "Usa uno de los nombres definidos en FILES: "
            + ", ".join(FILES)
            + "."
        ),
    )
    parser.add_argument("-o", "--output", type=Path, help="Ruta del .xlsx de salida.")
    parser.add_argument("--sheet", help="Hoja del Excel origen. Por defecto usa la primera.")
    parser.add_argument(
        "--schema", default="auto",
        choices=[
            "auto", "empresa_corporativa", "banca_empresa", "banca_corpo",
            "banca_negocio", "banca_institucional",
        ],
    )
    parser.add_argument("--start", type=date.fromisoformat, help="Inicio YYYY-MM-DD.")
    parser.add_argument("--end", type=date.fromisoformat, help="Fin YYYY-MM-DD.")
    parser.add_argument("--months", type=int, default=2, help="Meses si no se indica --end.")
    parser.add_argument("--recent-months", type=int, default=6)
    return parser.parse_args()


def _load_operations(path: Path, sheet: str | None, schema: str) -> tuple[pd.DataFrame, dict]:
    if not path.exists():
        raise FileNotFoundError(f"No existe el archivo de entrada: {path}")
    raw = _read_source(path, sheet)
    positioned, layout = map_columns_by_position(raw, schema)
    clean, metadata = normalize_operations(positioned)
    metadata["requested_schema"] = schema
    metadata["positional_layout"] = layout
    if clean.empty:
        raise ValueError("No quedaron operaciones válidas después de normalizar.")
    return clean, metadata


def _next_business_day(day: date) -> date:
    candidate = day + timedelta(days=1)
    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)
    return candidate


def _shift_months(day: date, months: int) -> date:
    total = day.year * 12 + day.month - 1 + months
    year, month0 = divmod(total, 12)
    month = month0 + 1
    next_month = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
    last = (next_month - timedelta(days=1)).day
    return date(year, month, min(day.day, last))


def _build_workbook(output: Path, detail: pd.DataFrame) -> None:
    """Crea una única hoja con una fila por cliente y fecha."""
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        suffix=".xlsx", prefix=".calendar_export_", dir=output.parent, delete=False
    ) as handle:
        temp_output = Path(handle.name)
    try:
        with pd.ExcelWriter(
            temp_output, engine="openpyxl"
        ) as writer:
            detail.to_excel(writer, sheet_name="Calendario", index=False)
            ws = writer.book["Calendario"]
            ws.sheet_view.showGridLines = False
            ws.sheet_view.zoomScale = 80
            ws.freeze_panes = "F2"
            ws.row_dimensions[1].height = 42

            for cell in ws[1]:
                cell.fill = PatternFill("solid", fgColor=NAVY)
                cell.font = Font(color=WHITE, bold=True, size=9)
                cell.alignment = Alignment(
                    horizontal="center",
                    vertical="center",
                    wrap_text=True,
                )
            thin = Side(style="thin", color=LINE)
            widths = {
                "fecha": 13, "dia_semana": 13, "cu": 16,
                "nombre_cliente": 42, "canal": 22, "operacion_real": 15,
                "direccion_esperada": 18, "producto_esperado": 18,
                "monto_estimado_usd": 20, "modelo_usado": 43,
                "clasificacion_50": 17,
            }
            for column, header in enumerate(EXPORT_COLUMNS, 1):
                ws.column_dimensions[get_column_letter(column)].width = widths.get(
                    header, max(13, min(25, len(header) + 2))
                )
            for row in range(2, ws.max_row + 1):
                ws.row_dimensions[row].height = 20
                for column in range(1, ws.max_column + 1):
                    cell = ws.cell(row, column)
                    cell.font = Font(color=INK, size=9)
                    cell.alignment = Alignment(vertical="center")
                    cell.border = Border(bottom=thin, right=thin)
                    if row % 2 == 0:
                        cell.fill = PatternFill("solid", fgColor="F4F7F6")

            column_index = {
                header: index for index, header in enumerate(EXPORT_COLUMNS, 1)
            }
            for row in range(2, ws.max_row + 1):
                ws.cell(row, column_index["fecha"]).number_format = "dd/mm/yyyy"
                ws.cell(row, column_index["monto_estimado_usd"]).number_format = (
                    '"$"#,##0'
                )
                for header in (
                    "dow_rate", "cadence_due", "dom_rate", "wom_dow_rate",
                    "prob_logreg", "prob_gradient_boosting", "prob_ensemble",
                    "diferencia_gb_logreg",
                ):
                    ws.cell(row, column_index[header]).number_format = "0.0%"

            if ws.max_row >= 2:
                for header in (
                    "prob_logreg", "prob_gradient_boosting", "prob_ensemble"
                ):
                    letter = get_column_letter(column_index[header])
                    probability_range = f"{letter}2:{letter}{ws.max_row}"
                    ws.conditional_formatting.add(
                        probability_range,
                        ColorScaleRule(
                            start_type="num",
                            start_value=0,
                            start_color="FEE2E2",
                            mid_type="num",
                            mid_value=0.5,
                            mid_color="FEF3C7",
                            end_type="num",
                            end_value=1,
                            end_color="86EFAC",
                        ),
                    )
                classification_column = column_index["clasificacion_50"]
                for row in range(2, ws.max_row + 1):
                    cell = ws.cell(row, classification_column)
                    cell.font = Font(
                        color="166534" if cell.value == "Probable" else "991B1B",
                        bold=True,
                        size=9,
                    )
            ws.auto_filter.ref = (
                f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"
            )
        temp_output.replace(output)
    finally:
        if temp_output.exists():
            temp_output.unlink()


def run(args: argparse.Namespace) -> Path:
    if args.input and args.file_key:
        raise ValueError("Usa una ruta de entrada o --file-key, no ambos.")
    input_path = args.input or _default_input(args.file_key)
    clean, _ = _load_operations(input_path, args.sheet, args.schema)
    latest = pd.to_datetime(clean["fecha_laboral"], errors="coerce").max()
    if pd.isna(latest):
        raise ValueError("No se pudo determinar la última fecha de operación.")
    start = args.start or _next_business_day(latest.date())
    end = args.end or (_shift_months(start, max(1, args.months)) - timedelta(days=1))
    if end < start:
        raise ValueError("--end debe ser igual o posterior a --start.")

    model = train_featured_models(clean)
    predictions = predict_featured_calendar_detailed(
        clean,
        model,
        start,
        end,
        recent_months=args.recent_months or None,
    )
    output = args.output or OUTPUT_DIR / "calendario_modelo_2_meses.xlsx"
    _build_workbook(output, predictions)
    return output.resolve()


def main() -> int:
    args = _parse_args()
    try:
        output = run(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
