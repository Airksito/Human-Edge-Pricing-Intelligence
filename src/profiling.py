"""Infer behavioral proxy profiles from client-level features.

These are behavioral PROXIES inferred from transaction patterns, not true
personality profiles. Scores range 1-5.
"""

import numpy as np
import pandas as pd

from src.utils import clamp

SCORE_COLUMNS = [
    "price_sensitivity_proxy",
    "relationship_depth_score",
    "sophistication_score",
    "urgency_proxy_score",
    "negotiation_proxy_score",
    "risk_appetite_proxy",
]


def _pct_rank(series: pd.Series, value) -> float:
    """Percentile rank (0-1) of value within series."""
    s = series.dropna()
    if len(s) <= 1:
        return 0.5
    return float((s < value).mean())


def infer_client_profiles(client_features_df: pd.DataFrame) -> pd.DataFrame:
    """Add behavioral proxy scores and a segment to each client row."""
    if client_features_df is None or len(client_features_df) == 0:
        return client_features_df

    df = client_features_df.copy()

    portfolio_avg_spread = df["avg_spread"].mean()
    portfolio_med_spread = df["avg_spread"].median()

    profiles = []
    for _, c in df.iterrows():
        tx = c["total_transactions"]
        vol_rank = _pct_rank(df["total_volume_usd"], c["total_volume_usd"])
        freq_rank = _pct_rank(df["transaction_frequency_score"], c["transaction_frequency_score"])
        # Lower spread vs portfolio => higher sensitivity/negotiation.
        # Medians (not means) so a single outlier ticket doesn't distort the proxy.
        client_med = c.get("median_spread") or c["avg_spread"]
        spread_below = 0.0
        if portfolio_med_spread and portfolio_med_spread > 0:
            spread_below = clamp(
                (portfolio_med_spread - client_med) / portfolio_med_spread, -1, 1
            )
        spread_var = 0.0
        if client_med and client_med > 0:
            spread_var = clamp(c["spread_std"] / client_med, 0, 1)

        # 1. Price Sensitivity Proxy
        price_sens = 1 + 4 * clamp(
            0.45 * vol_rank + 0.35 * max(spread_below, 0) + 0.20 * spread_var, 0, 1
        )

        # 2. Relationship Depth Score
        tx_rank = _pct_rank(df["total_transactions"], tx)
        active_rank = _pct_rank(df["active_days"], c["active_days"])
        loyalty = 0.0
        if c.get("channel_diversity", 1) and c.get("trader_diversity", 1):
            # Few distinct channels/traders => deeper, more consistent relationship.
            loyalty = (1.0 / c["channel_diversity"] + 1.0 / c["trader_diversity"]) / 2.0
        relationship = 1 + 4 * clamp(
            0.35 * tx_rank + 0.25 * vol_rank + 0.20 * active_rank + 0.20 * loyalty, 0, 1
        )

        # 3. Sophistication Score
        prod_div_rank = _pct_rank(df["product_diversity"], c["product_diversity"])
        curr_div_rank = _pct_rank(df["currency_diversity"], c.get("currency_diversity", 1))
        sophistication = 1 + 4 * clamp(
            0.30 * prod_div_rank + 0.20 * curr_div_rank + 0.25 * vol_rank
            + 0.25 * c.get("complex_product_ratio", 0.0), 0, 1
        )

        # 4. Urgency Proxy Score
        gap = c.get("avg_days_between_transactions", np.nan)
        gap_short = 0.5
        if not pd.isna(gap):
            # shorter gaps => more urgency. 1 day -> high, 60+ days -> low.
            gap_short = clamp(1 - (gap / 60.0), 0, 1)
        urgency = 1 + 4 * clamp(0.6 * freq_rank + 0.4 * gap_short, 0, 1)

        # 5. Negotiation Proxy Score
        negotiation = 1 + 4 * clamp(
            0.35 * max(spread_below, 0) + 0.30 * vol_rank + 0.20 * freq_rank
            + 0.15 * spread_var, 0, 1
        )

        # 6. Risk Appetite Proxy
        vol_volatility = clamp(c.get("volume_volatility", 0.0), 0, 1)
        risk = 1 + 4 * clamp(
            0.30 * prod_div_rank + 0.25 * vol_volatility
            + 0.25 * c.get("complex_product_ratio", 0.0) + 0.20 * (1 - gap_short), 0, 1
        )

        # Confidence by data volume.
        if tx >= 20:
            confidence = "Alta"
        elif tx >= 8:
            confidence = "Media"
        else:
            confidence = "Baja"

        scores = {
            "price_sensitivity_proxy": round(price_sens, 2),
            "relationship_depth_score": round(relationship, 2),
            "sophistication_score": round(sophistication, 2),
            "urgency_proxy_score": round(urgency, 2),
            "negotiation_proxy_score": round(negotiation, 2),
            "risk_appetite_proxy": round(risk, 2),
            "data_confidence": confidence,
        }
        scores["client_segment"] = _assign_segment(c, scores, tx)
        profiles.append(scores)

    scores_df = pd.DataFrame(profiles, index=df.index)
    return pd.concat([df, scores_df], axis=1)


def _assign_segment(c, scores, tx) -> str:
    """Assign a single behavioral segment label."""
    if tx < 5:
        return "Low-Data Client"

    price = scores["price_sensitivity_proxy"]
    rel = scores["relationship_depth_score"]
    soph = scores["sophistication_score"]
    urg = scores["urgency_proxy_score"]
    neg = scores["negotiation_proxy_score"]
    risk = scores["risk_appetite_proxy"]
    complex_ratio = c.get("complex_product_ratio", 0.0)
    vol_volatility = c.get("volume_volatility", 0.0)

    # Sophisticated hedger: complex products + high sophistication.
    if soph >= 3.8 and complex_ratio >= 0.25:
        return "Sophisticated Hedger"
    # Opportunistic / variable: high volume volatility + irregular timing.
    if vol_volatility >= 0.7 and risk >= 3.5:
        return "Opportunistic / Variable Client"
    # Price-sensitive frequent operator.
    if price >= 3.8 and urg >= 3.3 and neg >= 3.3:
        return "Price-Sensitive Frequent Operator"
    # High-volume strategic client.
    if c.get("volume_tier") == "Estratégico" or c["total_volume_usd"] >= c.get("_strategic_threshold", float("inf")):
        return "High-Volume Strategic Client"
    # Relationship-driven corporate.
    if rel >= 3.6:
        return "Relationship-Driven Corporate"
    # Occasional SME.
    if tx < 12 and c["avg_volume_usd"] < 250_000:
        return "Occasional SME"

    # Fallback by dominant trait.
    traits = {
        "Price-Sensitive Frequent Operator": price,
        "Relationship-Driven Corporate": rel,
        "Sophisticated Hedger": soph,
    }
    return max(traits, key=traits.get)
