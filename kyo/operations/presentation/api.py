"""api/data.py — /api/data/*"""

from __future__ import annotations
import logging
import math
import re
from datetime import datetime
from fastapi.concurrency import run_in_threadpool
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, UploadFile, File, Form
from fastapi.responses import Response

from kyo.shared.application.state import app_state, DataStatus
from kyo.shared.domain.contact import InvalidPhone, normalize_phone
from kyo.operations.application.orchestrator import run_upload, restore_last_upload
from kyo.shared.infrastructure.database import connection_scope
from kyo.shared.infrastructure import upload_history_repository as history_db
from kyo.clients.infrastructure import overrides_repository as overrides_db
from kyo.clients.infrastructure import followups_repository as followups_db
from kyo import settings as config
from kyo.operations.domain import catalog
from kyo.pricing.application.benchmark import (
    benchmark_for,
    client_trend,
    forward_opportunity,
)

router = APIRouter()
logger = logging.getLogger("kyo.api.data")
MAX_CONSOLIDATION_FILES = 12
MAX_CONSOLIDATION_FILE_BYTES = 50 * 1024 * 1024
MAX_CONSOLIDATION_TOTAL_BYTES = 250 * 1024 * 1024


@router.post("/api/data/upload")
async def upload(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    file_schema: str = Form("auto", alias="schema"),
):
    if app_state.data_status == DataStatus.PROCESSING:
        raise HTTPException(409, "Upload in progress")
    file_bytes = await file.read()
    filename   = file.filename or "upload.xlsx"
    try:
        run_upload(file_bytes, filename, schema=file_schema)
    except Exception as exc:
        with connection_scope() as conn:
            history_db.insert(conn, "transactions", filename, 0, status="error", message=str(exc))
        raise HTTPException(500, f"Upload failed: {exc}") from exc
    rows = int((app_state.payload or {}).get("operationsCount") or 0)
    meta = (app_state.payload or {}).get("meta") or {}
    message = _upload_history_message(meta)
    with connection_scope() as conn:
        history_db.insert(conn, "transactions", filename, rows, status="processed", message=message)
    return {"status": "processing", "filename": filename, "meta": meta}


@router.get("/api/data/upload-status")
async def upload_status():
    return app_state.to_status_dict()


@router.post("/api/data/consolidate")
async def consolidate_operations(
    files: list[UploadFile] = File(...),
    portfolio_types: list[str] = Form(...),
    schemas: list[str] = Form(...),
    channels: list[str] | None = Form(None),
    activate: bool = Form(False),
):
    """Normaliza varios detalles y devuelve un solo Excel consolidado."""
    if not 1 <= len(files) <= MAX_CONSOLIDATION_FILES:
        raise HTTPException(
            400,
            f"Se permiten entre 1 y {MAX_CONSOLIDATION_FILES} archivos.",
        )
    if len(portfolio_types) != len(files) or len(schemas) != len(files):
        raise HTTPException(
            400,
            "Cada archivo debe tener un tipo de cartera y un formato.",
        )
    if activate and any(
        str(portfolio_type).strip().lower() == "vpc"
        for portfolio_type in portfolio_types
    ):
        raise HTTPException(
            400,
            "Los consolidados con VPC se pueden descargar, pero no activar "
            "como detalle de operaciones.",
        )

    sources: list[tuple[bytes, str, str, str]] = []
    total_bytes = 0
    for file, portfolio_type, schema in zip(
        files, portfolio_types, schemas
    ):
        content = await file.read()
        if len(content) > MAX_CONSOLIDATION_FILE_BYTES:
            raise HTTPException(
                413,
                f"{file.filename}: supera el máximo de 50 MB.",
            )
        total_bytes += len(content)
        if total_bytes > MAX_CONSOLIDATION_TOTAL_BYTES:
            raise HTTPException(
                413,
                "El conjunto de archivos supera el máximo de 250 MB.",
            )
        sources.append((
            content,
            file.filename or "detalle_operaciones.xlsx",
            portfolio_type,
            schema,
        ))

    try:
        from kyo.operations.application.consolidation import (
            consolidate_operation_files,
        )

        result = await run_in_threadpool(
            consolidate_operation_files, sources, channels
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        logger.exception("operations consolidation failed")
        raise HTTPException(
            500, f"No se pudo consolidar: {exc}"
        ) from exc

    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename = f"detalle_operaciones_consolidado_{stamp}.xlsx"
    if activate:
        if app_state.data_status == DataStatus.PROCESSING:
            raise HTTPException(409, "Ya existe una carga en proceso.")
        try:
            await run_in_threadpool(
                run_upload, result.workbook, filename, "auto", channels
            )
            meta = (app_state.payload or {}).get("meta") or {}
            with connection_scope() as conn:
                history_db.insert(
                    conn,
                    "transactions",
                    filename,
                    result.rows,
                    status="processed",
                    message=(
                        f"Consolidado · {result.files} archivos · "
                        f"{result.clients} clientes"
                    ),
                )
        except Exception as exc:
            logger.exception("consolidated dataset activation failed")
            raise HTTPException(
                500, f"Se consolidó, pero no se pudo activar: {exc}"
            ) from exc
    return Response(
        content=result.workbook,
        media_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Consolidated-Rows": str(result.rows),
            "X-Source-Rows": str(result.source_rows),
            "X-Source-Files": str(result.files),
            "X-Duplicates-Removed": str(result.duplicates_removed),
            "X-Unique-Clients": str(result.clients),
            "X-Dataset-Activated": "true" if activate else "false",
        },
    )


@router.get("/api/data/upload-history")
async def upload_history(dataset: str = "transactions"):
    with connection_scope() as conn:
        return {"ok": True, "items": history_db.list_for(conn, dataset)}


@router.post("/api/data/upload-history/delete")
async def delete_upload_history(request: Request):
    data = await request.json()
    row_id = str(data.get("id") or "").strip()
    if not row_id:
        raise HTTPException(400, "id required")
    with connection_scope() as conn:
        deleted = history_db.delete(conn, row_id)
    return {"ok": True, "deleted": deleted}


_TEMPLATE_COLUMNS = {
    "operations": ["Fecha Laboral", "CU", "Nombre Cliente", "Producto", "Moneda",
                   "Tipo Ope", "Volumen USD", "Spread", "Canal", "Ticket", "Trader"],
    "operations_negocio": ["Fecha Laboral", "Nombre Cliente", "DOC / RUC", "CU", "Moneda",
                           "Tipo Ope", "Canal", "Canal de Atención", "Ticket", "Spread",
                           "Volumen USD", "ROF", "USD/PEN", "USD/PENTR", "DIV/USD",
                           "DIV/USDTR", "Volumen DIV", "Trader", "Nivel 1", "Nivel 2",
                           "Nivel 3", "Ejecutivo", "Cód Murex", "Num Ope", "Fecha CAM",
                           "Hora", "Tipo Transacción"],
    "operations_negocio_real_estate": [
        "FECLABORAL", "Dia", "Año", "Mes", "AñoMes", "Semana",
        "Día de sem", "SECTORISTA", "CLIENTE", "GRUPO ECONOMICO",
        "CODUNICO", "NUM_DOC", "TICKET", "CANGEN", "CANAL", "TIPO_OP",
        "UTILIDAD", "MONTO_USD", "MONEDA", "CODOPERACION", "NUM_OP",
        "PRODUCTO", "SPREAD", "FLAG",
    ],
    "operations_empresa": [
        "Fecha Laboral", "CU", "Nombre Cliente", "Producto", "Moneda",
        "Tipo Ope", "ROF", "Volumen DIV", "Volumen USD", "Spread",
        "USD/PEN", "DIV/USD", "USD/PENTR", "DIV/USDTR", "Canal",
        "DOC / RUC", "Cód Murex", "Cód Told", "Ticket",
        "Trader de la Cartera Actual", "Nivel 1", "Nivel 2", "Nivel 3",
        "Ejecutivo", "Structure",
    ],
    "operations_corpo": [
        "Fecha Laboral", "CU", "Nombre Cliente", "Producto", "Moneda",
        "Tipo Ope", "ROF", "Volumen DIV", "Volumen USD", "Spread",
        "USD/PEN", "DIV/USD", "USD/PENTR", "DIV/USDTR", "Canal",
        "DOC / RUC", "Cód Murex", "Cód Told", "Ticket", "Nivel 1",
        "Nivel 2", "SECTORISTA", "STRUCTURE", "TYPOLOGY_GROUP",
        "Trader Cartera Actual",
    ],
    "operations_institucional": [
        "Fecha Laboral", "CU", "Nombre Cliente", "Producto", "Moneda",
        "Tipo Ope", "ROF", "Volumen DIV", "Volumen USD", "Spread",
        "USD/PEN", "DIV/USD", "USD/PENTR", "DIV/USDTR", "Canal",
        "OFICINA", "Cód Murex", "Cód Told", "Ticket", "Nivel 1",
        "Nivel 2", "Sectorista", "STRUCTURE",
    ],
    "quotes": ["Fecha", "Hora", "CU", "Nombre Cliente", "Producto", "Moneda", "Tipo Ope",
               "Spread Cotizado", "Estado", "Motivo Rechazo", "Spread Competidor",
               "Contraoferta", "Volumen USD", "Trader", "Notas"],
}


@router.get("/api/data/template")
async def download_template(dataset: str = "operations"):
    key = dataset.lower()
    if key in {"banca_negocio", "operations_banca_negocio"}:
        key = "operations_negocio"
    if key in {
        "banca_negocio_real_estate", "operations_banca_negocio_real_estate"
    }:
        key = "operations_negocio_real_estate"
    key = {
        "banca_empresa": "operations_empresa",
        "banca_corpo": "operations_corpo",
        "banca_institucional": "operations_institucional",
    }.get(key, key)
    cols = _TEMPLATE_COLUMNS.get(key)
    if not cols:
        raise HTTPException(400, f"Plantilla desconocida: {dataset}")
    csv_bytes = (";".join(cols) + "\r\n").encode("utf-8-sig")
    fname_map = {
        "operations": "plantilla_operaciones.csv",
        "operations_negocio": "plantilla_banca_negocio.csv",
        "operations_negocio_real_estate": "plantilla_banca_negocio_real_estate.csv",
        "operations_empresa": "plantilla_banca_empresa.csv",
        "operations_corpo": "plantilla_banca_corpo.csv",
        "operations_institucional": "plantilla_banca_institucional.csv",
        "quotes": "plantilla_rechazos.csv",
    }
    fname = fname_map.get(key, "plantilla.csv")
    return Response(content=csv_bytes, media_type="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={fname}"})


@router.get("/api/data/state")
async def data_state():
    # Always return a complete payload structure, using demo data when not ready.
    # This keeps the loading system consistent with the old version.
    if app_state.is_ready:
        pl = app_state.payload
        light = _sanitize(dict(pl))
        light["operations"] = []
        light["operationsCount"] = pl.get("operationsCount", 0)
        _attach_forward_opportunities(light)
        # Aplicar correcciones manuales (nombre/sector/segmento) sobre el roster.
        if isinstance(light.get("clients"), list):
            try:
                with connection_scope() as conn:
                    overrides_db.apply_to_clients(conn, light["clients"])
            except Exception as exc:  # nunca romper el estado por un override
                logger.warning("client overrides apply failed: %s", exc)
        return {**light, "status": "ready", "data_mode": "uploaded",
                "model_status": app_state.model_status.value}
    else:
        # Return demo structure when not ready to avoid "Cannot read properties of undefined" errors
        return {
            "status": app_state.data_status.value,
            "data_mode": "demo",
            "mode": "demo",
            "filename": app_state.filename,
            "clients": [],
            "operations": [],
            "operationsCount": 0,
            "allQuotes": [],
            "products": catalog.PRODUCT_CATALOG,
            "channels": catalog.CHANNELS,
            "traders": catalog.TRADERS,
            "carteras": [],
            "tipo": catalog.OPERATION_TYPES,
            "meta": {},
            "model": {
                "trained": False,
                "type": "—",
                "message": app_state.error or "Cargando...",
                "diagnostics": {},
            },
            "model_status": app_state.model_status.value,
        }


def _attach_forward_opportunities(payload: dict) -> None:
    """Añade al roster la oportunidad de Forward calculada por cliente.

    La API de estado no conoce el perfil local del usuario. Calcula la señal
    canónica de Banca Empresa y el frontend decide si la expone. Esto evita
    recalcularla al abrir cada fila o depender de una simulación previa.
    """
    clients = payload.get("clients")
    index = app_state.benchmark_index
    if not isinstance(clients, list) or not isinstance(index, dict) or not index:
        return
    for client in clients:
        if not isinstance(client, dict):
            continue
        cu = str(client.get("cu") or "")
        stats = client.get("stats") or {}
        amount = stats.get("avgTicketUSD") or client.get("vol")
        trend = client_trend(index, cu)
        benchmark = benchmark_for(index, cu, amount)
        client["forwardOpportunity"] = forward_opportunity(
            "Banca Empresa",
            trend,
            client.get("product") or stats.get("mainProduct"),
            benchmark,
        )


@router.post("/api/clients/override")
async def client_override(request: Request):
    """Guarda una corrección de cliente (nombre/sector/segmento/teléfono) por CU.
    Se aplica sobre el libro para todos los usuarios y sobrevive recargas."""
    data = await request.json()
    cu = data.get("cu")
    if not cu:
        raise HTTPException(400, "cu required")
    changes = {k: data.get(k) for k in overrides_db.FIELDS if k in data}
    if changes.get("phone"):
        try:
            changes["phone"] = normalize_phone(changes["phone"])
        except InvalidPhone as exc:
            raise HTTPException(400, str(exc)) from exc
    with connection_scope() as conn:
        saved = overrides_db.upsert(conn, cu, changes)
    # Reflejar en el payload en memoria para que el siguiente /state ya lo traiga
    # aunque no se vuelva a aplicar (defensa extra) y para consistencia inmediata.
    try:
        clients = (app_state.payload or {}).get("clients")
        if isinstance(clients, list) and saved:
            for c in clients:
                if str(c.get("cu")) == str(cu):
                    for f in overrides_db.FIELDS:
                        if saved.get(f) not in (None, ""):
                            c[f] = saved[f]
                    break
    except Exception:
        pass
    return {"ok": True, "override": saved}


@router.get("/api/clients/followups")
async def list_client_followups(
    ownerId: str = Query(..., min_length=1),
    dateFrom: str = Query(...),
    dateTo: str = Query(...),
):
    """Checklist del Calendario para un rango de días.

    Devuelve el estado efectivo por cliente y día: ``quoted`` ya resuelve la
    precedencia entre la decisión manual del trader y la evidencia automática de
    la tabla ``quotes``, que viaja aparte como ``quotedAuto``.
    """
    date_from = followups_db.clean_day(dateFrom)
    date_to = followups_db.clean_day(dateTo)
    if not date_from or not date_to:
        raise HTTPException(400, "dateFrom y dateTo deben ser fechas YYYY-MM-DD")
    if date_from > date_to:
        raise HTTPException(400, "dateFrom no puede ser posterior a dateTo")
    with connection_scope() as conn:
        followups = followups_db.range_state(conn, ownerId, date_from, date_to)
    return {"ok": True, "followups": followups, "total": len(followups)}


@router.post("/api/clients/followups")
async def save_client_followup(request: Request):
    """Marca/desmarca un cliente en el checklist de un día.

    Sólo se escriben las casillas presentes en el cuerpo: marcar "contactado" no
    puede borrar un "cotizado" que el trader ya forzó a mano.
    """
    data = await request.json()
    owner_id = str(data.get("ownerId") or "").strip()
    cu = str(data.get("cu") or "").strip()
    day = followups_db.clean_day(data.get("date"))
    if not owner_id:
        raise HTTPException(400, "ownerId required")
    if not cu:
        raise HTTPException(400, "cu required")
    if not day:
        raise HTTPException(400, "date debe ser una fecha YYYY-MM-DD")
    changes = {field: data[field] for field in followups_db.FIELDS if field in data}
    if not changes:
        raise HTTPException(400, "Envia al menos una casilla: contacted o quoted")

    with connection_scope() as conn:
        followups_db.upsert(conn, owner_id, cu, day, changes)
        state = followups_db.range_state(conn, owner_id, day, day)
    saved = next((item for item in state if item["cu"] == cu), None)
    return {"ok": True, "followup": saved}


@router.post("/api/clients/profile-export")
async def export_client_profile(request: Request):
    """Exporta a .xlsx el perfil de un cliente. El frontend envía el objeto de
    cliente que ya tiene en memoria (mismo que consume la UI) + notas de sesión,
    para que el Excel refleje exactamente lo visible en el perfil.

    Body: {client: {...}, notes: [...], generatedBy?: str}"""
    from kyo.clients.application.profile_export import build_client_profile_workbook

    data = await request.json()
    client = data.get("client")
    if not isinstance(client, dict) or not client.get("cu"):
        raise HTTPException(400, "client with cu required")
    notes = data.get("notes") if isinstance(data.get("notes"), list) else None
    generated_by = str(data.get("generatedBy") or "")

    content = build_client_profile_workbook(client, notes, generated_by)
    cu = re.sub(r"[^A-Za-z0-9_-]+", "_", str(client.get("cu")))
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    fname = f"perfil_{cu}_{stamp}.xlsx"
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/api/operations")
async def get_operations(
    page: int = 0,
    limit: int = 200,
    cu: str = "",
    producto: str = "",
    moneda: str = "",
    canal: str = "",
    trader: str = "",
    cartera: str = "",
    level2: str = "",
    level3: str = "",
    ejecutivo: str = "",
    oficina: str = "",
    structure: str = "",
    typology_group: str = "",
    grupo_economico: str = "",
    cliente_legal: str = "",
    search: str = "",
    all_channels: bool = False,
):
    if not app_state.is_ready:
        raise HTTPException(400, "No data loaded")
    df = app_state.report_clean if all_channels and app_state.report_clean is not None else app_state.clean
    if df is None:
        raise HTTPException(400, "No data loaded")

    import pandas as pd

    # Server-side filtering (vectorized — fast on 80K rows)
    if cu and "cu" in df.columns:
        df = df[df["cu"].astype(str) == cu]
    if producto and "producto" in df.columns:
        df = df[df["producto"].astype(str) == producto]
    if moneda and "moneda" in df.columns:
        normalized_pair = moneda.strip().upper()
        df = df[df["moneda"].astype(str).str.strip().str.upper() == normalized_pair]
    if canal and "canal" in df.columns:
        from kyo.shared.domain.channel import channel_key
        normalized_channel = channel_key(canal)
        df = df[df["canal"].apply(channel_key) == normalized_channel]
    hierarchy_filters = {
        "trader": trader,
        "cartera": cartera,
        "level2": level2,
        "level3": level3,
        "ejecutivo": ejecutivo,
        "oficina": oficina,
        "structure": structure,
        "typology_group": typology_group,
        "grupo_economico": grupo_economico,
        "cliente_legal": cliente_legal,
    }
    for column, value in hierarchy_filters.items():
        if value and column in df.columns:
            df = df[df[column].astype(str) == value]
    if search:
        s_low = search.lower()
        meta = (app_state.payload or {}).get("meta") or {}
        schema_values = {
            str(meta.get(key) or "").strip().lower()
            for key in ("effective_schema", "detected_schema", "requested_schema")
        }
        real_estate_schema = "banca_negocio_real_estate" in schema_values
        searchable = ["nombre_cliente", "cu", "ticket", "producto"]
        if real_estate_schema:
            searchable.extend(["grupo_economico", "cliente_legal"])
        search_cols = [column for column in searchable if column in df.columns]
        if search_cols:
            mask = df[search_cols[0]].astype(str).str.lower().str.contains(s_low, na=False, regex=False)
            for col in search_cols[1:]:
                mask |= df[col].astype(str).str.lower().str.contains(s_low, na=False, regex=False)
            df = df[mask]

    total = len(df)
    limit = max(1, min(limit, 1000))
    pages = max(1, (total + limit - 1) // limit)
    page = max(0, min(page, pages - 1))

    # Aggregate stats for the full filtered set (before slicing the page)
    vol_total = float(df["volumen_usd"].sum()) if "volumen_usd" in df.columns and total else 0.0
    spread_df = df
    if "producto" in spread_df.columns:
        prod = spread_df["producto"].astype(str).str.strip().str.lower()
        spread_df = spread_df[prod.isin(("spot", "trading", "divisas"))]
    spread_vals = pd.to_numeric(spread_df["spread"], errors="coerce").dropna() if "spread" in spread_df.columns else pd.Series([], dtype=float)
    spread_avg = round(float(spread_vals.mean()), 1) if len(spread_vals) else 0.0
    clientes_unicos = int(df["cu"].nunique()) if "cu" in df.columns else 0

    page_df = df.iloc[page * limit:(page + 1) * limit]
    ops = _ops_from_df(page_df)
    return {
        "operations": ops,
        "total": total,
        "page": page,
        "pages": pages,
        "limit": limit,
        "stats": {
            "volumenTotal": vol_total,
            "spreadPromedio": spread_avg,
            "clientesUnicos": clientes_unicos,
        },
    }


@router.get("/api/data/model-status")
async def model_status():
    mr = app_state.model_results or {}
    status = app_state.model_status.value
    ui_status = "done" if status == "ready" else "error" if status == "failed" else status
    return {
        "status": ui_status,
        "model_status": status,
        "model": {
            "trained": bool(mr.get("trained")),
            "type": mr.get("model_type"),
            "message": mr.get("message"),
            "diagnostics": mr.get("diagnostics", {}),
        },
        "diagnostics": mr.get("diagnostics", {}),
    }


@router.post("/api/data/reset")
async def reset():
    app_state.reset()
    for p in (config.LAST_UPLOAD_BIN, config.LAST_UPLOAD_META):
        if p.exists(): p.unlink()
    return {"status": "reset"}


@router.get("/api/data/export")
async def export(dataset: str = "operations"):
    if not app_state.is_ready:
        raise HTTPException(400, "No data loaded")
    if dataset.lower() in {"compiled", "all", "xlsx"}:
        from kyo.operations.application.export import build_kyo_workbook

        content = build_kyo_workbook(
            clean=app_state.clean,
            tx_features=app_state.tx_features,
            client_features=app_state.client_features,
            profiles=app_state.profiles,
            payload=app_state.payload,
            spread_model_results=app_state.model_results,
            featured_model=app_state.featured_model,
            filename=app_state.filename,
        )
        stamp = datetime.now().strftime("%Y%m%d_%H%M")
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="he_dataset_compilado_{stamp}.xlsx"'},
        )
    csv_bytes = app_state.clean.to_csv(index=False).encode("utf-8-sig")
    return Response(content=csv_bytes, media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=he_export.csv"})


# ------------------------------------------------------------------

def _sanitize(obj):
    """Recursively replace NaN/Inf floats with None so JSON serialization never fails."""
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    return obj


def _upload_history_message(meta: dict) -> str:
    schema = str(meta.get("effective_schema") or meta.get("detected_schema") or "auto")
    schema_label = {
        "banca_negocio": "Banca Negocio",
        "banca_negocio_real_estate": "Banca Inmobiliaria",
        "banca_empresa": "Banca Empresa",
        "banca_corpo": "Banca Corpo",
        "banca_institucional": "Banca Institucional",
    }.get(schema, "Empresa / Corporativa")
    dropped = int(meta.get("dropped_non_md_channel") or 0)
    clean_rows = int(meta.get("clean_rows") or 0)
    if dropped:
        return f"{schema_label} · {clean_rows} filas MD · {dropped} descartadas por canal"
    return f"{schema_label} · {clean_rows} filas MD"


def _ops_from_df(df) -> list:
    """Build the operations list matching the frontend field contract.

    Frontend OperationsView expects: fecha, fechaSort, nombre, cu, producto,
    moneda, tipo, volumenUSD, spread, canal, ticket, trader, usd_pen, rof.
    """
    import pandas as pd
    n = len(df)
    if n == 0:
        return []
    _BAD = ("", "nan", "None", "NaT")

    def _s(col, d=""):
        if col not in df.columns:
            return [d] * n
        v = df[col]
        s = v.astype(str)
        return s.mask(v.isna() | s.str.strip().isin(_BAD), d).tolist()

    def _s_int(col, d=""):
        """Like _s but for integer-valued columns read from Excel as floats
        (Ticket, códigos): drop the trailing '.0' so the cell reads '941994'
        instead of '941994.0'."""
        if col not in df.columns:
            return [d] * n
        v = df[col]
        s = v.astype(str).str.replace(r"\.0$", "", regex=True)
        return s.mask(v.isna() | s.str.strip().isin(_BAD), d).tolist()

    def _f(col):
        if col not in df.columns:
            return [0.0] * n
        return pd.to_numeric(df[col], errors="coerce").fillna(0.0).round(2).tolist()

    def _f_opt(col):
        """Importe que puede faltar. Rellenar el ROF con 0.0 hacía que un libro
        sin columna ROF —o con la celda vacía— mostrara "S/ 0" en Operaciones,
        en el perfil y en Últimas cotizaciones como si el margen fuera cero."""
        if col not in df.columns:
            return [None] * n
        values = pd.to_numeric(df[col], errors="coerce").round(2)
        return [None if pd.isna(value) else float(value) for value in values]

    def _s_first(cols, d=""):
        """First non-empty value across a list of candidate columns, per row.
        Las cuatro bancas ya normalizan trader; cartera y ejecutivo quedan
        únicamente como respaldo para archivos históricos."""
        lists = [_s(c, "") for c in cols if c in df.columns]
        if not lists:
            return [d] * n
        out = []
        for i in range(n):
            val = d
            for lst in lists:
                if lst[i]:
                    val = lst[i]
                    break
            out.append(val)
        return out

    if "fecha_laboral" in df.columns:
        fecha = pd.to_datetime(df["fecha_laboral"], errors="coerce")
    else:
        fecha = pd.Series([pd.NaT] * n, dtype="datetime64[ns]")

    fecha_str = fecha.dt.strftime("%Y-%m-%d").where(fecha.notna(), "").tolist()
    # fechaSort: ISO string sortable as text ("2026-05-01")
    fecha_sort = fecha_str

    cu_list      = _s("cu", "")
    nombre_list  = _s("nombre_cliente", "")
    producto_list = _s("producto", "Spot")
    moneda_list  = _s("moneda", "USD/PEN")
    tipo_list    = _s("tipo_ope", "")
    vol_list     = _f("volumen_usd")
    vol_div_list = _f("volumen_div")
    spread_list  = _f("spread")
    spread_source_list = _f("spread_source")
    currency_list = _s("currency_code", "USD")
    # El origen efectivo replica la regla de clean._derive_fx_economics: en
    # USD/PEN manda la columna Spread del libro y sólo se recalcula si viene
    # vacía; en divisas siempre manda ROF/volumen. Se mira spread_source sin
    # redondear para no confundir un spread de 0 del libro con una celda vacía.
    if "spread_source" in df.columns:
        has_book_spread = pd.to_numeric(df["spread_source"], errors="coerce").notna().tolist()
    else:
        has_book_spread = [False] * n
    spread_origin_list = [
        "archivo" if currency_list[i] == "USD" and has_book_spread[i]
        else "rof_pen/volumen_usd"
        for i in range(n)
    ]
    convention_list = _s("quote_convention", "pen_per_usd")
    quality_list = _s("fx_quality_flags", "")
    # Trader es canónico; los respaldos solo cubren archivos históricos.
    trader_list  = _s_first(["trader", "cartera", "ejecutivo"], "")
    canal_list   = _s("canal", "")
    ticket_list  = _s_int("ticket", "")
    # TC mostrado = precio transado al cliente (USD/PENTR, col M). Si falta, cae al
    # de mercado (usd_pen, col K). El de mercado se expone aparte como tc_mercado.
    # Los TC van a 4 decimales (3.3525), no a 2 como los montos.
    def _f4(col):
        if col not in df.columns:
            return [0.0] * n
        return pd.to_numeric(df[col], errors="coerce").fillna(0.0).round(4).tolist()
    tc_tr        = _f4("usd_pen_tr") if "usd_pen_tr" in df.columns else [0.0] * n
    tc_mkt       = _f4("usd_pen")
    desk_rate_list = _f4("desk_rate_display") if "desk_rate_display" in df.columns else [0.0] * n
    client_rate_list = _f4("client_rate_display") if "client_rate_display" in df.columns else [0.0] * n
    usd_pen_list = [tc_tr[i] if tc_tr[i] else tc_mkt[i] for i in range(n)]
    rof_list     = _f_opt("rof")
    hierarchy = {
        column: _s(column, "")
        for column in (
            "cartera", "level2", "level3", "ejecutivo", "oficina",
            "structure", "typology_group", "grupo_economico", "cliente_legal",
        )
    }

    return [
        {
            "fecha": fecha_str[i],
            "fechaSort": fecha_sort[i],
            "cu": cu_list[i],
            "nombre": nombre_list[i],
            "producto": producto_list[i],
            "moneda": moneda_list[i],
            "tipo": tipo_list[i],
            "volumenUSD": vol_list[i],
            "volumenDIV": vol_div_list[i],
            "spread": spread_list[i],
            "spreadOriginal": spread_source_list[i],
            "spreadSource": spread_origin_list[i],
            "currency": currency_list[i],
            "quoteConvention": convention_list[i],
            "deskRate": desk_rate_list[i],
            "clientRate": client_rate_list[i],
            "qualityFlags": quality_list[i],
            "trader": trader_list[i],
            "canal": canal_list[i],
            "ticket": ticket_list[i],
            "usd_pen": usd_pen_list[i],
            "tc_mercado": tc_mkt[i],
            "rof": rof_list[i],
            # Una fila del detalle es una operación concretada: para el
            # contrato comercial binario se considera Aceptada. Rechazada se
            # reserva para cotizaciones que traen ese outcome explícitamente.
            "recordType": "operation",
            "status": "Aceptada",
            "accepted": True,
            **{column: values[i] for column, values in hierarchy.items()},
        }
        for i in range(n)
    ]
