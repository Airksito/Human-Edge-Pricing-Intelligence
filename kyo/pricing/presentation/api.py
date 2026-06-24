"""api/pricing.py — /api/pricing/*"""

from __future__ import annotations
import math
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from kyo.shared.application.state import app_state
from kyo.pricing.domain.service import (
    calculate_acceptance_probability, recommend_spread,
    generate_spread_scenarios, calculate_expected_revenue,
)

router = APIRouter()


def _get_profile(cu: str) -> dict:
    if app_state.profiles is None:
        return {}
    rows = app_state.profiles[app_state.profiles["cu"].astype(str) == str(cu)]
    return rows.iloc[0].to_dict() if len(rows) else {}


def _get_benchmark(cu: str) -> float | None:
    mr = app_state.model_results or {}
    return mr.get("client_median_lookup", {}).get(cu)


def _client_for(cu: str) -> dict:
    for client in (app_state.payload or {}).get("clients", []):
        if str(client.get("cu")) == str(cu):
            return client
    return {}


@router.post("/api/pricing/simulate")
async def simulate(request: Request):
    data = await request.json()
    cu   = data.get("cu", "")
    profile   = _get_profile(cu) or data.get("clientProfile", {})
    benchmark = _get_benchmark(cu)
    client = _client_for(cu)

    offer = {
        "proposed_spread": data.get("proposedSpread") or data.get("spread", 20),
        "amount_usd":      data.get("amount") or data.get("volumeUSD") or data.get("volumen_usd", 100_000),
        "product":         data.get("product") or data.get("producto") or "Spot",
        "market_context":  data.get("marketContext", "Estable"),
        "portfolio_median": (app_state.model_results or {}).get("portfolio_median_spread"),
    }

    prob     = calculate_acceptance_probability(profile, offer, benchmark)
    rec      = recommend_spread(profile, offer, benchmark)
    scenarios = generate_spread_scenarios(profile, offer, benchmark)
    result = _frontend_result(client, profile, offer, prob, rec, scenarios, benchmark)

    return JSONResponse(_sanitize({
        "ok": True,
        "result": result,
        "probability":   round(prob, 3),
        "likelihood":    "Alta" if prob >= 0.7 else "Media" if prob >= 0.4 else "Baja",
        "recommendation": rec,
        "scenarios":     scenarios,
        "benchmark":     benchmark,
        "profile_found": bool(profile),
    }))


@router.post("/api/pricing/curve")
async def curve(request: Request):
    data = await request.json()
    cu   = data.get("cu", "")
    profile   = _get_profile(cu) or data.get("clientProfile", {})
    benchmark = _get_benchmark(cu)
    offer     = {"amount_usd": data.get("amount", 100_000), "product": data.get("product", "Spot"),
                 "market_context": data.get("marketContext", "Estable"),
                 "portfolio_median": (app_state.model_results or {}).get("portfolio_median_spread")}
    scenarios = generate_spread_scenarios(profile, offer, benchmark)
    return JSONResponse(_sanitize({"scenarios": scenarios, "benchmark": benchmark}))


def _sanitize(obj):
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    try:
        import numpy as np
        if isinstance(obj, np.generic):
            return _sanitize(obj.item())
    except Exception:
        pass
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    return obj


def _frontend_result(client: dict, profile: dict, offer: dict, prob: float,
                     rec: dict | None, scenarios: list[dict], benchmark: float | None) -> dict:
    amount = float(offer.get("amount_usd") or 0)
    proposed = float(offer.get("proposed_spread") or 0)
    scenarios = sorted(scenarios or [], key=lambda s: s.get("spread", 0))
    if rec:
        recommended = float(rec.get("spread") or proposed or benchmark or 20)
    else:
        recommended = float(benchmark or proposed or 20)

    def closest(target: float, default: float) -> float:
        if not scenarios:
            return round(default, 1)
        row = min(scenarios, key=lambda s: abs(float(s.get("probability", 0)) - target))
        return round(float(row.get("spread") or default), 1)

    conservative = min(closest(0.85, recommended), recommended)
    aggressive = max(closest(0.50, recommended), recommended)
    decision = "Acepta" if prob >= 0.66 else "Negocia" if prob >= 0.40 else "Rechaza"
    rec_prob = calculate_acceptance_probability(
        profile, {**offer, "proposed_spread": recommended}, benchmark
    )
    scores = client.get("scores") or {}
    stats = client.get("stats") or {}
    spread_gap = proposed - float(benchmark or stats.get("medianAccepted") or recommended)
    concession = max(0.5, min(5.0, max(0, spread_gap) * 0.35 + float(scores.get("neg") or 50) / 45))
    rel = float(scores.get("rel") or 50)
    price = float(scores.get("price") or 50)
    risk_score = int(max(0, min(96, max(0, proposed - aggressive) * 12 + price * 0.28 - rel * 0.10)))
    drivers = [
        {"label": "Historial reciente del cliente", "val": round(-(spread_gap / max(recommended, 1)), 2)},
        {"label": "Sensibilidad al precio", "val": round(-(price / 100) * max(0, spread_gap) / 10, 2)},
        {"label": "Profundidad de relacion", "val": round((rel / 100) * 0.6, 2)},
        {"label": "Benchmark Python", "val": round((float(benchmark or recommended) - proposed) / max(proposed, 1), 2)},
    ]
    return {
        "probability": round(prob, 3),
        "decision": decision,
        "recommended": round(recommended, 1),
        "conservative": round(conservative, 1),
        "aggressive": round(aggressive, 1),
        "counteroffer": {
            "prob": 0.55 if decision == "Negocia" else 0.22,
            "counter": round(max(1.0, proposed - concession), 1),
            "concession": round(concession, 1),
        },
        "relationshipRisk": {
            "score": risk_score,
            "level": "Alto" if risk_score >= 60 else "Medio" if risk_score >= 32 else "Bajo",
        },
        "expRevenue": calculate_expected_revenue(amount, proposed, prob),
        "maxRevenue": amount * proposed / 10000.0,
        "recRevenue": calculate_expected_revenue(amount, recommended, rec_prob),
        "drivers": sorted(drivers, key=lambda d: abs(d["val"]), reverse=True),
        "benchmark": round(float(benchmark or recommended), 1),
        "threshold": round(float(stats.get("spreadThreshold") or aggressive), 1),
        "confidence": round(max(0.5, min(0.95, 0.56 + min(float(profile.get("total_transactions") or 0) / 500, 0.25) + abs(prob - 0.5) * 0.35)), 2),
    }

