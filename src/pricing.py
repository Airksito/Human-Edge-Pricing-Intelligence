"""Pricing and simulation logic for KYO.

Produces a SIMULATED acceptance probability based on historical spread
benchmarks and behavioral proxies. It is a decision-support estimate, not a
prediction of true client acceptance.
"""

from src.utils import clamp

SPREAD_CANDIDATES = [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 70, 80]

COMPLEX_TOKENS = ["forward", "swap", "opcion", "option", "ndf", "cobertura", "hedge"]


def _is_complex(product) -> bool:
    if not product:
        return False
    low = str(product).lower()
    return any(t in low for t in COMPLEX_TOKENS)


def _get(profile, key, default=3.0):
    try:
        val = profile.get(key, default)
        return default if val is None else float(val)
    except (ValueError, TypeError):
        return default


def _resolve_benchmark(profile, benchmark_spread, portfolio_median=None):
    if benchmark_spread is not None and benchmark_spread > 0:
        return float(benchmark_spread)
    median = profile.get("median_spread")
    if median and median > 0:
        return float(median)
    if portfolio_median and portfolio_median > 0:
        return float(portfolio_median)
    return 20.0  # neutral default in bps


def calculate_acceptance_probability(client_profile, offer, benchmark_spread=None):
    """Return a simulated acceptance probability in [0.05, 0.95]."""
    base = 0.55

    proposed = float(offer.get("proposed_spread", 0.0))
    benchmark = _resolve_benchmark(
        client_profile, benchmark_spread, offer.get("portfolio_median")
    )

    price_sens = _get(client_profile, "price_sensitivity_proxy")
    urgency = _get(client_profile, "urgency_proxy_score")
    relationship = _get(client_profile, "relationship_depth_score")
    negotiation = _get(client_profile, "negotiation_proxy_score")
    sophistication = _get(client_profile, "sophistication_score")
    total_tx = _get(client_profile, "total_transactions", 0)

    prob = base

    # Spread gap vs benchmark.
    spread_gap = proposed - benchmark
    if spread_gap > 0:
        prob -= spread_gap * 0.015 * (price_sens / 3.0)
        # Negotiators above the midpoint push back when overpriced
        # (previous 0.025*0.1 scaling made this term negligible).
        prob -= max(negotiation - 3.0, 0.0) * 0.025
        if _is_complex(offer.get("product")):
            prob -= sophistication * 0.02 * 0.5
    else:
        # Sharper than benchmark: modest acceptance lift.
        prob += min(abs(spread_gap) * 0.01, 0.15)

    # Gap vs client historical median.
    median = client_profile.get("median_spread")
    if median and median > 0:
        med_gap = proposed - median
        if med_gap > 0:
            prob -= med_gap * 0.008 * (price_sens / 3.0)

    # Behavioral bonuses.
    prob += urgency * 0.035 * 0.4
    prob += relationship * 0.03 * 0.4

    # Low-data penalty.
    if total_tx < 5:
        prob -= 0.05

    # Market context.
    prob += _market_context_modifier(offer, client_profile)

    return clamp(prob, 0.05, 0.95)


def _market_context_modifier(offer, profile):
    ctx = str(offer.get("market_context", "Estable")).lower()
    price_sens = _get(profile, "price_sensitivity_proxy")
    urgency = _get(profile, "urgency_proxy_score")
    relationship = _get(profile, "relationship_depth_score")
    sophistication = _get(profile, "sophistication_score")
    segment = str(profile.get("client_segment", "")).lower()
    proposed = float(offer.get("proposed_spread", 0.0))
    benchmark = _resolve_benchmark(profile, offer.get("benchmark_spread"), offer.get("portfolio_median"))

    mod = 0.0
    if "estable" in ctx or "stable" in ctx:
        mod = 0.0
    elif "alta" in ctx or "high" in ctx:  # high volatility
        if sophistication >= 3.5 or price_sens >= 3.5:
            mod -= 0.06
        if relationship >= 3.5:
            mod += 0.03
    elif "volátil" in ctx or "volatil" in ctx or "volatile" in ctx:
        if price_sens >= 3.5:
            mod -= 0.03
        if urgency >= 3.5:
            mod += 0.02
    elif "especulat" in ctx or "speculat" in ctx:
        if "opportunistic" in segment and proposed > benchmark:
            mod -= 0.08
    return mod


def categorize_likelihood(probability):
    if probability >= 0.70:
        return "Alta"
    if probability >= 0.40:
        return "Media"
    return "Baja"


def calculate_expected_revenue(amount_usd, spread_bps, probability):
    return float(amount_usd) * (float(spread_bps) / 10000.0) * float(probability)


def recommend_spread(client_profile, offer, benchmark_spread=None):
    """Pick the spread that best balances expected revenue and risk."""
    scenarios = generate_spread_scenarios(client_profile, offer, benchmark_spread)
    if not scenarios:
        return None

    relationship = _get(client_profile, "relationship_depth_score")
    price_sens = _get(client_profile, "price_sensitivity_proxy")
    total_tx = _get(client_profile, "total_transactions", 0)
    benchmark = _resolve_benchmark(client_profile, benchmark_spread, offer.get("portfolio_median"))

    best = None
    best_score = -1e18
    for s in scenarios:
        rev = s["expected_revenue"]
        prob = s["probability"]
        spread = s["spread"]

        # Risk-adjusted utility.
        score = rev * (0.5 + 0.5 * prob)

        # Penalize harming high-relationship clients with wide spreads.
        if relationship >= 3.8 and spread > benchmark * 1.3:
            score *= 0.7
        # Conservative for low-data clients.
        if total_tx < 5 and spread > benchmark:
            score *= 0.8
        # Reward sharper pricing for price-sensitive clients.
        if price_sens >= 3.8 and spread <= benchmark:
            score *= 1.1
        # Avoid extreme rejection risk.
        if prob < 0.25:
            score *= 0.5

        if score > best_score:
            best_score = score
            best = s

    return best


def generate_spread_scenarios(client_profile, offer, benchmark_spread=None):
    """Evaluate all candidate spreads for the given offer."""
    amount = float(offer.get("amount_usd", 0.0))
    benchmark = _resolve_benchmark(client_profile, benchmark_spread, offer.get("portfolio_median"))
    out = []
    for spread in SPREAD_CANDIDATES:
        trial = dict(offer)
        trial["proposed_spread"] = spread
        trial["benchmark_spread"] = benchmark
        prob = calculate_acceptance_probability(client_profile, trial, benchmark)
        rev = calculate_expected_revenue(amount, spread, prob)
        out.append({
            "spread": spread,
            "probability": prob,
            "likelihood": categorize_likelihood(prob),
            "expected_revenue": rev,
            "rejection_risk": round(1 - prob, 3),
            "relationship_risk": _relationship_risk(client_profile, spread, benchmark),
            "above_history": spread > client_profile.get("max_spread", benchmark),
        })
    return out


def _relationship_risk(profile, spread, benchmark):
    rel = _get(profile, "relationship_depth_score")
    if spread <= benchmark:
        return "Bajo"
    over = (spread - benchmark) / max(benchmark, 1)
    if rel >= 3.8 and over > 0.3:
        return "Alto"
    if over > 0.5:
        return "Medio"
    return "Bajo"


