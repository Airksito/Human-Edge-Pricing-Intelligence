"""api/tradesense.py — /api/tradesense/*"""

from __future__ import annotations
import csv, io
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from state import app_state
from db.connection import get_conn
import db.uleads as udb

router = APIRouter()


def _clients():
    return (app_state.payload or {}).get("clients", [])


@router.get("/api/tradesense/leads")
async def get_leads(request: Request):
    cache = app_state.tradesense_cache
    if cache:
        return cache
    return {"leads": [], "summary": "", "generated_at": None, "status": "no_data"}


@router.post("/api/tradesense/refresh")
async def refresh(request: Request):
    data   = await request.json()
    use_ai = data.get("use_ai", True)
    try:
        from src.tradesense import build_tradesense
        result = build_tradesense(
            _clients(),
            operations=[],
            quotes=(app_state.payload or {}).get("allQuotes", []),
            marketpulse=(app_state.marketpulse_cache or {}).get("insights", []),
            use_ai=use_ai,
        )
        app_state.tradesense_cache = result
        # Upsert leads
        if result.get("leads"):
            udb.upsert(get_conn(), result["leads"])
        return result
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@router.get("/api/tradesense/export")
async def export_ts():
    cache = app_state.tradesense_cache or {}
    leads = cache.get("leads", [])
    if not leads:
        raise HTTPException(404, "No leads to export")
    buf = io.StringIO()
    fields = list(leads[0].keys()) if leads else ["cu"]
    w = csv.DictWriter(buf, fieldnames=fields, delimiter=";", extrasaction="ignore")
    w.writeheader(); w.writerows(leads)
    return Response(content=buf.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=tradesense.csv"})
