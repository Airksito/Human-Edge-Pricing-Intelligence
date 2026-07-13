from __future__ import annotations

import secrets
from pathlib import Path

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from reportefx import analyze_files, export_workbook


ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
SESSIONS: dict[str, object] = {}

app = FastAPI(title="Reportes FX Lab", version="0.1.0")


@app.get("/api/health")
async def health():
    return {"status": "ok", "app": "reportefx_lab"}


@app.post("/api/analyze")
async def analyze(
    operations_file: UploadFile = File(...),
    targets_file: UploadFile = File(...),
    cutoff: str = Form(""),
    executive: str = Form(""),
    target_schema: str = Form("banca_negocio_mensual"),
):
    try:
        result = analyze_files(
            await operations_file.read(), operations_file.filename or "operaciones.csv",
            await targets_file.read(), targets_file.filename or "metas.csv",
            cutoff=cutoff or None,
            executive=executive or None,
            target_schema=target_schema or None,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    token = secrets.token_urlsafe(12)
    SESSIONS[token] = result
    payload = {**result.payload, "token": token}
    return payload


@app.get("/api/export/{token}")
async def export(token: str):
    result = SESSIONS.get(token)
    if result is None:
        raise HTTPException(404, "Reporte no encontrado; vuelve a generarlo.")
    content = export_workbook(result)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="reporte_fx.xlsx"'},
    )


@app.get("/")
async def index():
    return FileResponse(WEB / "index.html")


app.mount("/static", StaticFiles(directory=str(WEB)), name="static")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8510, log_level="info")
