"""Transaction-level and client-level feature engineering for KYO."""

import numpy as np
import pandas as pd

# Products considered "complex" / hedge-like for sophistication scoring.
COMPLEX_PRODUCTS = ["forward", "swap", "opcion", "option", "ndf", "cobertura", "hedge"]


def _is_complex_product(name) -> bool:
    if name is None:
        return False
    low = str(name).lower()
    return any(tok in low for tok in COMPLEX_PRODUCTS)


def _grouped_mode(df: pd.DataFrame, col: str) -> pd.Series:
    """Most-frequent value per cu, tie-broken by the smallest value — matches
    pandas Series.mode().iloc[0]. Vectorized (one grouped count) instead of a
    per-client .mode() call, which was very slow on Arrow-backed string columns."""
    sub = df[["cu", col]].dropna(subset=[col])
    if len(sub) == 0:
        return pd.Series(dtype="object")
    cnt = sub.groupby(["cu", col], sort=False).size().reset_index(name="_n")
    cnt = cnt.sort_values(["_n", col], ascending=[False, True])
    return cnt.drop_duplicates("cu", keep="first").set_index("cu")[col]


def build_transaction_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add transaction-level features. Robust to missing optional columns."""
    df = df.copy()

    # Ensure optional columns exist so downstream code is safe.
    for col in [
        "moneda", "tipo_ope", "canal", "trader",
        "usd_pen", "div_usd", "usd_pentr", "div_usdtr", "volumen_usd",
    ]:
        if col not in df.columns:
            df[col] = np.nan

    df["volumen_usd"] = pd.to_numeric(df["volumen_usd"], errors="coerce")
    df["log_volumen_usd"] = np.log1p(df["volumen_usd"].fillna(0).clip(lower=0))

    # Date-derived features.
    if "fecha_laboral" in df.columns:
        fecha = pd.to_datetime(df["fecha_laboral"], errors="coerce")
    else:
        fecha = pd.Series(pd.NaT, index=df.index)
    df["fecha_laboral"] = fecha
    df["month"] = fecha.dt.month.fillna(0).astype(int)
    df["day_of_week"] = fecha.dt.dayofweek.fillna(0).astype(int)
    df["is_month_end"] = fecha.dt.is_month_end.fillna(False).astype(int)

    df["is_complex_product"] = df["producto"].apply(_is_complex_product).astype(int)

    # Per-client rolling / sequential features.
    df = df.sort_values(["cu", "fecha_laboral"], na_position="last").reset_index(drop=True)

    df["days_since_previous_transaction_by_client"] = (
        df.groupby("cu")["fecha_laboral"].diff().dt.days
    )
    # Strictly causal (shifted) so the current row's own spread/volume never
    # leaks into its features — otherwise training metrics look better than
    # the model really is.
    df["rolling_avg_spread_by_client"] = (
        df.groupby("cu")["spread"].transform(lambda s: s.expanding().mean().shift(1))
    )
    df["rolling_avg_volume_by_client"] = (
        df.groupby("cu")["volumen_usd"].transform(lambda s: s.expanding().mean().shift(1))
    )
    df["client_transaction_count_so_far"] = df.groupby("cu").cumcount() + 1

    return df


def build_client_features(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate transaction features into one row per client (cu).

    Vectorized (a handful of grouped passes) rather than a per-client Python
    loop — the loop was the slowest non-ML step of the upload on books with
    thousands of clients (one .mode()/.agg() per client over Arrow strings)."""
    if len(df) == 0:
        return pd.DataFrame()

    df = df.copy()
    if "volumen_usd" not in df.columns:
        df["volumen_usd"] = np.nan
    df["volumen_usd"] = pd.to_numeric(df["volumen_usd"], errors="coerce")
    if "fecha_laboral" in df.columns:
        df["fecha_laboral"] = pd.to_datetime(df["fecha_laboral"], errors="coerce")
    else:
        df["fecha_laboral"] = pd.NaT
    df["is_complex_product"] = df["producto"].apply(_is_complex_product).astype(int)

    g = df.groupby("cu", sort=True)
    idx = g.size().index

    total_tx = g.size()
    vol_sum = g["volumen_usd"].sum()
    vol_mean = g["volumen_usd"].mean()
    vol_count = g["volumen_usd"].count()
    vol_std = g["volumen_usd"].std(ddof=0)
    date_count = g["fecha_laboral"].count()
    first = g["fecha_laboral"].min()
    last = g["fecha_laboral"].max()

    # Span / gap / frequency, computed only where there are ≥2 dated ops (else
    # active_days=0, avg_gap=NaN, freq_score=total_tx) — matching the old loop.
    span_days = (last - first).dt.days
    active_days = span_days.where(date_count >= 2, 0).clip(lower=0).fillna(0).astype(int)
    avg_gap = (active_days / (total_tx - 1).clip(lower=1)).where(date_count >= 2, np.nan)
    freq_score = pd.Series(
        np.where(active_days > 0, total_tx / (active_days / 30.0), total_tx.astype(float)), index=idx)
    vol_vol = pd.Series(
        np.where((vol_count > 1) & (vol_mean > 0), vol_std / vol_mean.replace(0, np.nan), 0.0),
        index=idx).fillna(0.0)

    def _mode_col(col):
        if col not in df.columns:
            return pd.Series([None] * len(idx), index=idx)
        return _grouped_mode(df, col).reindex(idx)

    def _div(col):
        return g[col].nunique() if col in df.columns else pd.Series(1, index=idx)

    clients = pd.DataFrame({
        "cu": idx,
        "nombre_cliente": _mode_col("nombre_cliente").values,
        "main_producto": _mode_col("producto").values,
        "main_moneda": _mode_col("moneda").values,
        "main_tipo_ope": _mode_col("tipo_ope").values,
        "main_canal": _mode_col("canal").values,
        "main_trader": _mode_col("trader").values,
        "total_transactions": total_tx.values,
        "total_volume_usd": vol_sum.fillna(0.0).astype(float).values,
        "avg_volume_usd": vol_mean.fillna(0.0).astype(float).values,
        "median_volume_usd": g["volumen_usd"].median().fillna(0.0).astype(float).values,
        "max_volume_usd": g["volumen_usd"].max().fillna(0.0).astype(float).values,
        "avg_spread": g["spread"].mean().fillna(0.0).astype(float).values,
        "median_spread": g["spread"].median().fillna(0.0).astype(float).values,
        "min_spread": g["spread"].min().fillna(0.0).astype(float).values,
        "max_spread": g["spread"].max().fillna(0.0).astype(float).values,
        "spread_std": g["spread"].std(ddof=0).fillna(0.0).astype(float).values,
        "product_diversity": _div("producto").astype(int).values,
        "currency_diversity": _div("moneda").astype(int).values,
        "channel_diversity": _div("canal").astype(int).values,
        "trader_diversity": _div("trader").astype(int).values,
        "first_transaction_date": first.values,
        "last_transaction_date": last.values,
        "active_days": active_days.values,
        "avg_days_between_transactions": avg_gap.values,
        "transaction_frequency_score": freq_score.values,
        "complex_product_ratio": g["is_complex_product"].mean().astype(float).values,
        "volume_volatility": vol_vol.values,
    })

    # Volume tier (quartile-based, robust to small samples).
    if len(clients) >= 4:
        clients["volume_tier"] = pd.qcut(
            clients["total_volume_usd"].rank(method="first"),
            q=4,
            labels=["Bajo", "Medio", "Alto", "Estratégico"],
        ).astype(str)
    else:
        clients["volume_tier"] = "Medio"

    return clients
