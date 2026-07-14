"""api/quotes.py — /api/quotes/*"""

from __future__ import annotations
import csv
import io
import json
from fastapi import APIRouter, HTTPException, Request, UploadFile, File
from fastapi.responses import Response

from kyo.shared.infrastructure.database import connection_scope
from kyo.quotes.infrastructure import repository as qdb
from kyo.shared.application.state import app_state
from kyo.shared.infrastructure import upload_history_repository as history_db

router = APIRouter()


@router.get("/api/quotes")
async def get_quotes(request: Request):
    filters = dict(request.query_params)
    with connection_scope() as conn:
        rows = qdb.query_slim(conn, filters)
    rows = [r for r in rows if r.get("source") != "upload"]
    return {"ok": True, "quotes": rows, "total": len(rows)}


@router.get("/api/quotes/{quote_id}")
async def get_quote_detail(quote_id: str):
    with connection_scope() as conn:
        row = qdb.get(conn, quote_id)
    if not row:
        raise HTTPException(404, "quote not found")
    return {"ok": True, "quote": row}


@router.post("/api/quotes")
async def create_quote(request: Request):
    data = await request.json()
    with connection_scope() as conn:
        quote = qdb.insert_and_get(conn, data)
    return {"id": quote["id"], "ok": True, "quote": quote}


@router.post("/api/quotes/update")
async def update_quote(request: Request):
    data = await request.json()
    qid  = data.get("id")
    if not qid:
        raise HTTPException(400, "id required")
    changes = data.get("changes") if isinstance(data.get("changes"), dict) else data
    with connection_scope() as conn:
        ok, quote = qdb.update_and_get(conn, qid, changes)
    return {"ok": ok, "quote": quote}


@router.post("/api/quotes/delete")
async def delete_quote(request: Request):
    data = await request.json()
    qid = data.get("id")
    if not qid:
        raise HTTPException(400, "id required")
    with connection_scope() as conn:
        ok = qdb.delete(conn, qid)
    return {"ok": ok, "id": qid}


@router.post("/api/quotes/import")
async def import_quotes(request: Request):
    body = await request.body()
    rows = qdb.from_csv(body)
    with connection_scope() as conn:
        n = qdb.upsert_many(conn, rows)
    return {"ok": True, "total": n, "imported": len(rows)}


@router.post("/api/quotes/import-rejected")
async def import_rejected_quotes(file: UploadFile = File(...)):
    """Sube un Excel/CSV de cotizaciones rechazadas (Fuentes de Datos) y lo
    persiste en la misma tabla `quotes` que usa el formulario del perfil de
    cliente — no depende del libro de operaciones y sobrevive a que ese
    archivo se reemplace."""
    filename = file.filename or "rechazos.xlsx"
    file_bytes = await file.read()
    try:
        from kyo.quotes.application.rejected_import import parse_rejected_quotes
        rows = parse_rejected_quotes(file_bytes, filename)
        if not rows:
            raise ValueError("No se encontraron filas con CU válido en el archivo.")
        with connection_scope() as conn:
            qdb.upsert_many(conn, rows)
    except Exception as exc:
        with connection_scope() as conn:
            history_db.insert(conn, "rejected", filename, 0, status="error", message=str(exc))
        raise HTTPException(400, str(exc)) from exc
    with connection_scope() as conn:
        history_db.insert(conn, "rejected", filename, len(rows), status="processed")
    return {"ok": True, "imported": len(rows)}


@router.get("/api/quotes/export")
async def export_quotes(request: Request):
    dataset = (request.query_params.get("dataset") or "manual").lower()
    if dataset in ("all", "consolidated", "consolidado"):
        csv_bytes = _export_consolidated(rejected_only=False)
        filename = "he_cotizaciones_consolidado.csv"
    elif dataset in ("rejected", "rechazadas"):
        csv_bytes = _export_consolidated(rejected_only=True)
        filename = "he_cotizaciones_rechazadas.csv"
    else:
        with connection_scope() as conn:
            csv_bytes = qdb.export_csv(conn, include_upload=False)
        filename = "quotes.csv"
    return Response(content=csv_bytes, media_type="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


@router.post("/api/quotes/retrain")
async def retrain_quotes():
    with connection_scope() as conn:
        rows = qdb.query(conn)
    if not rows:
        raise HTTPException(400, "No quotes to retrain on")
    import pandas as pd
    from kyo.pricing.application.model import train_spread_benchmark_model
    df = pd.DataFrame(rows)
    if app_state.profiles is not None and len(app_state.profiles):
        mr = train_spread_benchmark_model(df, app_state.profiles)
        app_state.model = mr.get("model")
        app_state.model_results = mr
        return {"ok": True, "trained": mr.get("trained"), "r2": mr.get("r2")}
    return {"ok": False, "message": "No profiles available — upload data first"}


@router.post("/api/quotes/parse")
async def parse_quote(request: Request):
    data = await request.json()
    try:
        from kyo.quotes.application.parser import parse_quote_text
        result = parse_quote_text(data.get("text", ""))
        return result
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


def _export_consolidated(rejected_only: bool = False) -> bytes:
    with connection_scope() as conn:
        manual = [r for r in qdb.query(conn) if r.get("source") != "upload"]
    if rejected_only:
        manual = [r for r in manual if str(r.get("estado") or "").lower().startswith("rechaz")]

    rows = []
    for r in manual:
        rows.append({
            "fecha": r.get("fecha"),
            "cu": r.get("cu"),
            "cliente": r.get("cliente"),
            "producto": r.get("producto"),
            "moneda": r.get("moneda"),
            "tipo": r.get("tipo"),
            "volumen_usd": r.get("volumen_usd"),
            "spread": r.get("spread"),
            "tc": r.get("tc"),
            "estado": r.get("estado"),
            "trader": r.get("trader"),
            "canal": r.get("canal"),
            "motivo_rechazo": r.get("motivo_rechazo"),
            "spread_competidor": r.get("spread_competidor"),
            "contraoferta": r.get("contraoferta"),
            "notas": r.get("notas"),
            "source": r.get("source") or "manual",
        })

    if not rejected_only and app_state.payload and isinstance(app_state.payload.get("allQuotes"), list):
        for q in app_state.payload.get("allQuotes") or []:
            rows.append({
                "fecha": q.get("fecha") or q.get("date"),
                "cu": q.get("cu"),
                "cliente": q.get("clientName"),
                "producto": q.get("product"),
                "moneda": q.get("pair"),
                "tipo": q.get("tipo"),
                "volumen_usd": q.get("volumeUSD"),
                "spread": q.get("spreadQuoted"),
                "tc": q.get("tc"),
                "estado": q.get("status") or "Aceptada",
                "trader": q.get("trader"),
                "canal": q.get("channel"),
                "motivo_rechazo": q.get("reason"),
                "spread_competidor": "",
                "contraoferta": q.get("counterSpread"),
                "notas": "",
                "source": q.get("source") or "excel",
            })

    fields = [
        "fecha", "cu", "cliente", "producto", "moneda", "tipo", "volumen_usd",
        "spread", "tc", "estado", "trader", "canal", "motivo_rechazo",
        "spread_competidor", "contraoferta", "notas", "source",
    ]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields, delimiter=";")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")
