"""services/pricing.py — Prob. de aceptación y recomendación de spread.
Migrado de src/pricing.py, dependencia de utils.clamp internalizada.
"""

from __future__ import annotations
from kyo.pricing.domain.constants import SPREAD_CANDIDATES, spread_candidates

COMPLEX_TOKENS = ["forward", "swap", "opcion", "option", "ndf", "cobertura", "hedge"]


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _is_complex(product) -> bool:
    if not product: return False
    return any(t in str(product).lower() for t in COMPLEX_TOKENS)


def _get(profile, key, default=3.0):
    try:
        v = profile.get(key, default)
        return default if v is None else float(v)
    except (ValueError, TypeError):
        return default


def _benchmark(profile, benchmark_spread, portfolio_median=None) -> float:
    if benchmark_spread and float(benchmark_spread) > 0:
        return float(benchmark_spread)
    m = profile.get("median_spread")
    if m and float(m) > 0: return float(m)
    if portfolio_median and float(portfolio_median) > 0: return float(portfolio_median)
    return 20.0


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

    median = client_profile.get("median_spread")
    if median and float(median) > 0:
        med_gap = proposed - float(median)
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
    seg   = str(profile.get("client_segment", "")).lower()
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
    if not scenarios: return None

    rel      = _get(client_profile, "relationship_depth_score")
    ps       = _get(client_profile, "price_sensitivity_proxy")
    total_tx = _get(client_profile, "total_transactions", 0)
    bench    = _benchmark(client_profile, benchmark_spread, offer.get("portfolio_median"))

    best, best_score = None, -1e18
    for s in scenarios:
        score = s["expected_revenue"] * (0.5 + 0.5 * s["probability"])
        # Los castigos se refieren al benchmark DEL CLIENTE, no a un valor
        # absoluto: un cliente de rango alto no debe penalizarse por cotizar
        # dentro de su rango normal.
        if rel  >= 3.8 and s["spread"] > bench * 1.3:  score *= 0.7
        if total_tx < 5 and s["spread"] > bench:        score *= 0.8
        if ps   >= 3.8 and s["spread"] <= bench:        score *= 1.1
        if s["probability"] < 0.25:                     score *= 0.5
        # Penalizar spreads que sacrifican margen muy por debajo del benchmark
        # del cliente sin ganar aceptación proporcional (evita el sesgo a la baja).
        if bench > 0 and s["spread"] < bench * 0.5:     score *= 0.85
        if score > best_score:
            best_score, best = score, s
    return best


def generate_spread_scenarios(client_profile: dict, offer: dict,
                              benchmark_spread=None, prob_fn=None) -> list:
    amount = float(offer.get("amount_usd", 0.0))
    bench  = _benchmark(client_profile, benchmark_spread, offer.get("portfolio_median"))
    # prob_fn: callable(profile, offer, bench) -> float, inyectado desde la capa
    # de presentación (que conoce el modelo calibrado). El dominio NUNCA importa
    # de application/ (lo prohíbe tests/test_architecture.py, escaneo AST léxico).
    fn = prob_fn or calculate_acceptance_probability
    candidates = spread_candidates(client_profile, bench)
    out = []
    for spread in candidates:
        trial = {**offer, "proposed_spread": spread, "benchmark_spread": bench}
        prob  = fn(client_profile, trial, bench)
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
