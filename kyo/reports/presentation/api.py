"""kyo/reports/presentation/api.py — /api/reports/*"""

from __future__ import annotations

import json

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from kyo.reports.application import service

router = APIRouter()


async def _read_target(upload: UploadFile) -> bytes:
    if upload.size is not None and upload.size > service.MAX_REPORT_TARGET_BYTES:
        raise HTTPException(413, "El archivo de metas supera el límite de 25 MiB.")
    content = await upload.read()
    if len(content) > service.MAX_REPORT_TARGET_BYTES:
        raise HTTPException(413, "El archivo de metas supera el límite de 25 MiB.")
    return content


@router.get("/api/reports/context")
async def context(cartera: str = ""):
    return service.get_context(cartera)


@router.get("/api/reports/target-template")
async def target_template(cartera: str = "", dimension: str = "executive"):
    try:
        return await run_in_threadpool(service.get_target_template, cartera, dimension)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/api/reports/target-matrix")
async def save_target_matrix(request: Request):
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError("La matriz de metas no tiene un formato válido.")
        return await run_in_threadpool(
            service.save_target_matrix,
            cartera=str(body.get("cartera") or ""),
            dimension=str(body.get("dimension") or "executive"),
            values=body.get("values") or {},
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/api/reports/targets")
async def targets():
    return {"items": await run_in_threadpool(service.list_targets)}


@router.post("/api/reports/targets")
async def upload_target(file: UploadFile = File(...)):
    try:
        content = await _read_target(file)
        item, deduplicated = await run_in_threadpool(
            service.save_target,
            content=content,
            filename=file.filename or "metas.csv",
            content_type=file.content_type,
        )
    except service.TargetTooLargeError as exc:
        raise HTTPException(413, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"item": item, "deduplicated": deduplicated}


@router.delete("/api/reports/targets/{target_id}")
async def delete_target(target_id: str):
    deleted = await run_in_threadpool(service.delete_target, target_id)
    if not deleted:
        raise HTTPException(404, "Meta guardada no encontrada.")
    return {"ok": True}


@router.post("/api/reports/analyze")
async def analyze(
    targets_file: UploadFile | None = File(None),
    target_id: str = Form(""),
    cutoff: str = Form(""),
    executive: str = Form(""),
    target_schema: str = Form("auto"),
    cartera: str = Form(""),
    targets_json: str = Form(""),
    dimension: str = Form("executive"),
):
    target_id = target_id.strip()
    sources = sum([bool(target_id), bool(targets_file), bool(targets_json.strip())])
    if sources != 1:
        raise HTTPException(400, "Envía exactamente una matriz, una meta guardada o un archivo de metas.")
    try:
        if targets_json.strip():
            try:
                matrix = json.loads(targets_json)
            except json.JSONDecodeError as exc:
                raise ValueError("La matriz de metas no tiene un formato válido.") from exc
            return await run_in_threadpool(
                service.run_analysis_with_matrix,
                cartera=cartera,
                dimension=dimension,
                targets=matrix,
                executive=executive,
                cutoff=cutoff or None,
            )
        if targets_file is not None:
            targets_content = await _read_target(targets_file)
            target, _deduplicated = await run_in_threadpool(
                service.save_target,
                content=targets_content,
                filename=targets_file.filename or "metas.csv",
                content_type=targets_file.content_type,
                target_schema=target_schema or None,
            )
            targets_filename = target["filename"]
            resolved_schema = target["source_schema"]
        else:
            stored = await run_in_threadpool(service.load_target, target_id, mark_used=True)
            if stored is None:
                raise HTTPException(404, "Meta guardada no encontrada.")
            targets_content = stored.pop("content")
            target = stored
            targets_filename = target["filename"]
            resolved_schema = target["source_schema"]
        payload = await run_in_threadpool(
            service.run_analysis,
            cartera=cartera,
            executive=executive,
            cutoff=cutoff or None,
            target_schema=resolved_schema,
            targets_content=targets_content,
            targets_filename=targets_filename,
            target_metadata=target,
        )
    except service.TargetTooLargeError as exc:
        raise HTTPException(413, str(exc)) from exc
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
