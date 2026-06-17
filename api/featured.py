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
    if app_state.is_ready and app_state.clean is not None:
        try:
            from src.featured import train_featured_models, predict_featured, load_cached_featured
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


@router.post("/api/featured/retrain")
async def retrain(request: Request):
    if not app_state.is_ready:
        raise HTTPException(400, "No data loaded")
    try:
        from src.featured import train_featured_models, predict_featured, save_cached_featured
        fm = train_featured_models(app_state.clean, incremental=False)
        result = predict_featured(app_state.clean, fm)
        app_state.featured_model = fm
        app_state.featured_cache = result
        save_cached_featured(result)
        return {"ok": True, **result}
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
