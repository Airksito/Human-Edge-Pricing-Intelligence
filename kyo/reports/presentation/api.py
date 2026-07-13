"""kyo/reports/presentation/api.py — /api/reports/*"""

from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from kyo.reports.application import service

router = APIRouter()


@router.get("/api/reports/context")
async def context(cartera: str = ""):
    return service.get_context(cartera)


@router.post("/api/reports/analyze")
async def analyze(
    targets_file: UploadFile = File(...),
    cutoff: str = Form(""),
    executive: str = Form(""),
    target_schema: str = Form("banca_negocio_mensual"),
    cartera: str = Form(""),
):
    try:
        targets_content = await targets_file.read()
        payload = await run_in_threadpool(
            service.run_analysis,
            cartera=cartera,
            executive=executive,
            cutoff=cutoff or None,
            target_schema=target_schema or None,
            targets_content=targets_content,
            targets_filename=targets_file.filename or "metas.csv",
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return payload


@router.get("/api/reports/export/{token}")
async def export(token: str):
    content = await run_in_threadpool(service.get_export, token)
    if content is None:
        raise HTTPException(404, "Reporte no encontrado; vuelve a generarlo.")
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="reporte_fx.xlsx"'},
    )
