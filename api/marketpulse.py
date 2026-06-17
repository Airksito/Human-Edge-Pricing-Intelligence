"""api/marketpulse.py — /api/marketpulse/*"""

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


@router.get("/api/marketpulse/insights")
async def get_insights(request: Request):
    cache = app_state.marketpulse_cache
    if cache:
        return cache
    return {"insights": [], "summary": "", "generated_at": None, "status": "no_data"}


@router.post("/api/marketpulse/refresh")
async def refresh(request: Request):
    data     = await request.json()
    use_ai   = data.get("use_ai", True)
    filters  = data.get("filters", {})
    try:
        from src.marketpulse import build_marketpulse
        result = build_marketpulse(_clients(), filters=filters, use_ai=use_ai)
        app_state.marketpulse_cache = result
        return result
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@router.get("/api/marketpulse/suggested")
async def get_suggested(request: Request):
    sugg = app_state.mp_suggestions or []
    return {"suggestions": sugg, "count": len(sugg)}


@router.post("/api/marketpulse/suggest")
async def suggest(request: Request):
    data = await request.json()
    try:
        from src.marketpulse import build_suggested_clients
        sugg = build_suggested_clients(_clients(), data.get("insights", []))
        app_state.mp_suggestions = sugg
        # Upsert en DB
        if sugg:
            udb.upsert(get_conn(), sugg)
        return {"suggestions": sugg, "count": len(sugg)}
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@router.get("/api/marketpulse/export")
async def export_mp():
    cache = app_state.marketpulse_cache or {}
    insights = cache.get("insights", [])
    if not insights:
        raise HTTPException(404, "No insights to export")
    buf = io.StringIO()
    fields = list(insights[0].keys()) if insights else ["insight"]
    w = csv.DictWriter(buf, fieldnames=fields, delimiter=";", extrasaction="ignore")
    w.writeheader(); w.writerows(insights)
    return Response(content=buf.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=marketpulse.csv"})
