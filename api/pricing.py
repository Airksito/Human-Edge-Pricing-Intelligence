"""api/pricing.py — /api/pricing/*"""

from __future__ import annotations
from fastapi import APIRouter, HTTPException, Request

from state import app_state
from services.pricing import (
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
    if not mr.get("trained"):
        return None
    return mr.get("client_median_lookup", {}).get(cu)


@router.post("/api/pricing/simulate")
async def simulate(request: Request):
    data = await request.json()
    cu   = data.get("cu", "")
    profile   = _get_profile(cu) or data.get("clientProfile", {})
    benchmark = _get_benchmark(cu)

    offer = {
        "proposed_spread": data.get("proposedSpread") or data.get("spread", 20),
        "amount_usd":      data.get("amount") or data.get("volumeUSD", 100_000),
        "product":         data.get("product", "Spot"),
        "market_context":  data.get("marketContext", "Estable"),
        "portfolio_median": (app_state.model_results or {}).get("portfolio_median_spread"),
    }

    prob     = calculate_acceptance_probability(profile, offer, benchmark)
    rec      = recommend_spread(profile, offer, benchmark)
    scenarios = generate_spread_scenarios(profile, offer, benchmark)

    return {
        "probability":   round(prob, 3),
        "likelihood":    "Alta" if prob >= 0.7 else "Media" if prob >= 0.4 else "Baja",
        "recommendation": rec,
        "scenarios":     scenarios,
        "benchmark":     benchmark,
        "profile_found": bool(profile),
    }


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
    return {"scenarios": scenarios, "benchmark": benchmark}
