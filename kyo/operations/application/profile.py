"""pipeline/profile.py — Scores conductuales por cliente.
Migrado de src/profiling.py con la dependencia de utils.clamp internalizada.
"""

from __future__ import annotations
import numpy as np
import pandas as pd


def score(client_features: pd.DataFrame) -> pd.DataFrame:
    """Añade scores 1-5 + segmento a cada fila del DataFrame de clientes."""
    if client_features is None or len(client_features) == 0:
        return client_features

    df = client_features.copy()
    portfolio_med = df["avg_spread"].median()

    rows = []
    for _, c in df.iterrows():
        rows.append(_score_client(c, df, portfolio_med))

    scores_df = pd.DataFrame(rows, index=df.index)
    return pd.concat([df, scores_df], axis=1)


# ------------------------------------------------------------------

def _score_client(c, df: pd.DataFrame, portfolio_med: float) -> dict:
    tx       = c["total_transactions"]
    vol_rank  = _pct(df["total_volume_usd"], c["total_volume_usd"])
    freq_rank = _pct(df["transaction_frequency_score"], c["transaction_frequency_score"])

    client_med  = c.get("median_spread") or c["avg_spread"]
    spread_below = 0.0
    if portfolio_med and portfolio_med > 0:
        spread_below = clamp((portfolio_med - client_med) / portfolio_med, -1, 1)
    spread_var = 0.0
    if client_med and client_med > 0:
        spread_var = clamp(c["spread_std"] / client_med, 0, 1)

    price_sens = 1 + 4 * clamp(
        0.45 * vol_rank + 0.35 * max(spread_below, 0) + 0.20 * spread_var, 0, 1)

    tx_rank     = _pct(df["total_transactions"], tx)
    active_rank = _pct(df["active_days"], c["active_days"])
    loyalty = 0.0
    cd, td = c.get("channel_diversity", 1), c.get("trader_diversity", 1)
    if cd and td:
        loyalty = (1.0 / max(cd, 1) + 1.0 / max(td, 1)) / 2.0
    relationship = 1 + 4 * clamp(
        0.35 * tx_rank + 0.25 * vol_rank + 0.20 * active_rank + 0.20 * loyalty, 0, 1)

    pd_rank   = _pct(df["product_diversity"], c["product_diversity"])
    curr_rank = _pct(df["currency_diversity"], c.get("currency_diversity", 1))
    sophistication = 1 + 4 * clamp(
        0.30 * pd_rank + 0.20 * curr_rank + 0.25 * vol_rank
        + 0.25 * c.get("complex_product_ratio", 0.0), 0, 1)

    gap       = c.get("avg_days_between_transactions", np.nan)
    gap_short = 0.5 if pd.isna(gap) else clamp(1 - gap / 60.0, 0, 1)
    urgency   = 1 + 4 * clamp(0.6 * freq_rank + 0.4 * gap_short, 0, 1)

    negotiation = 1 + 4 * clamp(
        0.35 * max(spread_below, 0) + 0.30 * vol_rank + 0.20 * freq_rank
        + 0.15 * spread_var, 0, 1)

    vol_vol = clamp(c.get("volume_volatility", 0.0), 0, 1)
    risk    = 1 + 4 * clamp(
        0.30 * pd_rank + 0.25 * vol_vol
        + 0.25 * c.get("complex_product_ratio", 0.0) + 0.20 * (1 - gap_short), 0, 1)

    confidence = "Alta" if tx >= 20 else "Media" if tx >= 8 else "Baja"

    scores = {
        "price_sensitivity_proxy":  round(price_sens, 2),
        "relationship_depth_score": round(relationship, 2),
        "sophistication_score":     round(sophistication, 2),
        "urgency_proxy_score":      round(urgency, 2),
        "negotiation_proxy_score":  round(negotiation, 2),
        "risk_appetite_proxy":      round(risk, 2),
        "data_confidence":          confidence,
    }
    scores["client_segment"] = _segment(c, scores, tx)
    return scores


def _segment(c, scores: dict, tx: int) -> str:
    if tx < 5:
        return "Low-Data Client"
    price, rel = scores["price_sensitivity_proxy"], scores["relationship_depth_score"]
    soph,  urg = scores["sophistication_score"],    scores["urgency_proxy_score"]
    neg,   rsk = scores["negotiation_proxy_score"], scores["risk_appetite_proxy"]
    cr  = c.get("complex_product_ratio", 0.0)
    vv  = c.get("volume_volatility", 0.0)

    if soph >= 3.8 and cr >= 0.25:
        return "Sophisticated Hedger"
    if vv >= 0.7 and rsk >= 3.5:
        return "Opportunistic / Variable Client"
    if price >= 3.8 and urg >= 3.3 and neg >= 3.3:
        return "Price-Sensitive Frequent Operator"
    if c.get("volume_tier") == "Estratégico":
        return "High-Volume Strategic Client"
    if rel >= 3.6:
        return "Relationship-Driven Corporate"
    if tx < 12 and c["avg_volume_usd"] < 250_000:
        return "Occasional SME"
    return max({"Price-Sensitive Frequent Operator": price,
                "Relationship-Driven Corporate": rel,
                "Sophisticated Hedger": soph}, key=lambda k: {"Price-Sensitive Frequent Operator": price,
                "Relationship-Driven Corporate": rel,
                "Sophisticated Hedger": soph}[k])


def _pct(series: pd.Series, value) -> float:
    s = series.dropna()
    return 0.5 if len(s) <= 1 else float((s < value).mean())


def clamp(v, lo, hi):
    return max(lo, min(hi, v))

