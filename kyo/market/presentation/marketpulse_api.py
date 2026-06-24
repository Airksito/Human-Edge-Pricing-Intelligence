"""api/marketpulse.py — /api/marketpulse/*"""

from __future__ import annotations
import csv, io
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from kyo.shared.application.state import app_state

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
    data    = await request.json()
    # Frontend sends camelCase `useAI`; accept both and default to True.
    use_ai  = data.get("use_ai", data.get("useAI", True))
    filters = data.get("filters", {})
    clients = data.get("clients") or _clients()
    try:
        from kyo.market.application.pulse import build_marketpulse
        result = build_marketpulse(clients, filters=filters, use_ai=use_ai)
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
        from kyo.market.application.pulse import build_suggested_clients
        sugg = build_suggested_clients(_clients(), data.get("insights", []))
        app_state.mp_suggestions = sugg
        return {"suggestions": sugg, "count": len(sugg)}
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@router.get("/api/marketpulse/export")
async def export_mp():
    cache    = app_state.marketpulse_cache or {}
    insights = cache.get("insights", [])
    if not insights:
        raise HTTPException(404, "No insights to export")
    buf = io.StringIO()
    fields = list(insights[0].keys()) if insights else ["insight"]
    w = csv.DictWriter(buf, fieldnames=fields, delimiter=";", extrasaction="ignore")
    w.writeheader(); w.writerows(insights)
    return Response(content=buf.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=marketpulse.csv"})

