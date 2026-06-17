"""api/quotes.py — /api/quotes/*"""

from __future__ import annotations
import json
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from db.connection import get_conn
import db.quotes as qdb
from state import app_state

router = APIRouter()


@router.get("/api/quotes")
async def get_quotes(request: Request):
    filters = dict(request.query_params)
    return qdb.query(get_conn(), filters)


@router.post("/api/quotes")
async def create_quote(request: Request):
    data = await request.json()
    qid  = qdb.insert(get_conn(), data)
    return {"id": qid, "ok": True}


@router.post("/api/quotes/update")
async def update_quote(request: Request):
    data = await request.json()
    qid  = data.get("id")
    if not qid:
        raise HTTPException(400, "id required")
    ok = qdb.update(get_conn(), qid, data)
    return {"ok": ok}


@router.post("/api/quotes/import")
async def import_quotes(request: Request):
    body = await request.body()
    rows = qdb.from_csv(body)
    n    = qdb.upsert_many(get_conn(), rows)
    return {"ok": True, "total": n, "imported": len(rows)}


@router.get("/api/quotes/export")
async def export_quotes():
    csv_bytes = qdb.export_csv(get_conn())
    return Response(content=csv_bytes, media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=quotes.csv"})


@router.post("/api/quotes/retrain")
async def retrain_quotes():
    conn = get_conn()
    rows = qdb.query(conn)
    if not rows:
        raise HTTPException(400, "No quotes to retrain on")
    import pandas as pd
    from services.ml import train_spread_benchmark_model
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
        from src.quote_parser import parse_quote_text
        result = parse_quote_text(data.get("text", ""))
        return result
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
