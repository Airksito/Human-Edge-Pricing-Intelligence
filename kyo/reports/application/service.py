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
from kyo.reports.infrastructure import target_repository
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


class TargetTooLargeError(ValueError):
    """The uploaded target exceeds the local persistence safety limit."""


def _snapshot(cartera: str) -> tuple[DataStatus, pd.DataFrame | None, str | None]:
    with app_state._lock:
        status = app_state.data_status
        clean = (
            app_state.clean.copy()
            if status is DataStatus.READY and app_state.clean is not None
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
