"""api/leads.py — /api/leads/*"""

from __future__ import annotations
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
import csv, io

from db.connection import get_conn
import db.uleads as udb
from src import leads_db, leads      # usar implementación existente de src/
from state import app_state

router = APIRouter()


# ------------------------------------------------------------------
# Leads unificados (MarketPulse + TradeSense)
# ------------------------------------------------------------------

@router.get("/api/leads/unified")
async def get_unified(request: Request):
    filters = dict(request.query_params)
    rows    = udb.query(get_conn(), filters)
    counts  = udb.counts(get_conn())
    return {"leads": rows, "counts": counts}


@router.post("/api/leads/unified/generate")
async def generate_unified(request: Request):
    data = await request.json()
    rows = data.get("leads", [])
    n    = udb.upsert(get_conn(), rows)
    return {"ok": True, "saved": n}


@router.post("/api/leads/unified/update")
async def update_unified(request: Request):
    data = await request.json()
    lid  = data.get("id")
    if not lid:
        raise HTTPException(400, "id required")
    ok = udb.update_lead(get_conn(), lid, data)
    return {"ok": ok}


# ------------------------------------------------------------------
# Leads operacionales (upload del Excel de leads)
# ------------------------------------------------------------------

@router.get("/api/leads")
async def get_leads(request: Request):
    conn    = get_conn()
    filters = dict(request.query_params)
    ops     = leads_db.all_ops(conn)
    tracking = {r["cu"]: dict(r) for r in conn.execute("SELECT * FROM lead_tracking").fetchall()}
    result = []
    for op in ops:
        cu = op.get("cu", "")
        result.append({**op, "tracking": tracking.get(cu, {})})
    return {"leads": result}


@router.post("/api/leads/upload")
async def upload_leads(request: Request):
    body = await request.body()
    try:
        from src.leads import process_leads_upload
        result = process_leads_upload(body, get_conn())
        return result
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@router.post("/api/leads/track")
async def track_lead(request: Request):
    data = await request.json()
    cu   = data.get("cu")
    if not cu:
        raise HTTPException(400, "cu required")
    conn = get_conn()
    leads_db.upsert_tracking(conn, data)
    return {"ok": True}


@router.post("/api/leads/note")
async def add_note(request: Request):
    data = await request.json()
    cu   = data.get("cu")
    if not cu:
        raise HTTPException(400, "cu required")
    conn = get_conn()
    leads_db.add_event(conn, data)
    return {"ok": True}


@router.get("/api/leads/profile")
async def lead_profile(request: Request):
    cu = request.query_params.get("cu")
    if not cu:
        raise HTTPException(400, "cu required")
    conn = get_conn()
    ops      = [r for r in leads_db.all_ops(conn) if r.get("cu") == cu]
    tracking = conn.execute("SELECT * FROM lead_tracking WHERE cu = ?", (cu,)).fetchone()
    events   = [dict(r) for r in conn.execute(
        "SELECT * FROM lead_events WHERE cu = ? ORDER BY created_at DESC", (cu,)).fetchall()]
    return {"cu": cu, "ops": ops, "tracking": dict(tracking) if tracking else {}, "events": events}


@router.get("/api/leads/export")
async def export_leads():
    conn = get_conn()
    ops  = leads_db.all_ops(conn)
    if not ops:
        raise HTTPException(404, "No leads to export")
    buf = io.StringIO()
    w   = csv.DictWriter(buf, fieldnames=list(ops[0].keys()), delimiter=";")
    w.writeheader(); w.writerows(ops)
    return Response(content=buf.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=leads.csv"})
