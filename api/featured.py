"""api/featured.py — /api/featured/*"""

from __future__ import annotations
from fastapi import APIRouter, HTTPException, Request
from state import app_state

router = APIRouter()


@router.get("/api/featured")
async def get_featured(request: Request):
    cache = app_state.featured_cache
    if cache:
        return cache
    # Calcular on-demand si hay datos
    if app_state.is_ready and app_state.clean is not None:
        try:
            from src.featured import build_featured_predictions, load_or_train_featured_model
            fm = app_state.featured_model or load_or_train_featured_model(
                app_state.clean, app_state.tx_features)
            result = build_featured_predictions(app_state.clean, fm)
            app_state.featured_model = fm
            app_state.featured_cache = result
            return result
        except Exception as exc:
            raise HTTPException(500, str(exc)) from exc
    return {"featured": [], "generated_at": None, "status": "no_data"}


@router.post("/api/featured")
async def featured_demo(request: Request):
    data = await request.json()
    # Modo demo: usa perfiles del payload
    try:
        from src.featured import build_demo_featured
        result = build_demo_featured(data.get("clients", []))
        return result
    except Exception:
        return {"featured": data.get("clients", [])[:5], "status": "demo"}


@router.post("/api/featured/retrain")
async def retrain(request: Request):
    if not app_state.is_ready:
        raise HTTPException(400, "No data loaded")
    try:
        from src.featured import load_or_train_featured_model, build_featured_predictions
        fm = load_or_train_featured_model(app_state.clean, app_state.tx_features, force=True)
        result = build_featured_predictions(app_state.clean, fm)
        app_state.featured_model = fm
        app_state.featured_cache = result
        return {"ok": True, **result}
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
