"""services/pricing.py — Prob. de aceptación y recomendación de spread.
Migrado de src/pricing.py, dependencia de utils.clamp internalizada.
"""

from __future__ import annotations
import math

from kyo import settings as config
from kyo.pricing.domain.constants import SPREAD_CANDIDATES, spread_candidates
from kyo.pricing.domain.profile import (
    PROFILE_SCORE_FIELDS,
    normalise_profile,
    optional_finite,
)

COMPLEX_TOKENS = ["forward", "swap", "opcion", "option", "ndf", "cobertura", "hedge"]


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _is_complex(product) -> bool:
    if not product: return False
    return any(t in str(product).lower() for t in COMPLEX_TOKENS)


def _get(profile, key, default=3.0):
    value = optional_finite((profile or {}).get(key))
    if value is None:
        return default
    if key in PROFILE_SCORE_FIELDS and not 1.0 <= value <= 5.0:
        return default
    if key == "total_transactions" and value < 0:
        return default
    return value


def _positive_finite(value) -> float | None:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) and parsed > 0 else None


def resolve_benchmark(profile, benchmark_spread, portfolio_median=None) -> float:
    benchmark = _positive_finite(benchmark_spread)
    if benchmark is not None:
        return benchmark
    median = _positive_finite((profile or {}).get("median_spread"))
    if median is not None:
        return median
    portfolio = _positive_finite(portfolio_median)
    if portfolio is not None:
        return portfolio
    return 20.0


# Alias privado conservado para no alterar los consumidores internos existentes.
_benchmark = resolve_benchmark


def calculate_acceptance_probability(client_profile: dict, offer: dict, benchmark_spread=None) -> float:
    proposed  = float(offer.get("proposed_spread", 0.0))
    benchmark = _benchmark(client_profile, benchmark_spread, offer.get("portfolio_median"))

    price_sens   = _get(client_profile, "price_sensitivity_proxy")
    urgency      = _get(client_profile, "urgency_proxy_score")
    relationship = _get(client_profile, "relationship_depth_score")
    negotiation  = _get(client_profile, "negotiation_proxy_score")
    sophistication = _get(client_profile, "sophistication_score")
    total_tx     = _get(client_profile, "total_transactions", 0)

    prob = 0.55
    gap  = proposed - benchmark
    if gap > 0:
        prob -= gap * 0.015 * (price_sens / 3.0)
        prob -= max(negotiation - 3.0, 0.0) * 0.025
        if _is_complex(offer.get("product")):
            prob -= sophistication * 0.02 * 0.5
    else:
        prob += min(abs(gap) * 0.01, 0.15)

    median = _positive_finite((client_profile or {}).get("median_spread"))
    if median is not None:
        med_gap = proposed - median
        if med_gap > 0:
            prob -= med_gap * 0.008 * (price_sens / 3.0)

    prob += urgency * 0.035 * 0.4
    prob += relationship * 0.03 * 0.4
    if total_tx < 5:
        prob -= 0.05

    prob += _market_modifier(offer, client_profile)
    return clamp(prob, 0.05, 0.95)


def _market_modifier(offer: dict, profile: dict) -> float:
    ctx   = str(offer.get("market_context", "Estable")).lower()
    ps    = _get(profile, "price_sensitivity_proxy")
    urg   = _get(profile, "urgency_proxy_score")
    rel   = _get(profile, "relationship_depth_score")
    soph  = _get(profile, "sophistication_score")
    seg   = str(profile.get("client_segment", "")).strip().casefold()
    prop  = float(offer.get("proposed_spread", 0.0))
    bench = _benchmark(profile, offer.get("benchmark_spread"), offer.get("portfolio_median"))

    if "estable" in ctx or "stable" in ctx: return 0.0
    if "alta" in ctx or "high" in ctx:
        mod = 0.0
        if soph >= 3.5 or ps >= 3.5: mod -= 0.06
        if rel  >= 3.5: mod += 0.03
        return mod
    if "volátil" in ctx or "volatile" in ctx:
        mod = 0.0
        if ps  >= 3.5: mod -= 0.03
        if urg >= 3.5: mod += 0.02
        return mod
    if "especulat" in ctx or "speculat" in ctx:
        if "opportunistic" in seg and prop > bench: return -0.08
    return 0.0


def categorize_likelihood(prob: float) -> str:
    return "Alta" if prob >= 0.70 else "Media" if prob >= 0.40 else "Baja"


def calculate_expected_revenue(amount_usd: float, spread_bps: float, prob: float) -> float:
    return float(amount_usd) * (float(spread_bps) / 10000.0) * float(prob)


def recommend_spread(client_profile: dict, offer: dict, benchmark_spread=None,
                     prob_fn=None) -> dict | None:
    scenarios = generate_spread_scenarios(client_profile, offer, benchmark_spread, prob_fn)
    return recommend_from_scenarios(client_profile, offer, benchmark_spread, scenarios)


def commercial_spread_floor(client_profile: dict, benchmark_spread=None,
                            portfolio_median=None, *, client_at_risk=False) -> float:
    """Menor spread comercialmente defendible para la recomendacion central.

    El minimo historico limita toda la grilla. Para un cliente activo usamos
    una vara mas exigente: no regalar precio por debajo del promedio/mediana y
    respetar un benchmark reciente o condicionado por ticket cuando sea mayor.
    Si actividad lo marca en riesgo, el minimo historico se convierte en el
    piso de reactivacion y permite competir debajo del promedio.
    """
    profile = normalise_profile(client_profile)
    benchmark = (
        _positive_finite(benchmark_spread)
        or _positive_finite(portfolio_median)
    )
    historical_min = _positive_finite(profile.get("min_spread"))
    references = [
        historical_min,
        _positive_finite(profile.get("avg_spread")),
        _positive_finite(profile.get("median_spread")),
        benchmark,
    ]
    valid = [value for value in references if value is not None]
    if client_at_risk:
        # Un cliente que rompio su cadencia necesita precio de reactivacion:
        # el promedio deja de ser un piso rigido. Nunca inventamos un descuento
        # bajo su minimo observado; si falta, usamos la referencia valida mas
        # competitiva para priorizar conversion.
        floor = historical_min if historical_min is not None else (
            min(valid) if valid else float(config.SPREAD_FLOOR_BPS)
        )
    else:
        floor = max(valid) if valid else float(config.SPREAD_FLOOR_BPS)
    return min(floor, float(config.SPREAD_CEIL_BPS))


def recommend_from_scenarios(client_profile: dict, offer: dict, benchmark_spread,
                             scenarios: list[dict]) -> dict | None:
    """Maximiza ROF esperado dentro de una probabilidad conservadora de cierre.

    El benchmark no actua como un piso rigido: hacerlo podia recomendar un
    precio con baja aceptacion por encima de otro que el propio modelo marcaba
    como cobrable. El piso se deriva de la misma curva (objetivo 85%) y el
    recomendado conserva al menos 66% de aceptacion.
    """
    if not scenarios: return None

    minimum = min(
        scenarios,
        key=lambda s: abs(
            float(s.get("probability", 0.0))
            - float(config.MINIMUM_CHARGEABLE_TARGET_PROB)
        ),
    )
    floor = float(minimum.get("spread", 0.0))
    eligible = [s for s in scenarios if float(s.get("spread", 0.0)) >= floor]
    if not eligible:
        eligible = list(scenarios)

    sustainable = [
        s for s in eligible
        if float(s.get("probability", 0.0)) >= float(config.RECOMMENDED_MIN_PROB)
    ]
    if sustainable:
        # ROF esperado ya incorpora P(aceptacion): no se vuelve a multiplicar
        # por probabilidad, porque hacerlo dos veces sesgaba el optimo a la baja.
        return max(
            sustainable,
            key=lambda s: (float(s.get("expected_revenue", 0.0)),
                           float(s.get("spread", 0.0))),
        )

    # Si la grilla no cruza 66%, usar el punto de mayor aceptacion a partir del
    # piso; nunca saltar al benchmark solo porque sea mas alto.
    return max(
        eligible,
        key=lambda s: (float(s.get("probability", 0.0)),
                       -abs(float(s.get("spread", 0.0)) - floor),
                       float(s.get("expected_revenue", 0.0))),
    )


def generate_spread_scenarios(client_profile: dict, offer: dict,
                              benchmark_spread=None, prob_fn=None,
                              probabilities=None, candidates=None) -> list:
    client_profile = normalise_profile(client_profile)
    amount = float(offer.get("amount_usd", 0.0))
    bench  = _benchmark(client_profile, benchmark_spread, offer.get("portfolio_median"))
    # prob_fn: callable(profile, offer, bench) -> float, inyectado desde la capa
    # de presentación (que conoce el modelo calibrado). El dominio NUNCA importa
    # de application/ (lo prohíbe tests/test_architecture.py, escaneo AST léxico).
    fn = prob_fn or calculate_acceptance_probability
    candidate_values = (
        tuple(candidates) if candidates is not None
        else spread_candidates(client_profile, bench)
    )
    if candidates is None:
        floor_candidate = float(math.ceil(commercial_spread_floor(
            client_profile, bench, offer.get("portfolio_median"),
            client_at_risk=bool(offer.get("client_at_risk")),
        )))
        candidate_values = tuple(sorted(set((*candidate_values, floor_candidate))))
    supplied = list(probabilities) if probabilities is not None else None
    if supplied is not None and len(supplied) != len(candidate_values):
        raise ValueError("probabilities debe tener un valor por candidato")
    out = []
    for index, spread in enumerate(candidate_values):
        trial = {**offer, "proposed_spread": spread, "benchmark_spread": bench}
        prob  = supplied[index] if supplied is not None else fn(client_profile, trial, bench)
        rev   = calculate_expected_revenue(amount, spread, prob)
        out.append({
            "spread": spread, "probability": prob,
            "likelihood": categorize_likelihood(prob),
            "expected_revenue": rev,
            "rejection_risk": round(1 - prob, 3),
            "relationship_risk": _rel_risk(client_profile, spread, bench),
            "above_history": spread > client_profile.get("max_spread", bench),
        })
    return out


def _rel_risk(profile: dict, spread: float, bench: float) -> str:
    rel = _get(profile, "relationship_depth_score")
    if spread <= bench: return "Bajo"
    over = (spread - bench) / max(bench, 1)
    if rel >= 3.8 and over > 0.3: return "Alto"
    if over > 0.5: return "Medio"
    return "Bajo"
