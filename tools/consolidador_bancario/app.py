"""Aplicación web independiente del Consolidador Bancario."""

from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
import re
from threading import current_thread, RLock, Thread
import time
from urllib.parse import quote
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from calendar_processing import EXPORT_COLUMNS, process_calendar_file
from consolidation import consolidate_operation_files, inspect_operation_file


ROOT = Path(__file__).resolve().parent
app = FastAPI(title="Consolidador Bancario", version="1.0.0")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
CALENDAR_JOBS: dict[str, dict] = {}
CALENDAR_TASKS: set[Thread] = set()
CALENDAR_JOB_LOCK = RLock()
MAX_CALENDAR_JOBS = 6
CONSOLIDATION_JOBS: dict[str, dict] = {}
CONSOLIDATION_TASKS: set[Thread] = set()
CONSOLIDATION_JOB_LOCK = RLock()
MAX_CONSOLIDATION_JOBS = 3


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
    portfolio: str = Form(""),
    purpose: str = Form("consolidate"),
):
    try:
        content = await file.read()
        inspection = await run_in_threadpool(
            inspect_operation_file,
            content,
            file.filename or "archivo",
            schema_hint,
            portfolio,
            purpose in {"calendar", "consolidate"},
        )
        return {
            "ok": True,
            **inspection,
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
    channel_filters: str | None = Form(None),
    blank_client_names: bool = Form(False),
):
    try:
        portfolio_values = json.loads(portfolios)
        schema_values = json.loads(schemas)
        channel_values = (
            json.loads(channel_filters) if channel_filters else [None] * len(files)
        )
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="La configuración enviada no es válida.") from exc
    if (
        len(files) != len(portfolio_values)
        or len(files) != len(schema_values)
        or len(files) != len(channel_values)
    ):
        raise HTTPException(
            status_code=400,
            detail="Cada archivo necesita cartera, formato y selección de canal.",
        )

    sources = []
    for upload, portfolio, schema, channel_filter in zip(
        files, portfolio_values, schema_values, channel_values
    ):
        sources.append((
            await upload.read(), upload.filename or "archivo", portfolio,
            schema, channel_filter,
        ))
    try:
        result = await run_in_threadpool(
            consolidate_operation_files,
            sources,
            blank_client_names=blank_client_names,
        )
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


@app.post("/api/consolidate/jobs")
async def create_consolidation_job(
    files: list[UploadFile] = File(...),
    portfolios: str = Form(...),
    schemas: str = Form(...),
    channel_filters: str | None = Form(None),
    blank_client_names: bool = Form(False),
):
    try:
        portfolio_values = json.loads(portfolios)
        schema_values = json.loads(schemas)
        channel_values = (
            json.loads(channel_filters) if channel_filters else [None] * len(files)
        )
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=400, detail="La configuración enviada no es válida."
        ) from exc
    if (
        len(files) != len(portfolio_values)
        or len(files) != len(schema_values)
        or len(files) != len(channel_values)
    ):
        raise HTTPException(
            status_code=400,
            detail="Cada archivo necesita cartera, formato y selección de canal.",
        )
    sources = [
        (
            await upload.read(),
            upload.filename or "archivo",
            portfolio,
            schema,
            channel_filter,
        )
        for upload, portfolio, schema, channel_filter in zip(
            files, portfolio_values, schema_values, channel_values
        )
    ]
    job_id = uuid4().hex
    now = time.time()
    job = {
        "id": job_id,
        "status": "queued",
        "phase": "En cola",
        "percent": 0,
        "createdAt": now,
        "updatedAt": now,
        "files": [
            {
                "filename": source[1],
                "status": "queued",
                "phase": "En cola",
                "percent": 0,
            }
            for source in sources
        ],
        "error": None,
        "body": None,
        "headers": None,
    }
    with CONSOLIDATION_JOB_LOCK:
        _prune_consolidation_jobs()
        CONSOLIDATION_JOBS[job_id] = job
    task = Thread(
        target=_run_consolidation_job,
        args=(job_id, sources),
        kwargs={"blank_client_names": blank_client_names},
        daemon=True,
        name=f"consolidation-{job_id[:8]}",
    )
    CONSOLIDATION_TASKS.add(task)
    task.start()
    return {"ok": True, "jobId": job_id, "status": "queued"}


@app.get("/api/consolidate/jobs/{job_id}")
def consolidation_job_status(job_id: str):
    with CONSOLIDATION_JOB_LOCK:
        job = CONSOLIDATION_JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Proceso no encontrado.")
        return {
            "ok": True,
            "jobId": job_id,
            "status": job["status"],
            "phase": job["phase"],
            "percent": job["percent"],
            "files": [dict(item) for item in job["files"]],
            "error": job["error"],
        }


@app.get("/api/consolidate/jobs/{job_id}/download")
def download_consolidation_job(job_id: str):
    with CONSOLIDATION_JOB_LOCK:
        job = CONSOLIDATION_JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Proceso no encontrado.")
        if job["status"] == "failed":
            raise HTTPException(status_code=422, detail=job["error"])
        if job["status"] != "completed" or job["body"] is None:
            raise HTTPException(status_code=409, detail="El consolidado aún no está listo.")
        body = job["body"]
        headers = dict(job["headers"])
    return StreamingResponse(
        BytesIO(body),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers,
    )


def _run_consolidation_job(
    job_id: str,
    sources,
    *,
    blank_client_names: bool = False,
) -> None:
    def progress(index: int | None, phase: str, percent: int) -> None:
        with CONSOLIDATION_JOB_LOCK:
            job = CONSOLIDATION_JOBS.get(job_id)
            if job is None:
                return
            job["status"] = "running"
            job["phase"] = phase
            job["percent"] = max(job["percent"], min(100, int(percent)))
            job["updatedAt"] = time.time()
            if index is None:
                for item in job["files"]:
                    item["status"] = "running"
                    item["phase"] = phase
                    item["percent"] = job["percent"]
            elif 0 <= index < len(job["files"]):
                item = job["files"][index]
                item["status"] = "running"
                item["phase"] = phase
                item["percent"] = max(item["percent"], int(percent))

    try:
        result = consolidate_operation_files(
            sources,
            progress,
            blank_client_names=blank_client_names,
        )
        headers = {
            "Content-Disposition": (
                "attachment; filename*=UTF-8''Consolidado_Operaciones.xlsx"
            ),
            "X-Download-Filename": quote("Consolidado_Operaciones.xlsx"),
            "X-Files": str(result.files),
            "X-Source-Rows": str(result.source_rows),
            "X-Rows": str(result.rows),
            "X-Clients": str(result.clients),
            "X-Duplicates": str(result.duplicates_removed),
        }
        with CONSOLIDATION_JOB_LOCK:
            job = CONSOLIDATION_JOBS.get(job_id)
            if job is None:
                return
            job["status"] = "completed"
            job["phase"] = "Listo para descargar"
            job["percent"] = 100
            job["updatedAt"] = time.time()
            job["body"] = result.workbook
            job["headers"] = headers
            for index, item in enumerate(job["files"]):
                item["status"] = "completed"
                item["phase"] = "Completado"
                item["percent"] = 100
                if index < len(result.file_summaries):
                    summary = result.file_summaries[index]
                    item["sourceRows"] = int(summary.get("filas_origen", 0))
                    item["retainedRows"] = int(
                        summary.get("filas_consolidadas", summary.get("filas_validas", 0))
                    )
                    item["detectedSchema"] = summary.get("formato_detectado", "")
    except Exception as exc:
        with CONSOLIDATION_JOB_LOCK:
            job = CONSOLIDATION_JOBS.get(job_id)
            if job is not None:
                job["status"] = "failed"
                job["phase"] = "Error"
                job["updatedAt"] = time.time()
                job["error"] = str(exc)
                for item in job["files"]:
                    if item["status"] != "completed":
                        item["status"] = "error"
                        item["phase"] = str(exc)
    finally:
        CONSOLIDATION_TASKS.discard(current_thread())


def _prune_consolidation_jobs() -> None:
    now = time.time()
    for job_id in [
        identifier
        for identifier, job in CONSOLIDATION_JOBS.items()
        if job["status"] in {"completed", "failed"}
        and now - job["updatedAt"] > 3600
    ]:
        CONSOLIDATION_JOBS.pop(job_id, None)
    finished = sorted(
        (
            job for job in CONSOLIDATION_JOBS.values()
            if job["status"] in {"completed", "failed"}
        ),
        key=lambda item: item["updatedAt"],
    )
    while len(CONSOLIDATION_JOBS) >= MAX_CONSOLIDATION_JOBS and finished:
        CONSOLIDATION_JOBS.pop(finished.pop(0)["id"], None)


@app.post("/api/calendar")
async def process_calendar(
    files: list[UploadFile] = File(...),
    schemas: str = Form(...),
    channel_filters: str | None = Form(None),
    start: str | None = Form(None),
    end: str | None = Form(None),
    months: int = Form(2),
    recent_months: int = Form(6),
    blank_client_names: bool = Form(False),
):
    try:
        schema_values = json.loads(schemas)
        channel_values = (
            json.loads(channel_filters) if channel_filters else [None] * len(files)
        )
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="La configuración enviada no es válida.") from exc
    if len(files) != len(schema_values) or len(files) != len(channel_values):
        raise HTTPException(status_code=400, detail="Cada archivo necesita formato y selección de canal.")
    if len(files) > 30:
        raise HTTPException(status_code=400, detail="Puedes procesar hasta 30 detalles por descarga.")

    sources = [
        (await upload.read(), upload.filename or "archivo", schema, channel_filter)
        for upload, schema, channel_filter in zip(files, schema_values, channel_values)
    ]
    results = []
    try:
        for source in sources:
            results.append(
                await run_in_threadpool(
                    process_calendar_file,
                    source[:3],
                    start=start,
                    end=end,
                    months=months,
                    recent_months=recent_months,
                    blank_client_names=blank_client_names,
                    channel_filter=source[3],
                )
            )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"No se pudo procesar el calendario: {exc}") from exc

    filename, body, media_type, headers = _package_calendar_results(
        [upload.filename or "Detalle" for upload in files],
        results,
    )
    return StreamingResponse(
        BytesIO(body),
        media_type=media_type,
        headers=headers,
    )


@app.post("/api/calendar/jobs")
async def create_calendar_job(
    files: list[UploadFile] = File(...),
    schemas: str = Form(...),
    channel_filters: str | None = Form(None),
    start: str | None = Form(None),
    end: str | None = Form(None),
    months: int = Form(2),
    recent_months: int = Form(6),
    blank_client_names: bool = Form(False),
):
    try:
        schema_values = json.loads(schemas)
        channel_values = (
            json.loads(channel_filters) if channel_filters else [None] * len(files)
        )
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=400,
            detail="La configuración enviada no es válida.",
        ) from exc
    if len(files) != len(schema_values) or len(files) != len(channel_values):
        raise HTTPException(
            status_code=400,
            detail="Cada archivo necesita formato y selección de canal.",
        )
    if len(files) > 30:
        raise HTTPException(
            status_code=400,
            detail="Puedes procesar hasta 30 detalles por descarga.",
        )

    sources = [
        (await upload.read(), upload.filename or "archivo", schema, channel_filter)
        for upload, schema, channel_filter in zip(files, schema_values, channel_values)
    ]
    filenames = [source[1] for source in sources]
    job_id = uuid4().hex
    now = time.time()
    job = {
        "id": job_id,
        "status": "queued",
        "createdAt": now,
        "updatedAt": now,
        "files": [
            {
                "filename": filename,
                "status": "queued",
                "phase": "En cola",
                "percent": 0,
            }
            for filename in filenames
        ],
        "error": None,
        "summary": None,
        "body": None,
        "mediaType": None,
        "headers": None,
    }
    with CALENDAR_JOB_LOCK:
        _prune_calendar_jobs()
        CALENDAR_JOBS[job_id] = job

    task = Thread(
        target=_run_calendar_job,
        args=(job_id, sources, filenames),
        kwargs={
            "start": start,
            "end": end,
            "months": months,
            "recent_months": recent_months,
            "blank_client_names": blank_client_names,
        },
        daemon=True,
    )
    CALENDAR_TASKS.add(task)
    task.start()
    return {"ok": True, "jobId": job_id}


@app.get("/api/calendar/jobs/{job_id}")
def calendar_job_status(job_id: str):
    with CALENDAR_JOB_LOCK:
        job = CALENDAR_JOBS.get(job_id)
        if job is None:
            raise HTTPException(
                status_code=404,
                detail="El proceso de Calendario no existe o expiró.",
            )
        return {
            "id": job["id"],
            "status": job["status"],
            "createdAt": job["createdAt"],
            "updatedAt": job["updatedAt"],
            "files": [dict(item) for item in job["files"]],
            "error": job["error"],
            "summary": (
                dict(job["summary"]) if job["summary"] else None
            ),
        }


@app.get("/api/calendar/jobs/{job_id}/download")
def download_calendar_job(job_id: str):
    with CALENDAR_JOB_LOCK:
        job = CALENDAR_JOBS.get(job_id)
        if job is None:
            raise HTTPException(
                status_code=404,
                detail="El proceso de Calendario no existe o expiró.",
            )
        if job["status"] != "completed" or job["body"] is None:
            raise HTTPException(
                status_code=409,
                detail="El Calendario todavía no está listo.",
            )
        body = job["body"]
        media_type = job["mediaType"]
        headers = dict(job["headers"])
    return StreamingResponse(
        BytesIO(body),
        media_type=media_type,
        headers=headers,
    )


def _run_calendar_job(
    job_id: str,
    sources: list[tuple[bytes, str, str, object]],
    filenames: list[str],
    *,
    start: str | None,
    end: str | None,
    months: int,
    recent_months: int,
    blank_client_names: bool = False,
) -> None:
    results = []
    try:
        with CALENDAR_JOB_LOCK:
            job = CALENDAR_JOBS[job_id]
            job["status"] = "running"
            job["updatedAt"] = time.time()

        for index, source in enumerate(sources):
            def report(phase: str, percent: int, item=index) -> None:
                with CALENDAR_JOB_LOCK:
                    active = CALENDAR_JOBS.get(job_id)
                    if active is None:
                        return
                    file_state = active["files"][item]
                    file_state["status"] = (
                        "completed" if percent >= 100 else "running"
                    )
                    file_state["phase"] = phase
                    file_state["percent"] = int(percent)
                    active["updatedAt"] = time.time()

            result = process_calendar_file(
                source[:3],
                start=start,
                end=end,
                months=months,
                recent_months=recent_months,
                blank_client_names=blank_client_names,
                channel_filter=source[3],
                progress=report,
            )
            results.append(result)
            with CALENDAR_JOB_LOCK:
                active = CALENDAR_JOBS.get(job_id)
                if active is not None:
                    file_state = active["files"][index]
                    file_state["sourceRows"] = int(result.source_rows)
                    file_state["retainedRows"] = int(result.operation_rows)
                    file_state["rows"] = int(result.rows)

        filename, body, media_type, headers = (
            _package_calendar_results(filenames, results)
        )
        summary = {
            "filename": filename,
            "files": len(results),
            "sourceRows": sum(
                result.source_rows for result in results
            ),
            "rows": sum(result.rows for result in results),
            "clients": sum(result.clients for result in results),
            "start": headers["X-Calendar-Start"],
            "end": headers["X-Calendar-End"],
        }
        with CALENDAR_JOB_LOCK:
            job = CALENDAR_JOBS[job_id]
            job["status"] = "completed"
            job["updatedAt"] = time.time()
            job["summary"] = summary
            job["body"] = body
            job["mediaType"] = media_type
            job["headers"] = headers
    except Exception as exc:
        with CALENDAR_JOB_LOCK:
            job = CALENDAR_JOBS.get(job_id)
            if job is None:
                return
            job["status"] = "failed"
            job["updatedAt"] = time.time()
            job["error"] = str(exc)
            for file_state in job["files"]:
                if file_state["status"] == "running":
                    file_state["status"] = "error"
                    file_state["phase"] = str(exc)
    finally:
        CALENDAR_TASKS.discard(current_thread())


def _prune_calendar_jobs() -> None:
    now = time.time()
    removable = [
        job_id
        for job_id, job in CALENDAR_JOBS.items()
        if (
            job["status"] in {"completed", "failed"}
            and now - job["updatedAt"] > 3600
        )
    ]
    for job_id in removable:
        CALENDAR_JOBS.pop(job_id, None)
    if len(CALENDAR_JOBS) < MAX_CALENDAR_JOBS:
        return
    finished = sorted(
        (
            job
            for job in CALENDAR_JOBS.values()
            if job["status"] in {"completed", "failed"}
        ),
        key=lambda job: job["updatedAt"],
    )
    while len(CALENDAR_JOBS) >= MAX_CALENDAR_JOBS and finished:
        CALENDAR_JOBS.pop(finished.pop(0)["id"], None)


def _package_calendar_results(
    filenames: list[str], results: list
) -> tuple[str, bytes, str, dict[str, str]]:
    if len(results) == 1:
        filename = f"{_safe_stem(filenames[0])}_Calendario_HE.xlsx"
        body = results[0].workbook
        media_type = (
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )
    else:
        filename = "Calendarios_HE.zip"
        output = BytesIO()
        used_names: set[str] = set()
        with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
            for source_name, result in zip(filenames, results):
                base = f"{_safe_stem(source_name)}_Calendario_HE"
                candidate = f"{base}.xlsx"
                suffix = 2
                while candidate.lower() in used_names:
                    candidate = f"{base}_{suffix}.xlsx"
                    suffix += 1
                used_names.add(candidate.lower())
                archive.writestr(candidate, result.workbook)
        body = output.getvalue()
        media_type = "application/zip"

    starts = {result.start.isoformat() for result in results}
    ends = {result.end.isoformat() for result in results}
    headers = {
        "Content-Disposition": (
            f"attachment; filename*=UTF-8''{quote(filename)}"
        ),
        "X-Download-Filename": quote(filename),
        "X-Files": str(len(results)),
        "X-Source-Rows": str(
            sum(result.source_rows for result in results)
        ),
        "X-Rows": str(sum(result.rows for result in results)),
        "X-Clients": str(
            sum(result.clients for result in results)
        ),
        "X-Calendar-Start": (
            next(iter(starts)) if len(starts) == 1 else "multiple"
        ),
        "X-Calendar-End": (
            next(iter(ends)) if len(ends) == 1 else "multiple"
        ),
        "X-Calendar-Columns": str(len(EXPORT_COLUMNS)),
    }
    return filename, body, media_type, headers


def _safe_stem(filename: str | None) -> str:
    stem = Path(filename or "Detalle").stem
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", stem).strip(" ._")
    return cleaned or "Detalle"


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8765, reload=False)
