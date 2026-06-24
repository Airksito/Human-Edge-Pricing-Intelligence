"""services/ml.py — RandomForest benchmark de spread. Migrado de src/ml_model.py."""

from __future__ import annotations
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from kyo import settings as config

DISCLAIMER = "Predice benchmarks históricos de spread, no aceptación real (rechazados no disponibles)."

RECENT_MONTH_WEIGHT = 3.0

CAT_FEATURES = ["producto", "moneda", "tipo_ope", "canal", "trader"]
NUM_FEATURES = [
    "volumen_usd", "log_volumen_usd", "usd_pen", "div_usd",
    "month", "day_of_week", "is_month_end", "is_complex_product",
    "total_transactions", "avg_spread", "avg_volume_usd", "product_diversity",
    "relationship_depth_score", "sophistication_score", "negotiation_proxy_score",
    "urgency_proxy_score", "price_sensitivity_proxy",
    "rolling_avg_spread_by_client", "rolling_avg_volume_by_client",
    "client_transaction_count_so_far", "days_since_previous_transaction_by_client",
]


def train_spread_benchmark_model(tx_features: pd.DataFrame, profiles: pd.DataFrame) -> dict:
    profile_cols = [c for c in [
        "cu", "total_transactions", "avg_spread", "avg_volume_usd", "product_diversity",
        "relationship_depth_score", "sophistication_score", "negotiation_proxy_score",
        "urgency_proxy_score", "price_sensitivity_proxy",
    ] if c in profiles.columns]
    df = tx_features.merge(profiles[profile_cols], on="cu", how="left")

    for col in CAT_FEATURES:
        df[col] = df.get(col, "N/A").fillna("N/A").astype(str)
    for col in NUM_FEATURES:
        if col not in df.columns:
            df[col] = 0.0
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df[df["spread"].notna()].copy()
    n_rows, n_clients = len(df), df["cu"].nunique() if "cu" in df.columns else 0
    n_products = df["producto"].nunique() if "producto" in df.columns else 0
    portfolio_median = float(df["spread"].median()) if n_rows else 0.0

    sufficient = n_rows >= config.ML_MIN_ROWS and n_clients >= config.ML_MIN_CLIENTS and n_products >= config.ML_MIN_PRODUCTS
    if not sufficient:
        return {
            "trained": False, "model": None, "model_type": "Fallback (reglas)",
            "message": "Datos insuficientes para entrenar el modelo. Usando fallback.",
            "n_rows": n_rows, "n_clients": n_clients, "n_products": n_products,
            "portfolio_median_spread": portfolio_median,
            "client_median_lookup": _median_lookup(df),
            "features_used": CAT_FEATURES + NUM_FEATURES,
            "diagnostics": {}, "disclaimer": DISCLAIMER,
        }

    X = df[CAT_FEATURES + NUM_FEATURES]
    y = df["spread"].astype(float)
    weights = _time_weights(df)

    validation = "out-of-time (último 20%)"
    if "fecha_laboral" in df.columns and df["fecha_laboral"].notna().sum() >= config.ML_MIN_ROWS:
        order = df["fecha_laboral"].sort_values().index
        cut   = int(len(order) * 0.8)
        train_idx, test_idx = order[:cut], order[cut:]
        X_train, X_test = X.loc[train_idx], X.loc[test_idx]
        y_train, y_test = y.loc[train_idx], y.loc[test_idx]
        w_train = weights.loc[train_idx]
    else:
        validation = "aleatoria"
        X_train, X_test, y_train, y_test, w_train, _ = train_test_split(
            X, y, weights, test_size=0.2, random_state=42
        )

    pipe = _make_pipeline()
    pipe.fit(X_train, y_train, model__sample_weight=w_train)
    preds = pipe.predict(X_test)
    mae, r2_ = float(mean_absolute_error(y_test, preds)), float(r2_score(y_test, preds))

    diagnostics = {
        "Modelo": "RandomForestRegressor", "Estado": "Entrenado",
        "Validación": validation, "Filas entrenamiento": len(X_train),
        "MAE": round(mae, 3), "R²": round(r2_, 3),
        "Clientes": n_clients, "Productos": n_products,
        "Peso ultimos 3M": RECENT_MONTH_WEIGHT,
    }
    return {
        "trained": True, "model": pipe, "model_type": "RandomForestRegressor",
        "message": "Modelo entrenado correctamente.",
        "n_rows": n_rows, "n_clients": n_clients, "n_products": n_products,
        "train_rows": len(X_train), "test_rows": len(X_test),
        "validation": validation, "mae": mae, "r2": r2_,
        "recent_weight": RECENT_MONTH_WEIGHT,
        "portfolio_median_spread": portfolio_median,
        "client_median_lookup": _median_lookup(df),
        "features_used": CAT_FEATURES + NUM_FEATURES,
        "diagnostics": diagnostics, "disclaimer": DISCLAIMER,
    }


def predict_spread(model_results: dict, offer: dict) -> float:
    pm = model_results.get("portfolio_median_spread", 0.0)
    cu = offer.get("cu")
    cm = model_results.get("client_median_lookup", {}).get(cu)

    if not model_results.get("trained"):
        return float(cm if cm is not None else pm)
    try:
        row = {c: str(offer.get(c, "N/A") or "N/A") for c in CAT_FEATURES}
        row.update({c: float(offer.get(c, 0.0) or 0.0) for c in NUM_FEATURES})
        pred = float(model_results["model"].predict(pd.DataFrame([row]))[0])
        if not np.isfinite(pred) or pred <= 0:
            raise ValueError("invalid")
        r2_ = model_results.get("r2")
        anchor = float(cm if cm is not None else pm)
        if r2_ is not None and anchor > 0:
            w = 1.0 if r2_ >= 0.5 else 0.75 if r2_ >= 0.2 else 0.5 if r2_ >= 0.0 else 0.35
            pred = w * pred + (1.0 - w) * anchor
        return pred
    except Exception:
        return float(cm if cm is not None else pm)


def _make_pipeline():
    cat = Pipeline([("imp", SimpleImputer(strategy="most_frequent")), ("ohe", OneHotEncoder(handle_unknown="ignore"))])
    num = Pipeline([("imp", SimpleImputer(strategy="median"))])
    pre = ColumnTransformer([("cat", cat, CAT_FEATURES), ("num", num, NUM_FEATURES)])
    return Pipeline([("pre", pre), ("model", RandomForestRegressor(
        n_estimators=100, max_depth=12, min_samples_leaf=2,
        max_features=0.8, random_state=42, n_jobs=1))])


def _time_weights(df: pd.DataFrame) -> pd.Series:
    """Give the last three months more influence without discarding history."""
    weights = pd.Series(1.0, index=df.index)
    if "fecha_laboral" not in df.columns:
        return weights
    dates = pd.to_datetime(df["fecha_laboral"], errors="coerce")
    if dates.notna().sum() == 0:
        return weights
    cutoff = dates.max() - pd.DateOffset(months=3)
    weights.loc[dates >= cutoff] = RECENT_MONTH_WEIGHT
    return weights


def _median_lookup(df: pd.DataFrame) -> dict:
    if "cu" not in df.columns or len(df) == 0:
        return {}
    return df.groupby("cu")["spread"].median().to_dict()

