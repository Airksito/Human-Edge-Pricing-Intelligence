"""api/featured.py — /api/featured/*"""

from __future__ import annotations
import re
from datetime import date, datetime, timedelta
from io import BytesIO

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from kyo.shared.application.state import app_state

router = APIRouter()


def _parse_date(s: str | None) -> date:
    if not s:
        return date.today()
    try:
        return date.fromisoformat(s[:10])
    except Exception:
        return date.today()


def _last_day_of_month(d: date) -> date:
    nxt = date(d.year + (d.month // 12), (d.month % 12) + 1, 1)
    return nxt - timedelta(days=1)


@router.get("/api/featured")
async def get_featured(request: Request):
    cache = app_state.featured_cache
    if cache:
        return cache
    if app_state.is_ready and app_state.clean is not None:
        try:
            from kyo.forecasting.application.service import train_featured_models, predict_featured, load_cached_featured
            cached = load_cached_featured()
            if cached:
                app_state.featured_cache = cached
                return cached
            fm = app_state.featured_model or train_featured_models(app_state.clean)
            result = predict_featured(app_state.clean, fm)
            app_state.featured_model = fm
            app_state.featured_cache = result
            return result
        except Exception as exc:
            raise HTTPException(500, str(exc)) from exc
    return {"clients": [], "generated_at": None, "status": "no_data"}


@router.post("/api/featured")
async def featured_demo(request: Request):
    data = await request.json()
    clients = data.get("clients", [])
    # Modo demo: devuelve los primeros 5 con probability placeholder
    demo = [{"cu": c.get("cu"), "probability": 0.6, "direction": "Compra",
             "product": c.get("product", "Spot"), "amountUsd": c.get("vol", 0),
             "score": 0.6} for c in clients[:5]]
    return {"ok": True, "clients": demo, "modelTrained": False, "status": "demo"}


@router.get("/api/featured/calendar")
async def get_featured_calendar(request: Request):
    """Calendario de predicción: ¿quién opera cada día hábil?
    Query: view=week|month, date=YYYY-MM-DD (ancla, navegable), threshold=0.5."""
    if not (app_state.is_ready and app_state.clean is not None):
        return {"ok": False, "status": "no_data", "days": {}}
    qp = request.query_params
    view = (qp.get("view") or "week").lower()
    anchor = _parse_date(qp.get("date"))
    try:
        threshold = float(qp.get("threshold") or 0.5)
    except ValueError:
        threshold = 0.5

    if view == "month":
        start = anchor.replace(day=1)
        end = _last_day_of_month(anchor)
    else:  # week — Lunes a Viernes de la semana del ancla
        start = anchor - timedelta(days=anchor.weekday())
        end = start + timedelta(days=4)

    try:
        from kyo.forecasting.application.service import train_featured_models, predict_featured_calendar
        fm = app_state.featured_model or train_featured_models(app_state.clean)
        app_state.featured_model = fm
        # El calendario considera clientes activos en los últimos 5 meses.
        result = predict_featured_calendar(app_state.clean, fm, start, end,
                                           threshold=threshold, recent_months=5)
        result["view"] = view
        result["anchor"] = anchor.isoformat()
        return result
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@router.get("/api/featured/client")
async def get_client_calendar(request: Request):
    """Pronóstico por día para UN cliente (perfil): probabilidad de operar cada
    día hábil del mes. Query: cu=<CU>, view=week|month, date=YYYY-MM-DD."""
    cu = request.query_params.get("cu")
    if not cu:
        raise HTTPException(400, "cu required")
    if not (app_state.is_ready and app_state.clean is not None):
        return {"ok": False, "status": "no_data", "cu": cu, "days": {}}
    qp = request.query_params
    view = (qp.get("view") or "month").lower()
    anchor = _parse_date(qp.get("date"))
    if view == "week":
        start = anchor - timedelta(days=anchor.weekday())
        end = start + timedelta(days=4)
    else:
        start = anchor.replace(day=1)
        end = _last_day_of_month(anchor)
    try:
        from kyo.forecasting.application.service import train_featured_models, predict_client_calendar
        fm = app_state.featured_model or train_featured_models(app_state.clean)
        app_state.featured_model = fm
        result = predict_client_calendar(app_state.clean, fm, cu, start, end)
        result["view"] = view
        result["anchor"] = anchor.isoformat()
        return result
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@router.post("/api/featured/export")
async def export_calendar(request: Request):
    """Exporta a .xlsx la vista actual del Calendario. El frontend envía las
    cabeceras y filas YA filtradas/ordenadas/formateadas (incluida la expansión
    semanal Opera/Probabilidad por día y los indicadores convertidos a texto),
    de modo que el Excel sea idéntico a lo visible en pantalla.

    Body: {headers: [str], rows: [[val,...]], view, savedViewName?}"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    data = await request.json()
    headers = data.get("headers") or []
    rows = data.get("rows") or []
    view = (data.get("view") or "day").lower()
    if not headers:
        raise HTTPException(400, "headers required")

    wb = Workbook()
    ws = wb.active
    ws.title = {"day": "Calendario_Dia", "week": "Calendario_Semana", "month": "Calendario_Mes"}.get(view, "Calendario")
    ws.append([str(h) for h in headers])
    for row in rows:
        ws.append([("" if v is None else v) for v in row])

    fill = PatternFill("solid", fgColor="173D34")
    for cell in ws[1]:
        cell.fill = fill
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(vertical="center")
    ws.freeze_panes = "A2"
    n_cols = len(headers)
    ws.auto_filter.ref = f"A1:{get_column_letter(max(n_cols, 1))}{max(len(rows) + 1, 1)}"
    for idx in range(1, n_cols + 1):
        values = [ws.cell(row=r, column=idx).value for r in range(1, min(len(rows) + 1, 250) + 1)]
        width = min(max((len(str(v)) for v in values if v is not None), default=10) + 2, 48)
        ws.column_dimensions[get_column_letter(idx)].width = width

    output = BytesIO()
    wb.save(output)

    slug = data.get("savedViewName")
    slug = re.sub(r"[^a-z0-9]+", "_", str(slug).lower()).strip("_") if slug else "operaciones"
    stamp = date.today().isoformat()
    fname = f"calendario_{slug or 'operaciones'}_{stamp}.xlsx"
    return Response(
        content=output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.post("/api/featured/retrain")
async def retrain(request: Request):
    if not app_state.is_ready:
        raise HTTPException(400, "No data loaded")
    try:
        from kyo.forecasting.application.service import train_featured_models, predict_featured, save_cached_featured
        fm = train_featured_models(app_state.clean, incremental=False)
        result = predict_featured(app_state.clean, fm)
        app_state.featured_model = fm
        app_state.featured_cache = result
        save_cached_featured(result)
        return {"ok": True, **result}
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc

