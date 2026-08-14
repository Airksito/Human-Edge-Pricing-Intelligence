"""api/featured.py — /api/featured/*"""

from __future__ import annotations
import re
from datetime import date, datetime, timedelta
from io import BytesIO

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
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


def _shift_months(d: date, months: int) -> date:
    total = d.year * 12 + d.month - 1 + months
    year, month0 = divmod(total, 12)
    month = month0 + 1
    next_month = date(
        year + (month == 12), 1 if month == 12 else month + 1, 1
    )
    last_day = (next_month - timedelta(days=1)).day
    return date(year, month, min(d.day, last_day))


def _next_business_day(d: date) -> date:
    candidate = d + timedelta(days=1)
    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)
    return candidate


@router.get("/api/featured")
async def get_featured(request: Request):
    cache = app_state.featured_cache
    if cache:
        try:
            from kyo.forecasting.application.service import (
                CACHE_SCHEMA_VERSION,
                FEATURE_SCHEMA,
            )
            if (
                tuple(cache.get("featureSchema") or ()) != FEATURE_SCHEMA
                or cache.get("cacheSchemaVersion") != CACHE_SCHEMA_VERSION
            ):
                cache = None
        except Exception:
            cache = None
    if cache:
        return cache
    if app_state.is_ready and app_state.clean is not None:
        try:
            from kyo.forecasting.application.service import (
                dataset_key, train_featured_models, predict_featured, load_cached_featured,
            )
            # El caché de disco solo sirve si lo produjo ESTE libro: si no, sus CU
            # no existen en el roster y la vista se queda sin predicciones.
            cached = load_cached_featured(key=dataset_key(app_state.clean))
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


def _prob_fill(pct: int):
    """Semáforo de probabilidad, igual que la UI (70/40)."""
    from openpyxl.styles import PatternFill
    if pct >= 70:
        return PatternFill("solid", fgColor="D8F3E3"), "0B7A3B"  # verde
    if pct >= 40:
        return PatternFill("solid", fgColor="FBF0D0"), "9A6B00"  # ámbar
    return PatternFill("solid", fgColor="EEF1F4"), "6B7683"      # gris


def _pct_from_text(value) -> int | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", str(value))
    return int(round(float(m.group(1)))) if m else None


@router.post("/api/featured/export")
async def export_calendar(request: Request):
    """Exporta a .xlsx la vista actual del Calendario. El frontend envía las
    cabeceras y filas YA filtradas/ordenadas/formateadas (incluida la expansión
    semanal de Probabilidad por día y los indicadores convertidos a texto), más
    el título de la vista, los filtros activos y los KPIs, de modo que el Excel
    sea lo más parecido posible a lo visible en pantalla — por vista y filtros.

    Body: {headers, rows, cellTypes?, view, savedViewName?, title?, filters?, kpis?}"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    data = await request.json()
    headers = data.get("headers") or []
    rows = data.get("rows") or []
    cell_types = data.get("cellTypes") or []
    raw_view = str(data.get("view") or "month").lower()
    # `day` fue una vista de UI legada. Los exports actuales solo distinguen
    # Semana y Mes; cualquier valor viejo/desconocido se restaura como Mes.
    view = "week" if raw_view == "week" else "month"
    title = str(data.get("title") or "Calendario de operaciones")
    filters = [str(f) for f in (data.get("filters") or [])]
    kpis = data.get("kpis") or []
    if not headers:
        raise HTTPException(400, "headers required")

    wb = Workbook()
    ws = wb.active
    ws.title = "Calendario_Semana" if view == "week" else "Calendario_Mes"
    ws.sheet_view.showGridLines = False
    n_cols = max(len(headers), 1)
    last_col = get_column_letter(n_cols)

    ink = "173D34"

    # --- Bloque de encabezado: título, generado, KPIs y filtros aplicados ---
    r = 1
    ws.merge_cells(f"A{r}:{last_col}{r}")
    tcell = ws.cell(row=r, column=1, value=title)
    tcell.font = Font(color="FFFFFF", bold=True, size=13)
    tcell.fill = PatternFill("solid", fgColor=ink)
    tcell.alignment = Alignment(vertical="center", horizontal="left", indent=1)
    ws.row_dimensions[r].height = 26
    r += 1

    ws.merge_cells(f"A{r}:{last_col}{r}")
    gcell = ws.cell(row=r, column=1, value="Generado " + date.today().isoformat())
    gcell.font = Font(color="6B7683", italic=True, size=10)
    r += 1

    if kpis:
        r += 1
        for i, kv in enumerate(kpis):
            label = str(kv[0]) if len(kv) > 0 else ""
            value = str(kv[1]) if len(kv) > 1 else ""
            col = 1 + (i * 2)
            lc = ws.cell(row=r, column=col, value=label)
            lc.font = Font(color="6B7683", bold=True, size=9)
            vc = ws.cell(row=r + 1, column=col, value=value)
            vc.font = Font(color=ink, bold=True, size=12)
        r += 2

    if filters:
        r += 1
        fl = ws.cell(row=r, column=1, value="Filtros aplicados")
        fl.font = Font(color="6B7683", bold=True, size=9)
        r += 1
        ws.merge_cells(f"A{r}:{last_col}{r}")
        fv = ws.cell(row=r, column=1, value=" · ".join(filters))
        fv.font = Font(color=ink, size=10.5)
        fv.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    else:
        r += 1
        ws.merge_cells(f"A{r}:{last_col}{r}")
        fv = ws.cell(row=r, column=1, value="Sin filtros aplicados (vista completa)")
        fv.font = Font(color="6B7683", italic=True, size=10)
        r += 1

    r += 1  # fila en blanco antes de la tabla
    header_row = r

    # --- Cabecera de la tabla ---
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=c, value=str(h))
        cell.fill = PatternFill("solid", fgColor=ink)
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(vertical="center", horizontal="center" if (cell_types[c - 1] if c - 1 < len(cell_types) else "text") != "text" else "left")

    # --- Filas con semáforo de probabilidad y colores de Compra/Venta ---
    for ri, row in enumerate(rows):
        excel_row = header_row + 1 + ri
        for c, value in enumerate(row, start=1):
            cell = ws.cell(row=excel_row, column=c, value=("" if value is None else value))
            ctype = cell_types[c - 1] if c - 1 < len(cell_types) else "text"
            if ctype == "prob":
                pct = _pct_from_text(value)
                if pct is not None:
                    fill, fg = _prob_fill(pct)
                    cell.fill = fill
                    cell.font = Font(color=fg, bold=True)
                cell.alignment = Alignment(horizontal="center")
            elif ctype == "direction":
                v = str(value)
                if v == "Venta":
                    cell.font = Font(color="1F6FEB", bold=True)
                elif v == "Compra":
                    cell.font = Font(color="0B7A3B", bold=True)
                cell.alignment = Alignment(horizontal="center")

    ws.freeze_panes = f"A{header_row + 1}"
    ws.auto_filter.ref = f"A{header_row}:{last_col}{header_row + max(len(rows), 0)}"
    for idx in range(1, n_cols + 1):
        values = [ws.cell(row=rr, column=idx).value for rr in range(header_row, min(header_row + len(rows), header_row + 250) + 1)]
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


@router.get("/api/featured/export-detailed")
async def export_detailed_calendar(months: int = 2, recent_months: int = 6):
    """Exporta la matriz cliente × fecha con las 28 columnas auditables."""
    if not (app_state.is_ready and app_state.clean is not None):
        raise HTTPException(
            400,
            "Carga primero un detalle de operaciones en Datos > Transacciones.",
        )
    if not 1 <= months <= 6:
        raise HTTPException(400, "months debe estar entre 1 y 6.")
    if not 0 <= recent_months <= 60:
        raise HTTPException(400, "recent_months debe estar entre 0 y 60.")

    try:
        import pandas as pd
        from kyo.forecasting.application.detailed_export import (
            build_detailed_calendar_workbook,
        )
        from kyo.forecasting.application.service import (
            predict_featured_calendar_detailed,
            train_featured_models,
        )

        latest = pd.to_datetime(
            app_state.clean["fecha_laboral"], errors="coerce"
        ).max()
        if pd.isna(latest):
            raise ValueError(
                "No se pudo determinar la última fecha de operación."
            )
        start = _next_business_day(latest.date())
        end = _shift_months(start, months) - timedelta(days=1)

        def _generate():
            model = app_state.featured_model or train_featured_models(
                app_state.clean
            )
            app_state.featured_model = model
            detail = predict_featured_calendar_detailed(
                app_state.clean,
                model,
                start,
                end,
                recent_months=recent_months or None,
            )
            workbook = build_detailed_calendar_workbook(detail)
            clients = int(detail["cu"].nunique()) if "cu" in detail else 0
            return workbook, len(detail), clients

        content, rows, clients = await run_in_threadpool(_generate)
        stamp = datetime.now().strftime("%Y%m%d_%H%M")
        filename = f"calendario_modelo_detallado_{stamp}.xlsx"
        return Response(
            content=content,
            media_type=(
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Calendar-Start": start.isoformat(),
                "X-Calendar-End": end.isoformat(),
                "X-Calendar-Rows": str(rows),
                "X-Calendar-Clients": str(clients),
            },
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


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
