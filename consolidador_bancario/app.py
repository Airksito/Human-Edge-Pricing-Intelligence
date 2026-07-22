"""Aplicación web independiente del Consolidador Bancario."""

from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from consolidation import consolidate_operation_files, inspect_operation_file


ROOT = Path(__file__).resolve().parent
app = FastAPI(title="Consolidador Bancario", version="1.0.0")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/health")
def health():
    return {"ok": True, "service": "consolidador-bancario"}


@app.post("/api/inspect")
async def inspect_file(
    file: UploadFile = File(...),
    schema_hint: str = Form("auto", alias="schema"),
):
    try:
        content = await file.read()
        return {
            "ok": True,
            **inspect_operation_file(content, file.filename or "archivo", schema_hint),
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"No se pudo validar el archivo: {exc}") from exc


@app.post("/api/consolidate")
async def consolidate(
    files: list[UploadFile] = File(...),
    portfolios: str = Form(...),
    schemas: str = Form(...),
):
    try:
        portfolio_values = json.loads(portfolios)
        schema_values = json.loads(schemas)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="La configuración enviada no es válida.") from exc
    if len(files) != len(portfolio_values) or len(files) != len(schema_values):
        raise HTTPException(status_code=400, detail="Cada archivo necesita cartera y formato.")

    sources = []
    for upload, portfolio, schema in zip(files, portfolio_values, schema_values):
        sources.append((await upload.read(), upload.filename or "archivo", portfolio, schema))
    try:
        result = consolidate_operation_files(sources)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"No se pudo generar el consolidado: {exc}") from exc

    filename = "Consolidado_Operaciones.xlsx"
    headers = {
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
        "X-Files": str(result.files),
        "X-Source-Rows": str(result.source_rows),
        "X-Rows": str(result.rows),
        "X-Clients": str(result.clients),
        "X-Duplicates": str(result.duplicates_removed),
    }
    return StreamingResponse(
        BytesIO(result.workbook),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers,
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8765, reload=False)
