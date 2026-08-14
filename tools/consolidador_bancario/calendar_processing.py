"""Procesamiento independiente del Calendario HE para la app bancaria."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from io import BytesIO
import importlib.util
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from consolidation import normalize_source


ROOT = Path(__file__).resolve().parent
CALENDAR_ENGINE_PATH = (
    ROOT.parent / "calendar_model_export" / "export_calendar_model.py"
)


def _load_calendar_engine():
    if not CALENDAR_ENGINE_PATH.is_file():
        raise RuntimeError(
            "No se encontró el motor independiente de Calendario en "
            f"{CALENDAR_ENGINE_PATH}."
        )
    spec = importlib.util.spec_from_file_location(
        "banking_consolidator_calendar_engine",
        CALENDAR_ENGINE_PATH,
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("No se pudo cargar el motor independiente de Calendario.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


calendar_engine = _load_calendar_engine()
EXPORT_COLUMNS = tuple(calendar_engine.EXPORT_COLUMNS)


@dataclass(slots=True)
class CalendarResult:
    workbook: bytes
    files: int
    source_rows: int
    operation_rows: int
    rows: int
    clients: int
    start: date
    end: date


def _features_from_prepared_days(
    ordinals: np.ndarray,
    month_days: np.ndarray,
    week_months: np.ndarray,
    week_days: np.ndarray,
    cumulative_gaps: np.ndarray,
    day: date,
    dow_rates: np.ndarray,
    average_volume: float,
) -> dict | None:
    """Equivalente vectorizado de _features_asof para un cliente."""
    day_ordinal = day.toordinal()
    past_count = int(np.searchsorted(ordinals, day_ordinal, side="left"))
    if past_count == 0:
        return None

    days_since = day_ordinal - int(ordinals[past_count - 1])
    if past_count >= 2:
        average_gap = float(
            min(cumulative_gaps[past_count - 2] / (past_count - 1), 90.0)
        )
    else:
        average_gap = 30.0

    def recent_count(window: int) -> int:
        first = int(np.searchsorted(ordinals, day_ordinal - window, side="left"))
        return past_count - min(first, past_count)

    dom_hits = int(
        np.count_nonzero(
            np.abs(month_days[:past_count] - day.day) <= 2
        )
    )
    target_week = min(5, ((day.day - 1) // 7) + 1)
    wom_dow_hits = int(
        np.count_nonzero(
            (week_months[:past_count] == target_week)
            & (week_days[:past_count] == day.weekday())
        )
    )
    return {
        "days_since_last": min(days_since, 180),
        "ops_7d": recent_count(7),
        "ops_30d": recent_count(30),
        "ops_90d": recent_count(90),
        "dow_rate": (
            float(dow_rates[day.weekday()])
            if day.weekday() < 5
            else 0.0
        ),
        "month_end": 1.0 if day.day >= 25 else 0.0,
        "avg_gap_days": average_gap,
        "ops_so_far": float(min(past_count, 500)),
        "log_avg_volume": float(np.log1p(max(average_volume, 0.0))),
        "cadence_due": calendar_engine._cadence_due(
            days_since, average_gap
        ),
        "dom_rate": dom_hits / float(past_count),
        "wom_dow_rate": wom_dow_hits / float(past_count),
    }


def _prepared_days(days: list[date]) -> tuple[np.ndarray, ...]:
    ordinals = np.fromiter(
        (value.toordinal() for value in days), dtype=np.int64
    )
    month_days = np.fromiter(
        (value.day for value in days), dtype=np.int16
    )
    week_months = np.fromiter(
        (min(5, ((value.day - 1) // 7) + 1) for value in days),
        dtype=np.int8,
    )
    week_days = np.fromiter(
        (value.weekday() for value in days), dtype=np.int8
    )
    cumulative_gaps = np.cumsum(np.diff(ordinals), dtype=np.int64)
    return ordinals, month_days, week_months, week_days, cumulative_gaps


def build_training_set_fast(
    clean: pd.DataFrame, seed: int = 42
) -> pd.DataFrame:
    """Construye el mismo dataset causal evitando recorridos cuadráticos."""
    rng = np.random.default_rng(seed)
    rows: list[dict] = []
    for cu, group in calendar_engine._client_frames(clean).items():
        days = sorted(
            {value.date() for value in group["fecha_laboral"]}
        )
        if len(days) < 3:
            continue
        day_set = set(days)
        prepared = _prepared_days(days)
        day_numbers = prepared[3]
        dow_rates = np.array(
            [
                (day_numbers == weekday).mean()
                for weekday in range(7)
            ]
        )
        average_volume = float(
            group["volumen_usd"].dropna().mean() or 0.0
        )
        negatives = [
            value
            for value in pd.bdate_range(days[0], days[-1]).date
            if value not in day_set
        ]
        negative_count = min(
            len(negatives), len(days) * calendar_engine.NEG_RATIO
        )
        negatives = (
            list(
                rng.choice(
                    np.array(negatives),
                    size=negative_count,
                    replace=False,
                )
            )
            if negative_count
            else []
        )
        labeled_days = (
            [(value, 1) for value in days[1:]]
            + [(value, 0) for value in negatives]
        )
        for day, label in labeled_days:
            features = _features_from_prepared_days(
                *prepared,
                day,
                dow_rates,
                average_volume,
            )
            if features is not None:
                rows.append({**features, "label": label, "cu": cu})
    return pd.DataFrame(rows)


def train_featured_models_fast(clean: pd.DataFrame) -> dict:
    """Mismos estimadores e hiperparámetros con features equivalentes."""
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    dataset = build_training_set_fast(clean)
    if (
        len(dataset) < calendar_engine.MIN_ROWS
        or dataset["label"].nunique() < 2
    ):
        return {
            "trained": False,
            "rows": int(len(dataset)),
            "message": f"Historial insuficiente ({len(dataset)} filas).",
        }
    if len(dataset) > calendar_engine.MAX_TRAIN_ROWS:
        fraction = calendar_engine.MAX_TRAIN_ROWS / len(dataset)
        dataset = dataset.groupby(
            "label", group_keys=False, sort=False
        ).sample(frac=fraction, random_state=42)

    matrix = dataset[calendar_engine.FEATURES].astype(float).to_numpy()
    labels = dataset["label"].astype(int).to_numpy()
    logreg = Pipeline(
        [
            ("scale", StandardScaler()),
            (
                "clf",
                LogisticRegression(
                    max_iter=400,
                    C=1.0,
                    class_weight="balanced",
                ),
            ),
        ]
    )
    logreg.fit(matrix, labels)
    gradient_boosting = GradientBoostingClassifier(
        n_estimators=calendar_engine.GB_BASE_ESTIMATORS,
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
        "estimators": calendar_engine.GB_BASE_ESTIMATORS,
        "features": list(calendar_engine.FEATURE_SCHEMA),
        "message": (
            "Ensemble LogReg + GradientBoosting "
            f"({calendar_engine.GB_BASE_ESTIMATORS} árboles) entrenado "
            f"con {len(dataset)} días-cliente."
        ),
    }


def predict_featured_calendar_detailed_fast(
    clean: pd.DataFrame,
    model_state: dict,
    start: date,
    end: date,
    *,
    recent_months: int | None = calendar_engine.RECENT_MONTHS,
) -> pd.DataFrame:
    """Predicción equivalente con features preparadas una vez por cliente."""
    trained = bool(model_state.get("trained"))
    cutoff = (
        calendar_engine._shift_model_months(start, -recent_months)
        if recent_months
        else None
    )
    business_days = [
        value.date() if hasattr(value, "date") else value
        for value in pd.bdate_range(start, end)
    ]
    rows: list[dict] = []
    for cu, group in calendar_engine._client_frames(clean).items():
        days = sorted(
            {value.date() for value in group["fecha_laboral"]}
        )
        prepared = _prepared_days(days)
        start_ordinal = start.toordinal()
        past_start_count = int(
            np.searchsorted(prepared[0], start_ordinal, side="left")
        )
        if past_start_count == 0:
            continue
        if (
            cutoff is not None
            and int(prepared[0][past_start_count - 1])
            < cutoff.toordinal()
        ):
            continue

        day_numbers = prepared[3]
        dow_rates = np.array(
            [
                (day_numbers == weekday).mean()
                for weekday in range(7)
            ]
        )
        average_volume = float(
            group["volumen_usd"].dropna().mean() or 0.0
        )
        direction, product, amount = (
            calendar_engine._direction_and_product(group)
        )
        channel = calendar_engine._dominant_channel(group)
        names = (
            group["nombre_cliente"].dropna().astype(str)
            if "nombre_cliente" in group
            else pd.Series(dtype=str)
        )
        name = names.iloc[-1] if len(names) else ""
        day_set = set(days)
        for day in business_days:
            features = _features_from_prepared_days(
                *prepared,
                day,
                dow_rates,
                average_volume,
            )
            if features is None:
                continue
            rows.append(
                {
                    "fecha": day,
                    "dia_semana": (
                        calendar_engine.WEEKDAY_NAMES[
                            day.weekday()
                        ].capitalize()
                    ),
                    "cu": cu,
                    "nombre_cliente": name,
                    "canal": channel,
                    "operacion_real": int(day in day_set),
                    "direccion_esperada": direction,
                    "producto_esperado": product,
                    "monto_estimado_usd": round(amount, 0),
                    **{
                        feature: float(features[feature])
                        for feature in calendar_engine.FEATURES
                    },
                }
            )

    if not rows:
        return pd.DataFrame(columns=EXPORT_COLUMNS)
    output = pd.DataFrame(rows)
    matrix = (
        output[calendar_engine.FEATURES]
        .astype(float)
        .to_numpy()
    )
    if trained:
        probability_lr = model_state["logreg"].predict_proba(
            matrix
        )[:, 1]
        probability_gb = model_state["gb"].predict_proba(
            matrix
        )[:, 1]
        probability = 0.5 * probability_lr + 0.5 * probability_gb
        model_used = (
            "Ensemble 50% LogReg + 50% GradientBoosting"
        )
    else:
        probability = np.array(
            [
                calendar_engine._heuristic_prob(
                    dict(
                        zip(calendar_engine.FEATURES, values)
                    )
                )
                for values in matrix
            ]
        )
        probability_lr = np.full(len(output), np.nan)
        probability_gb = np.full(len(output), np.nan)
        model_used = "Heurística por historial insuficiente"

    output["prob_logreg"] = probability_lr
    output["prob_gradient_boosting"] = probability_gb
    output["prob_ensemble"] = np.clip(probability, 0.0, 0.99)
    output["ranking_fecha"] = (
        output.groupby("fecha")["prob_ensemble"]
        .rank(method="first", ascending=False)
        .astype(int)
    )
    output["modelo_usado"] = model_used
    output["clasificacion_50"] = np.where(
        output["prob_ensemble"] >= 0.50,
        "Probable",
        "No probable",
    )
    output["diferencia_gb_logreg"] = (
        output["prob_gradient_boosting"]
        - output["prob_logreg"]
    )
    return (
        output[list(EXPORT_COLUMNS)]
        .sort_values(
            ["fecha", "prob_ensemble", "cu"],
            ascending=[True, False, True],
        )
        .reset_index(drop=True)
    )


def build_calendar_workbook_fast(
    detail: pd.DataFrame,
    *,
    blank_client_names: bool = False,
) -> bytes:
    """Escribe el Calendario una sola vez y con uso de memoria constante."""
    output = BytesIO()
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Calendario")
    sheet.freeze_panes = "F2"
    sheet.sheet_view.showGridLines = False
    sheet.sheet_view.zoomScale = 80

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
        sheet.column_dimensions[get_column_letter(index)].width = (
            widths.get(header, max(13, min(25, len(header) + 2)))
        )

    header_fill = PatternFill("solid", fgColor="173D34")
    header_font = Font(color="FFFFFF", bold=True, size=9)
    header_alignment = Alignment(
        horizontal="center",
        vertical="center",
        wrap_text=True,
    )
    header_cells = []
    for header in EXPORT_COLUMNS:
        cell = WriteOnlyCell(sheet, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_alignment
        header_cells.append(cell)
    sheet.append(header_cells)

    percent_columns = {
        "dow_rate",
        "cadence_due",
        "dom_rate",
        "wom_dow_rate",
        "prob_logreg",
        "prob_gradient_boosting",
        "prob_ensemble",
        "diferencia_gb_logreg",
    }
    date_index = EXPORT_COLUMNS.index("fecha")
    client_name_index = EXPORT_COLUMNS.index("nombre_cliente")
    amount_index = EXPORT_COLUMNS.index("monto_estimado_usd")
    percent_indexes = {
        EXPORT_COLUMNS.index(column) for column in percent_columns
    }
    for values in detail.itertuples(index=False, name=None):
        row = []
        for index, value in enumerate(values):
            if blank_client_names and index == client_name_index:
                value = None
            if value is pd.NA or value is pd.NaT:
                value = None
            elif hasattr(value, "to_pydatetime"):
                value = value.to_pydatetime()
            elif isinstance(value, np.generic):
                value = value.item()
            if index == date_index:
                cell = WriteOnlyCell(sheet, value=value)
                cell.number_format = "dd/mm/yyyy"
                row.append(cell)
            elif index == amount_index:
                cell = WriteOnlyCell(sheet, value=value)
                cell.number_format = '"$"#,##0'
                row.append(cell)
            elif index in percent_indexes:
                cell = WriteOnlyCell(sheet, value=value)
                cell.number_format = "0.0%"
                row.append(cell)
            else:
                row.append(value)
        sheet.append(row)

    last_column = get_column_letter(len(EXPORT_COLUMNS))
    last_row = len(detail) + 1
    sheet.auto_filter.ref = f"A1:{last_column}{last_row}"
    if len(detail):
        for header in (
            "prob_logreg",
            "prob_gradient_boosting",
            "prob_ensemble",
        ):
            column = get_column_letter(EXPORT_COLUMNS.index(header) + 1)
            sheet.conditional_formatting.add(
                f"{column}2:{column}{last_row}",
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
    workbook.save(output)
    return output.getvalue()


def process_calendar_file(
    source: tuple[bytes, str, str],
    *,
    start: str | date | None = None,
    end: str | date | None = None,
    months: int = 2,
    recent_months: int = 6,
    blank_client_names: bool = False,
    channel_filter: object = None,
    progress: Callable[[str, int], None] | None = None,
) -> CalendarResult:
    """Normaliza un detalle y devuelve su propio Excel de 28 columnas."""
    if not 1 <= int(months) <= 12:
        raise ValueError("La ventana debe estar entre 1 y 12 meses.")
    if not 0 <= int(recent_months) <= 60:
        raise ValueError("La actividad reciente debe estar entre 0 y 60 meses.")

    report = progress or (lambda _phase, _percent: None)
    content, filename, schema = source
    report("Leyendo y normalizando", 10)
    normalized = normalize_source(
        content,
        filename,
        schema,
        selected_channel_values=channel_filter,
    )
    operations = normalized.frame.copy()
    operations = operations.drop_duplicates(keep="first").reset_index(drop=True)
    report("Preparando historial", 35)
    latest = pd.to_datetime(
        operations["fecha_laboral"], errors="coerce"
    ).max()
    if pd.isna(latest):
        raise ValueError("No se pudo determinar la última fecha de operación.")

    start_date = _parse_date(start, "fecha de inicio")
    end_date = _parse_date(end, "fecha de fin")
    start_date = start_date or calendar_engine._next_business_day(latest.date())
    end_date = end_date or (
        calendar_engine._shift_months(start_date, int(months))
        - timedelta(days=1)
    )
    if end_date < start_date:
        raise ValueError("La fecha de fin debe ser igual o posterior al inicio.")

    model = train_featured_models_fast(operations)
    report("Generando predicciones", 60)
    predictions = predict_featured_calendar_detailed_fast(
        operations,
        model,
        start_date,
        end_date,
        recent_months=int(recent_months) or None,
    )
    predictions = predictions.reindex(columns=EXPORT_COLUMNS)

    report("Creando Excel", 82)
    workbook = build_calendar_workbook_fast(
        predictions,
        blank_client_names=blank_client_names,
    )
    report("Calendario listo", 100)

    return CalendarResult(
        workbook=workbook,
        files=1,
        source_rows=normalized.source_rows,
        operation_rows=len(operations),
        rows=len(predictions),
        clients=int(predictions["cu"].nunique()) if not predictions.empty else 0,
        start=start_date,
        end=end_date,
    )


def _parse_date(value: str | date | None, label: str) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ValueError(f"La {label} no es válida.") from exc
