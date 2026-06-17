"""Spread benchmark model for KYO.

IMPORTANT: This model predicts a HISTORICAL SPREAD BENCHMARK, not true client
acceptance. Rejected quotes are not present in the data, so real acceptance
cannot be learned. The output is a decision-support reference point.
"""

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

DISCLAIMER = (
    "This model predicts historical spread benchmarks, not true client "
    "acceptance, because rejected quotes are not available."
)

CATEGORICAL_FEATURES = ["producto", "moneda", "tipo_ope", "canal", "trader"]
NUMERIC_FEATURES = [
    "volumen_usd", "log_volumen_usd", "usd_pen", "div_usd",
    "month", "day_of_week", "is_month_end", "is_complex_product",
    "total_transactions", "avg_spread",
    "avg_volume_usd", "product_diversity", "relationship_depth_score",
    "sophistication_score", "negotiation_proxy_score", "urgency_proxy_score",
    "price_sensitivity_proxy",
    # Causal per-client history at the time of each transaction (shifted —
    # the row's own spread never leaks into its features).
    "rolling_avg_spread_by_client", "rolling_avg_volume_by_client",
    "client_transaction_count_so_far", "days_since_previous_transaction_by_client",
]

MIN_ROWS = 50
MIN_CLIENTS = 5
MIN_PRODUCTS = 3


def _build_training_frame(transaction_features_df, client_profiles_df):
    """Merge transaction features with client profile scores."""
    profile_cols = [
        "cu", "total_transactions", "avg_spread", "avg_volume_usd",
        "product_diversity", "relationship_depth_score", "sophistication_score",
        "negotiation_proxy_score", "urgency_proxy_score", "price_sensitivity_proxy",
    ]
    available = [c for c in profile_cols if c in client_profiles_df.columns]
    merged = transaction_features_df.merge(
        client_profiles_df[available], on="cu", how="left"
    )
    return merged


def _make_pipeline():
    cat = Pipeline([
        ("impute", SimpleImputer(strategy="most_frequent")),
        ("ohe", OneHotEncoder(handle_unknown="ignore")),
    ])
    num = Pipeline([("impute", SimpleImputer(strategy="median"))])
    pre = ColumnTransformer([
        ("cat", cat, CATEGORICAL_FEATURES),
        ("num", num, NUMERIC_FEATURES),
    ])
    model = RandomForestRegressor(
        n_estimators=100, max_depth=12, min_samples_leaf=2,
        max_features=0.8, random_state=42, n_jobs=1,
    )
    return Pipeline([("pre", pre), ("model", model)])


def train_spread_benchmark_model(transaction_features_df, client_profiles_df):
    """Train the RandomForest spread benchmark model.

    Returns a results dict. If data is insufficient, returns a fallback
    descriptor instead of a trained model.
    """
    df = _build_training_frame(transaction_features_df, client_profiles_df)

    # Ensure all expected feature columns exist.
    for col in CATEGORICAL_FEATURES:
        if col not in df.columns:
            df[col] = "N/A"
        df[col] = df[col].fillna("N/A").astype(str)
    for col in NUMERIC_FEATURES:
        if col not in df.columns:
            df[col] = 0.0
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df[df["spread"].notna()].copy()

    n_rows = len(df)
    n_clients = df["cu"].nunique() if "cu" in df.columns else 0
    n_products = df["producto"].nunique() if "producto" in df.columns else 0

    sufficient = (
        n_rows >= MIN_ROWS and n_clients >= MIN_CLIENTS and n_products >= MIN_PRODUCTS
    )

    portfolio_median = float(df["spread"].median()) if n_rows else 0.0

    if not sufficient:
        return {
            "trained": False,
            "model": None,
            "model_type": "Rule-based fallback",
            "message": (
                "Not enough data to train a reliable spread benchmark. "
                "Using rule-based fallback."
            ),
            "n_rows": n_rows,
            "n_clients": n_clients,
            "n_products": n_products,
            "portfolio_median_spread": portfolio_median,
            "client_median_lookup": _median_lookup(df),
            "features_used": CATEGORICAL_FEATURES + NUMERIC_FEATURES,
            "disclaimer": DISCLAIMER,
        }

    X = df[CATEGORICAL_FEATURES + NUMERIC_FEATURES]
    y = df["spread"].astype(float)

    # Out-of-time validation when dates exist: train on the past, test on the
    # most recent 20%. A random split mixes future into training and reports
    # optimistic metrics for time-ordered desk data.
    validation = "out-of-time (último 20%)"
    if "fecha_laboral" in df.columns and df["fecha_laboral"].notna().sum() >= MIN_ROWS:
        order = df["fecha_laboral"].sort_values(kind="stable").index
        cut = int(len(order) * 0.8)
        train_idx, test_idx = order[:cut], order[cut:]
        X_train, X_test = X.loc[train_idx], X.loc[test_idx]
        y_train, y_test = y.loc[train_idx], y.loc[test_idx]
    else:
        validation = "aleatoria (sin fechas)"
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42
        )

    pipe = _make_pipeline()
    pipe.fit(X_train, y_train)

    preds = pipe.predict(X_test)
    mae = float(mean_absolute_error(y_test, preds))
    r2 = float(r2_score(y_test, preds))

    return {
        "trained": True,
        "model": pipe,
        "model_type": "RandomForestRegressor",
        "message": "Modelo de benchmark de spread entrenado correctamente.",
        "n_rows": n_rows,
        "n_clients": n_clients,
        "n_products": n_products,
        "train_rows": len(X_train),
        "test_rows": len(X_test),
        "validation": validation,
        "mae": mae,
        "r2": r2,
        "portfolio_median_spread": portfolio_median,
        "client_median_lookup": _median_lookup(df),
        "features_used": CATEGORICAL_FEATURES + NUMERIC_FEATURES,
        "disclaimer": DISCLAIMER,
    }


def _median_lookup(df):
    if "cu" not in df.columns or len(df) == 0:
        return {}
    return df.groupby("cu")["spread"].median().to_dict()


def predict_spread_benchmark(model_results, offer_features: dict) -> float:
    """Predict a spread benchmark for a single offer.

    Falls back to client median / portfolio median when the model is not
    trained or prediction fails.
    """
    portfolio_median = model_results.get("portfolio_median_spread", 0.0)
    client_median = None
    cu = offer_features.get("cu")
    if cu is not None:
        client_median = model_results.get("client_median_lookup", {}).get(cu)

    if not model_results.get("trained"):
        return float(client_median if client_median is not None else portfolio_median)

    try:
        row = {}
        for col in CATEGORICAL_FEATURES:
            row[col] = str(offer_features.get(col, "N/A") or "N/A")
        for col in NUMERIC_FEATURES:
            row[col] = float(offer_features.get(col, 0.0) or 0.0)
        X = pd.DataFrame([row])
        pred = float(model_results["model"].predict(X)[0])
        if not np.isfinite(pred) or pred <= 0:
            raise ValueError("invalid prediction")
        # Shrink toward the client/portfolio median when out-of-time R² is weak:
        # with thin history the model memorizes more than it generalizes, so the
        # benchmark should lean on the robust median until real data accumulates.
        r2 = model_results.get("r2")
        anchor = float(client_median if client_median is not None else portfolio_median)
        if r2 is not None and anchor > 0:
            weight = 1.0 if r2 >= 0.5 else 0.75 if r2 >= 0.2 else 0.5 if r2 >= 0.0 else 0.35
            pred = weight * pred + (1.0 - weight) * anchor
        return pred
    except Exception:
        return float(client_median if client_median is not None else portfolio_median)


def get_model_diagnostics(model_results: dict) -> dict:
    """Return a clean diagnostics dict for the UI."""
    return {
        "Modelo": model_results.get("model_type", "—"),
        "Estado": "Entrenado" if model_results.get("trained") else "Fallback (reglas)",
        "Validación": model_results.get("validation", "—"),
        "Filas de entrenamiento": model_results.get("train_rows", "—"),
        "Filas de prueba": model_results.get("test_rows", "—"),
        "MAE": round(model_results["mae"], 3) if model_results.get("mae") is not None else "—",
        "R2": round(model_results["r2"], 3) if model_results.get("r2") is not None else "—",
        "Features usadas": len(model_results.get("features_used", [])),
        "Clientes": model_results.get("n_clients", "—"),
        "Productos": model_results.get("n_products", "—"),
        "disclaimer": model_results.get("disclaimer", DISCLAIMER),
        "sufficient": model_results.get("trained", False),
    }
