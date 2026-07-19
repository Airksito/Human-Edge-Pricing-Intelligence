"""api/pricing.py — /api/pricing/*"""

from __future__ import annotations
import math
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from kyo.shared.application.state import app_state
from kyo.market.infrastructure.volatility_provider import get_vol_context
from kyo.pricing.domain.service import (
    calculate_acceptance_probability, recommend_spread,
    generate_spread_scenarios, calculate_expected_revenue,
)

router = APIRouter()

# El régimen de volatilidad realizada (USD/PEN, 30d) alimenta el pricing en dos
# canales: una prima aditiva en bps sobre el benchmark (volPremiumBps) y el
# contexto de mercado del motor de probabilidad, que antes dependía de un
# dropdown manual y llegaba siempre como "Estable" desde el Cotizador.
_REGIME_TO_CONTEXT = {
    "Estable": "Estable", "Normal": "Estable", "Volátil": "Volátil",
    "Alta volatilidad": "Alta", "Crisis": "Alta",
}


def _vol_snapshot() -> tuple[dict, float]:
    """(resumen para la UI, prima en bps). get_vol_context nunca lanza y cachea 6h.
    Incluye el pronóstico quant (GARCH/EWMA) para el panel de insights del Cotizador."""
    vol = get_vol_context()
    premium = float(vol.get("volPremiumBps") or 0)
    summary = {k: vol.get(k) for k in (
        "available", "regime", "annualizedVolPct", "dailyVolPct", "volPremiumBps", "source",
    )}
    forecast = vol.get("forecast") or None
    if forecast:
        summary["forecast"] = {k: forecast.get(k) for k in (
            "model", "forecastDailyVolPct", "forecastAnnualizedPct",
            "expectedDailyMovePips", "tcRange95", "volTrend", "spot", "garch",
            "harR2", "peakHoursLabel", "peakHoursSharePct",
        )}
    else:
        summary["forecast"] = None
    return summary, premium


def _market_context(data: dict, vol: dict) -> str:
    explicit = str(data.get("marketContext") or "").strip()
    if explicit:
        return explicit
    return _REGIME_TO_CONTEXT.get(str(vol.get("regime")), "Estable")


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
    client = _client_for(cu)
    vol, premium = _vol_snapshot()

    # La prima de volatilidad sube el benchmark de referencia: en régimen volátil
    # el "precio justo" histórico queda corto y la mesa debe cotizar más ancho.
    benchmark = _get_benchmark(cu)
    if benchmark is not None:
        benchmark += premium
    portfolio_median = (app_state.model_results or {}).get("portfolio_median_spread")
    if portfolio_median:
        portfolio_median += premium

    offer = {
        "proposed_spread": data.get("proposedSpread") or data.get("spread", 20),
        "amount_usd":      data.get("amount") or data.get("volumeUSD") or data.get("volumen_usd", 100_000),
        "product":         data.get("product") or data.get("producto") or "Spot",
        "market_context":  _market_context(data, vol),
        "portfolio_median": portfolio_median,
    }

    prob     = calculate_acceptance_probability(profile, offer, benchmark)
    rec      = recommend_spread(profile, offer, benchmark)
    scenarios = generate_spread_scenarios(profile, offer, benchmark)
    result = _frontend_result(client, profile, offer, prob, rec, scenarios, benchmark)
    result["vol"] = vol

    return JSONResponse(_sanitize({
        "ok": True,
        "result": result,
        "probability":   round(prob, 3),
        "likelihood":    "Alta" if prob >= 0.7 else "Media" if prob >= 0.4 else "Baja",
        "recommendation": rec,
        "scenarios":     scenarios,
        "benchmark":     benchmark,
        "vol":           vol,
        "marketContext": offer["market_context"],
        "profile_found": bool(profile),
    }))


@router.post("/api/pricing/curve")
async def curve(request: Request):
    data = await request.json()
    cu   = data.get("cu", "")
    profile   = _get_profile(cu) or data.get("clientProfile", {})
    vol, premium = _vol_snapshot()
    benchmark = _get_benchmark(cu)
    if benchmark is not None:
        benchmark += premium
    portfolio_median = (app_state.model_results or {}).get("portfolio_median_spread")
    if portfolio_median:
        portfolio_median += premium
    offer     = {"amount_usd": data.get("amount", 100_000), "product": data.get("product", "Spot"),
                 "market_context": _market_context(data, vol),
                 "portfolio_median": portfolio_median}
    scenarios = generate_spread_scenarios(profile, offer, benchmark)
    return JSONResponse(_sanitize({"scenarios": scenarios, "benchmark": benchmark, "vol": vol}))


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

