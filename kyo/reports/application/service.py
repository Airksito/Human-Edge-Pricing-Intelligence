"""kyo/reports/application/service.py — adapta app_state.clean al esquema del
motor de Reportes FX y orquesta las sesiones de análisis (token efímero en
memoria, sin persistencia — igual que el laboratorio original)."""

from __future__ import annotations

import secrets
import threading

import pandas as pd

from kyo.reports.domain.engine import (
    AnalysisResult,
    analyze_operations,
    export_workbook,
    finalize_operations,
    normalize_target_source,
)
from kyo.reports.infrastructure import matrix_repository, target_repository
from kyo.shared.application.state import DataStatus, app_state
from kyo.shared.infrastructure.database import connection_scope

HE_OPS_MAP = {
    "fecha_laboral": "date", "cu": "cu", "nombre_cliente": "client", "producto": "product",
    "moneda": "currency", "tipo_ope": "operation_type", "canal": "channel",
    "volumen_usd": "volume", "spread": "spread", "rof": "rof", "trader": "trader",
    "cartera": "portfolio", "ejecutivo": "executive",
}

SESSIONS: dict[str, AnalysisResult] = {}
MAX_SESSIONS = 32
MAX_REPORT_TARGET_BYTES = 25 * 1024 * 1024
_SESSIONS_LOCK = threading.Lock()

REPORT_DIMENSIONS = {
    "executive": ("executive", "Ejecutivo"),
    "trader": ("trader", "Trader"),
    "portfolio": ("portfolio", "Cartera"),
}


def _matrix_portfolio_key(cartera: str) -> str:
    return str(cartera or "").strip() or "__all__"


def _clean_matrix_values(values: object, dimension: str) -> dict[str, float | int]:
    """Acepta sólo claves nombre|año|mes y metas numéricas no negativas."""
    if not isinstance(values, dict):
        raise ValueError("La matriz de metas no tiene un formato válido.")
    clean_values: dict[str, float | int] = {}
    for raw_key, raw_value in values.items():
        parts = str(raw_key).rsplit("|", 2)
        if len(parts) != 3 or not parts[0].strip():
            continue
        try:
            year = int(parts[1])
            month = int(parts[2])
            value = float(raw_value)
        except (TypeError, ValueError):
            continue
        if year not in {2025, 2026} or not 1 <= month <= 12 or value < 0:
            continue
        normalized_value: float | int = int(value) if value.is_integer() else value
        clean_values[f"{parts[0].strip()}|{year}|{month}"] = normalized_value
    return clean_values


def load_target_matrix(cartera: str = "", dimension: str = "executive") -> dict:
    dimension = dimension if dimension in REPORT_DIMENSIONS else "executive"
    with connection_scope() as conn:
        return matrix_repository.get(conn, _matrix_portfolio_key(cartera), dimension)


def save_target_matrix(*, cartera: str, dimension: str, values: object) -> dict:
    dimension = dimension if dimension in REPORT_DIMENSIONS else "executive"
    clean_values = _clean_matrix_values(values, dimension)
    with connection_scope() as conn:
        return matrix_repository.upsert(
            conn, _matrix_portfolio_key(cartera), dimension, clean_values
        )


class TargetTooLargeError(ValueError):
    """The uploaded target exceeds the local persistence safety limit."""


def _snapshot(cartera: str) -> tuple[DataStatus, pd.DataFrame | None, str | None]:
    with app_state._lock:
        status = app_state.data_status
        # Desde una carga nueva, Reporte FX usa siempre el universo de todos
        # los canales. El fallback mantiene compatibles los tests y sesiones
        # restauradas creadas antes de incorporar ``report_clean``.
        report_source = app_state.report_clean
        if report_source is None:
            report_source = app_state.clean
        clean = (
            report_source.copy()
            if status is DataStatus.READY and report_source is not None
            else None
        )
        filename = app_state.filename
    if clean is not None and cartera and "cartera" in clean.columns:
        clean = clean[clean["cartera"].astype(str) == cartera]
    return status, clean, filename


def _store_session(token: str, result: AnalysisResult) -> None:
    with _SESSIONS_LOCK:
        # Re-inserting a (vanishingly unlikely) duplicate token should still
        # make it the newest entry for retention purposes.
        SESSIONS.pop(token, None)
        SESSIONS[token] = result
        while len(SESSIONS) > MAX_SESSIONS:
            SESSIONS.pop(next(iter(SESSIONS)))


def get_context(cartera: str = "") -> dict:
    status, clean, filename = _snapshot(cartera)
    if status is not DataStatus.READY or clean is None or clean.empty:
        return {"ready": False, "filename": filename, "rows": 0, "latest_date": None}
    latest_date = None
    if "fecha_laboral" in clean.columns:
        max_date = clean["fecha_laboral"].max()
        if pd.notna(max_date):
            latest_date = str(pd.Timestamp(max_date).date())
    return {"ready": True, "filename": filename, "rows": int(len(clean)), "latest_date": latest_date}


def _dimension_operations(cartera: str, dimension: str) -> tuple[pd.DataFrame, str, list[str]]:
    status, clean, filename = _snapshot(cartera)
    if status is not DataStatus.READY or clean is None:
        raise ValueError("Carga primero el detalle de operaciones en Fuentes de datos.")
    dimension = dimension if dimension in REPORT_DIMENSIONS else "executive"
    source_column, label = REPORT_DIMENSIONS[dimension]
    renamed = clean.rename(columns=HE_OPS_MAP)
    if source_column not in renamed.columns:
        raise ValueError(f"El detalle de operaciones no contiene la dimensión {label}.")
    renamed["executive"] = renamed[source_column]
    operations, warnings = finalize_operations(renamed)
    if operations.empty:
        raise ValueError(f"El detalle no contiene operaciones válidas con {label} para generar metas.")
    return operations, filename or "Operaciones activas de Human Edge", warnings


def get_target_template(cartera: str = "", dimension: str = "executive") -> dict:
    """Genera la matriz 2025/2026 directamente desde el detalle activo."""
    operations, filename, warnings = _dimension_operations(cartera, dimension)
    period_operations = operations[operations["year"].isin([2025, 2026])].copy()
    if period_operations.empty:
        raise ValueError("El detalle no contiene operaciones válidas de 2025 o 2026.")
    grouped = period_operations.groupby(
        ["executive", "year", "month"], as_index=False
    ).agg(actual_rof=("rof", "sum"), actual_volume=("volume", "sum"), operations=("date", "size"))
    entities = []
    for name, rows in period_operations.groupby("executive", sort=True):
        entities.append({
            "name": str(name),
            "operations": int(len(rows)),
            "rof": float(rows["rof"].fillna(0).sum()),
        })
    dimension = dimension if dimension in REPORT_DIMENSIONS else "executive"
    saved = load_target_matrix(cartera, dimension)
    return {
        "filename": filename,
        "dimension": dimension,
        "dimensionLabel": REPORT_DIMENSIONS[dimension][1],
        "dimensions": [
            {"id": key, "label": spec[1]}
            for key, spec in REPORT_DIMENSIONS.items()
            if spec[0] in operations.columns
            and operations[spec[0]].astype(str).str.strip().ne("").any()
        ],
        "years": [2025, 2026],
        "entities": entities,
        "actuals": [
            {
                "name": str(row.executive), "year": int(row.year), "month": int(row.month),
                "actualRof": float(row.actual_rof or 0),
                "actualVolume": float(row.actual_volume or 0), "operations": int(row.operations),
            }
            for row in grouped.itertuples()
        ],
        "warnings": warnings,
        "savedTargets": saved["values"],
        "targetsUpdatedAt": saved["updatedAt"],
    }


def run_analysis_with_matrix(
    *, cartera: str, dimension: str, targets: list[dict], executive: str,
    cutoff: str | None,
) -> dict:
    operations, filename, op_warnings = _dimension_operations(cartera, dimension)
    if not isinstance(targets, list) or not targets:
        raise ValueError("Ingresa al menos una meta mensual para generar el reporte.")
    target_frame = pd.DataFrame(targets)
    required = {"name", "year", "month", "target"}
    if not required.issubset(target_frame.columns):
        raise ValueError("La matriz de metas está incompleta.")
    target_frame = target_frame.rename(columns={"name": "executive"})
    target_frame["year"] = pd.to_numeric(target_frame["year"], errors="coerce")
    target_frame["month"] = pd.to_numeric(target_frame["month"], errors="coerce")
    target_frame["target"] = pd.to_numeric(target_frame["target"], errors="coerce")
    target_frame["executive"] = target_frame["executive"].fillna("").astype(str).str.strip()
    target_frame = target_frame[
        target_frame["year"].isin([2025, 2026])
        & target_frame["month"].between(1, 12)
        & target_frame["executive"].ne("")
    ].copy()
    if target_frame.empty:
        raise ValueError("La matriz no contiene metas válidas para 2025 o 2026.")
    if not target_frame["target"].notna().any():
        raise ValueError("Ingresa al menos una meta mensual antes de generar el reporte.")
    # Generar el reporte también actúa como guardado síncrono, de modo que un
    # clic inmediato después de editar nunca dependa del debounce del browser.
    persisted_values = {
        f"{row['executive']}|{int(row['year'])}|{int(row['month'])}": row["target"]
        for _index, row in target_frame[target_frame["target"].notna()].iterrows()
    }
    save_target_matrix(
        cartera=cartera, dimension=dimension, values=persisted_values
    )
    actual = operations.groupby(["executive", "year", "month"], as_index=False).agg(
        official_rof=("rof", "sum"), official_volume=("volume", "sum")
    )
    target_frame = target_frame.merge(actual, on=["executive", "year", "month"], how="left")
    target_frame["official_rof"] = target_frame["official_rof"].fillna(0)
    target_frame["official_volume"] = target_frame["official_volume"].fillna(0)
    target_frame["reported_progress"] = None
    csv_frame = target_frame.rename(columns={
        "year": "AÑO", "month": "Mes", "target": "Meta", "official_rof": "ROF",
        "official_volume": "MONTO USD (formateado)", "reported_progress": "Avance",
        "executive": "nombres",
    })[["AÑO", "Mes", "Meta", "ROF", "MONTO USD (formateado)", "Avance", "nombres"]]
    targets_content = csv_frame.to_csv(index=False).encode("utf-8-sig")
    result = analyze_operations(
        operations, filename, targets_content, "Metas editadas en Human Edge.csv",
        cutoff=cutoff, executive=executive or None, target_schema="banca_negocio_mensual",
    )
    if op_warnings:
        result.payload["warnings"] = op_warnings + result.payload["warnings"]
    result.payload["dimension"] = dimension
    result.payload["dimensionLabel"] = REPORT_DIMENSIONS.get(dimension, REPORT_DIMENSIONS["executive"])[1]
    result.payload["dashboard"]["filters"]["dimensionLabel"] = result.payload["dimensionLabel"]
    result.payload["dashboard"]["source_labels"]["official"] = "Metas editadas en Human Edge"
    result.payload["dashboard"]["source_labels"]["monthly_charts"] = "detalle de operaciones + metas editadas"
    token = secrets.token_urlsafe(12)
    _store_session(token, result)
    return {**result.payload, "token": token}


def save_target(
    content: bytes,
    filename: str,
    content_type: str | None = None,
    target_schema: str | None = "auto",
) -> tuple[dict, bool]:
    """Validate and persist a target file, deduplicating its exact bytes."""
    if len(content) > MAX_REPORT_TARGET_BYTES:
        raise TargetTooLargeError("El archivo de metas supera el límite de 25 MiB.")
    source_schema, frame, _warnings = normalize_target_source(
        content, filename, schema=target_schema
    )
    if frame.empty:
        raise ValueError("El archivo de metas y resultados no contiene filas utilizables.")
    with connection_scope() as conn:
        return target_repository.upsert(
            conn,
            content=content,
            filename=filename,
            content_type=content_type,
            source_schema=source_schema,
            rows=int(len(frame)),
        )


def list_targets() -> list[dict]:
    with connection_scope() as conn:
        return target_repository.list_all(conn)


def load_target(target_id: str, *, mark_used: bool = False) -> dict | None:
    with connection_scope() as conn:
        target = target_repository.get(conn, target_id, include_content=True)
        if target is not None and mark_used:
            metadata = target_repository.touch(conn, target_id)
            if metadata:
                target.update(metadata)
        return target


def delete_target(target_id: str) -> bool:
    with connection_scope() as conn:
        return target_repository.delete(conn, target_id)


def run_analysis(
    cartera: str,
    executive: str,
    cutoff: str | None,
    target_schema: str | None,
    targets_content: bytes,
    targets_filename: str,
    target_metadata: dict | None = None,
) -> dict:
    status, clean, filename = _snapshot(cartera)
    if status is not DataStatus.READY or clean is None:
        raise ValueError("Carga primero el detalle de operaciones en Fuentes de datos.")
    renamed = clean.rename(columns=HE_OPS_MAP)
    operations, op_warnings = finalize_operations(renamed)
    label = filename or "Operaciones activas de Human Edge"
    result = analyze_operations(
        operations, label, targets_content, targets_filename,
        cutoff=cutoff, executive=executive or None, target_schema=target_schema,
    )
    if op_warnings:
        result.payload["warnings"] = op_warnings + result.payload["warnings"]
    token = secrets.token_urlsafe(12)
    _store_session(token, result)
    payload = {**result.payload, "token": token}
    if target_metadata is not None:
        payload["target"] = target_metadata
    return payload


def get_export(token: str) -> bytes | None:
    with _SESSIONS_LOCK:
        result = SESSIONS.get(token)
    if result is None:
        return None
    return export_workbook(result)
