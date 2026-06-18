"""api/data.py — /api/data/*"""

from __future__ import annotations
import logging
import math
from fastapi import APIRouter, BackgroundTasks, HTTPException, UploadFile, File
from fastapi.responses import Response

from state import app_state, DataStatus
from pipeline.orchestrator import run_upload, restore_last_upload
import config

router = APIRouter()
logger = logging.getLogger("kyo.api.data")


@router.post("/api/data/upload")
async def upload(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    if app_state.data_status == DataStatus.PROCESSING:
        raise HTTPException(409, "Upload in progress")
    file_bytes = await file.read()
    filename   = file.filename or "upload.xlsx"
    try:
        run_upload(file_bytes, filename)
    except Exception as exc:
        raise HTTPException(500, f"Upload failed: {exc}") from exc
    return {"status": "processing", "filename": filename}


@router.get("/api/data/upload-status")
async def upload_status():
    return app_state.to_status_dict()


@router.get("/api/data/state")
async def data_state():
    if not app_state.is_ready:
        return {"status": app_state.data_status.value, "data_mode": "demo"}
    pl = app_state.payload
    light = _sanitize(dict(pl))
    light["operations"] = []
    light["operationsCount"] = pl.get("operationsCount", 0)
    return {**light, "status": "ready", "data_mode": "uploaded",
            "model_status": app_state.model_status.value}


@router.get("/api/operations")
async def get_operations():
    if not app_state.is_ready:
        raise HTTPException(400, "No data loaded")
    df = app_state.clean
    if df is None:
        raise HTTPException(400, "No data loaded")
    # Vectorized build
    import pandas as pd
    ops = _ops_from_df(df)
    return {"operations": ops}


@router.get("/api/data/model-status")
async def model_status():
    mr = app_state.model_results or {}
    return {"model_status": app_state.model_status.value, "diagnostics": mr.get("diagnostics", {})}


@router.post("/api/data/reset")
async def reset():
    app_state.reset()
    for p in (config.LAST_UPLOAD_BIN, config.LAST_UPLOAD_META):
        if p.exists(): p.unlink()
    return {"status": "reset"}


@router.get("/api/data/export")
async def export():
    if not app_state.is_ready:
        raise HTTPException(400, "No data loaded")
    csv_bytes = app_state.clean.to_csv(index=False).encode("utf-8-sig")
    return Response(content=csv_bytes, media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=kyo_export.csv"})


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


def _ops_from_df(df) -> list:
    import pandas as pd
    import numpy as np
    n = len(df)
    if n == 0: return []
    _BAD = ("", "nan", "None", "NaT")

    def _s(col, d=""):
        if col not in df.columns: return [d] * n
        v = df[col]; s = v.astype(str)
        return s.mask(v.isna() | s.str.strip().isin(_BAD), d).tolist()

    def _f(col):
        if col not in df.columns: return [0.0] * n
        return pd.to_numeric(df[col], errors="coerce").fillna(0.0).round(2).tolist()

    fecha = pd.to_datetime(df["fecha_laboral"], errors="coerce") if "fecha_laboral" in df.columns else pd.Series([pd.NaT]*n)
    return [{"date": fecha.iloc[i].strftime("%Y-%m-%d") if pd.notna(fecha.iloc[i]) else "",
             "cu": _s("cu","")[i], "client": _s("nombre_cliente","")[i],
             "producto": _s("producto","Spot")[i], "moneda": _s("moneda","USD/PEN")[i],
             "tipo_ope": _s("tipo_ope","")[i], "volumen_usd": _f("volumen_usd")[i],
             "spread": _f("spread")[i], "trader": _s("trader","")[i],
             "canal": _s("canal","")[i], "ticket": _s("ticket","")[i],
             "usd_pen": _f("usd_pen")[i]} for i in range(n)]
