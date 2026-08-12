"""api/pricing.py — /api/pricing/*"""

from __future__ import annotations
from io import BytesIO
import math
import re
from urllib.parse import quote
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, StreamingResponse

from kyo.shared.application.state import app_state
from kyo.market.infrastructure.volatility_provider import get_vol_context
from kyo.pricing.application.benchmark import client_trend, forward_opportunity
from kyo.pricing.application.evaluation import (
    benchmark_source,
    build_pricing_context,
    compact_result,
    evaluate_pricing_items,
)
router = APIRouter()


@router.post("/api/pricing/export")
async def export_pricing(request: Request):
    """Exporta el estado visible del Cotizador en una única hoja Excel."""
    data = await request.json()
    client = data.get("client") or {}
    result = data.get("result") or {}
    if not client or not result:
        raise HTTPException(400, "Selecciona un cliente y genera una cotización antes de exportar.")
    from kyo.pricing.application.export import build_pricing_workbook

    body = build_pricing_workbook(data)
    base = str(client.get("name") or client.get("cu") or "cliente")
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", base).strip("_")[:48] or "cliente"
    filename = f"cotizador_{slug}.xlsx"
    return StreamingResponse(
        BytesIO(body),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
            "X-Download-Filename": quote(filename),
        },
    )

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


def _benchmark_source(rf_bench, profile, portfolio) -> str:
    """Compatibilidad para tests/consumidores del helper historico."""
    return benchmark_source(rf_bench, profile, portfolio)


def _make_prob_fn(model_state):
    """Callable(profile, offer, bench) para inyectar en el dominio, o None."""
    if not model_state:
        return None
    from kyo.pricing.application.acceptance import acceptance_probability
    return lambda profile, offer, bench: acceptance_probability(
        profile, offer, bench, model_state
    )


def _client_for(cu: str) -> dict:
    for client in (app_state.payload or {}).get("clients", []):
        if str(client.get("cu")) == str(cu):
            return client
    return {}


@router.post("/api/pricing/simulate")
async def simulate(request: Request):
    data = await request.json()
    vol, premium = _vol_snapshot()
    context = build_pricing_context(
        profiles=app_state.profiles,
        payload=app_state.payload,
        model_results=app_state.model_results,
        acceptance_state=app_state.acceptance_state,
        volatility=vol,
        volatility_premium=premium,
        market_context=_market_context(data, vol),
        benchmark_index=app_state.benchmark_index,
    )
    evaluation = evaluate_pricing_items([data], context)[0]
    trend = client_trend(app_state.benchmark_index, evaluation.get("cu"))
    product_recommendation = forward_opportunity(
        data.get("bankProfile"), trend,
        data.get("product") or data.get("producto"),
        evaluation.get("benchmark"),
    )
    evaluation["result"]["vol"] = vol
    evaluation["result"]["productRecommendation"] = product_recommendation
    response = {
        "ok": True,
        # Señal de display: la dirección en que se mueve el cliente una vez
        # descontado el efecto del ticket. NUNCA entra al cálculo del precio.
        "trend": trend,
        **{
            key: value for key, value in evaluation.items()
            if key not in {"id", "legacy_benchmark"}
        },
        # Compatibilidad: este campo historicamente exponia solo el benchmark
        # proveniente del RF (con prima), no la cascada efectiva del resultado.
        "benchmark": evaluation.get("legacy_benchmark"),
        "vol": vol,
    }
    return JSONResponse(_sanitize(response))


@router.post("/api/pricing/simulate-batch")
async def simulate_batch(request: Request):
    try:
        data = await request.json()
    except Exception as exc:
        raise HTTPException(400, "El cuerpo debe ser JSON valido.") from exc
    if not isinstance(data, dict):
        raise HTTPException(400, "El cuerpo debe ser un objeto JSON.")
    items = data.get("items")
    if not isinstance(items, list):
        raise HTTPException(400, "items debe ser una lista de ofertas.")
    if len(items) > 500:
        raise HTTPException(400, "items admite como maximo 500 ofertas.")
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise HTTPException(400, f"items[{index}] debe ser un objeto.")

    vol, premium = _vol_snapshot()
    context = build_pricing_context(
        profiles=app_state.profiles,
        payload=app_state.payload,
        model_results=app_state.model_results,
        acceptance_state=app_state.acceptance_state,
        volatility=vol,
        volatility_premium=premium,
        market_context=_market_context(data, vol),
        benchmark_index=app_state.benchmark_index,
    )
    evaluations = await run_in_threadpool(evaluate_pricing_items, items, context)
    results = [compact_result(item) for item in evaluations]
    return JSONResponse(_sanitize({"ok": True, "results": results}))


@router.post("/api/pricing/curve")
async def curve(request: Request):
    data = await request.json()
    vol, premium = _vol_snapshot()
    context = build_pricing_context(
        profiles=app_state.profiles,
        payload=app_state.payload,
        model_results=app_state.model_results,
        acceptance_state=app_state.acceptance_state,
        volatility=vol,
        volatility_premium=premium,
        market_context=_market_context(data, vol),
        benchmark_index=app_state.benchmark_index,
    )
    evaluation = evaluate_pricing_items([data], context)[0]
    scenarios = evaluation.get("scenarios") or []
    curve_points = [
        {
            "spread": scenario.get("spread"),
            "probability": scenario.get("probability"),
            "expRevenue": scenario.get("expected_revenue"),
        }
        for scenario in scenarios
    ]
    return JSONResponse(_sanitize({
        "ok": True,
        "curve": curve_points,
        "scenarios": scenarios,
        "benchmark": evaluation.get("benchmark"),
        "pricingMode": (evaluation.get("result") or {}).get("pricingMode"),
        "vol": vol,
    }))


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
