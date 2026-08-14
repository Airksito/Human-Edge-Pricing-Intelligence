"""Featured clients engine — "¿quién cotiza hoy?".

Two-model ensemble per the product spec:

  1. LogisticRegression  — calibrated daily probability P(el cliente opera hoy).
  2. GradientBoostingClassifier — re-trained incrementally (warm-started with
     more estimators on every retrain) so it keeps learning as new operations
     and simulator feedback land in the book.

Training set: one row per (client, business day) over the operations history,
with strictly causal features (everything is computed as-of that morning).
Negative days are downsampled 3:1 so the classes stay balanced.

The daily prediction also derives, per client:
  - expected direction (Compra/Venta) from recent flow
  - expected product and approximate amount (median recent ticket)
  - habitual operating-hour histogram + most likely hour today

Results are cached per calendar date (memory + disk) so opening the app twice
the same day never retrains or re-scores.
"""

from __future__ import annotations

import hashlib
import json
import os
import pickle
import sys
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from kyo import settings

FEATURES = [
    "days_since_last", "ops_7d", "ops_30d", "ops_90d", "dow_rate",
    "month_end", "avg_gap_days", "ops_so_far", "log_avg_volume",
    "cadence_due", "dom_rate", "wom_dow_rate",
]
FEATURE_SCHEMA = tuple(FEATURES)
CACHE_SCHEMA_VERSION = 2  # v2 incorpora canal dominante en cada fila proyectada

MIN_ROWS = 120          # minimum training rows for a real model
NEG_RATIO = 2           # negatives sampled per positive
MAX_TRAIN_ROWS = 8000   # cap so huge books don't make background training crawl
GB_BASE_ESTIMATORS = 40
GB_STEP = 12            # extra trees added on each incremental retrain

MODEL_DIR = str(settings.DATA_DIR)
MODEL_PATH = str(settings.FEATURED_MODEL_PATH)
CACHE_PATH = str(settings.FEATURED_CACHE_PATH)


# ---------------------------------------------------------------------------
# Dataset construction


def _client_frames(clean: pd.DataFrame) -> dict[str, pd.DataFrame]:
    df = clean.copy()
    df["fecha_laboral"] = pd.to_datetime(df.get("fecha_laboral"), errors="coerce")
    df = df[df["fecha_laboral"].notna()]
    if "volumen_usd" not in df.columns:
        df["volumen_usd"] = np.nan
    df["volumen_usd"] = pd.to_numeric(df["volumen_usd"], errors="coerce")
    return {str(cu): g.sort_values("fecha_laboral") for cu, g in df.groupby("cu")}


def _week_of_month(day: date) -> int:
    return min(5, ((day.day - 1) // 7) + 1)


def _cadence_due(days_since: int, avg_gap: float) -> float:
    """How close today is to the client's usual cadence multiple.

    Peaks near 1.0 when days_since_last aligns with avg_gap_days, 2x avg_gap,
    3x avg_gap, etc. That catches weekly/biweekly/monthly patterns without
    hard-coding a weekday.
    """
    avg_gap = max(float(avg_gap or 1.0), 1.0)
    if days_since <= 0:
        return 0.0
    multiple = max(1, int(round(days_since / avg_gap)))
    target = multiple * avg_gap
    tolerance = max(2.0, avg_gap * 0.18)
    aligned = float(np.exp(-((days_since - target) / tolerance) ** 2))
    maturity = min(1.0, days_since / avg_gap)
    return max(0.0, min(1.0, aligned * maturity))


def _calendar_pattern_rates(op_days: np.ndarray, day: date) -> tuple[float, float]:
    if len(op_days) == 0:
        return 0.0, 0.0
    dom = day.day
    wom = _week_of_month(day)
    dow = day.weekday()
    dom_hits = sum(1 for d in op_days if abs(d.day - dom) <= 2)
    wom_dow_hits = sum(1 for d in op_days if _week_of_month(d) == wom and d.weekday() == dow)
    n = float(len(op_days))
    return float(dom_hits / n), float(wom_dow_hits / n)


def _features_asof(op_days: np.ndarray, day: date, dow_rates: np.ndarray,
                   avg_volume: float) -> dict | None:
    """Causal features for one client on one morning. op_days: sorted array of
    distinct operation dates (datetime.date) strictly BEFORE `day`."""
    if len(op_days) == 0:
        return None
    last = op_days[-1]
    days_since = (day - last).days
    d7 = day - timedelta(days=7)
    d30 = day - timedelta(days=30)
    d90 = day - timedelta(days=90)
    ops_7 = int(np.sum(op_days >= d7))
    ops_30 = int(np.sum(op_days >= d30))
    ops_90 = int(np.sum(op_days >= d90))
    gaps = np.diff([d.toordinal() for d in op_days]) if len(op_days) >= 2 else np.array([30.0])
    avg_gap = float(min(np.mean(gaps), 90.0))
    dom_rate, wom_dow_rate = _calendar_pattern_rates(op_days, day)
    return {
        "days_since_last": min(days_since, 180),
        "ops_7d": ops_7,
        "ops_30d": ops_30,
        "ops_90d": ops_90,
        "dow_rate": float(dow_rates[day.weekday()]) if day.weekday() < 5 else 0.0,
        "month_end": 1.0 if day.day >= 25 else 0.0,
        "avg_gap_days": avg_gap,
        "ops_so_far": float(min(len(op_days), 500)),
        "log_avg_volume": float(np.log1p(max(avg_volume, 0.0))),
        "cadence_due": _cadence_due(days_since, avg_gap),
        "dom_rate": dom_rate,
        "wom_dow_rate": wom_dow_rate,
    }


def build_training_set(clean: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    """One row per (client, business day): label=1 if the client operated."""
    rng = np.random.default_rng(seed)
    rows: list[dict] = []
    for cu, g in _client_frames(clean).items():
        days = sorted({d.date() for d in g["fecha_laboral"]})
        if len(days) < 3:
            continue
        day_set = set(days)
        dows = np.array([d.weekday() for d in days])
        dow_rates = np.array([(dows == k).mean() for k in range(7)])
        avg_volume = float(g["volumen_usd"].dropna().mean() or 0.0)

        all_days = pd.bdate_range(days[0], days[-1]).date
        negatives = [d for d in all_days if d not in day_set]
        n_neg = min(len(negatives), len(days) * NEG_RATIO)
        if n_neg and len(negatives):
            negatives = list(rng.choice(np.array(negatives), size=n_neg, replace=False))
        else:
            negatives = []

        op_arr = np.array(days)
        for day, label in [(d, 1) for d in days[1:]] + [(d, 0) for d in negatives]:
            past = op_arr[op_arr < day]
            feats = _features_asof(past, day, dow_rates, avg_volume)
            if feats is None:
                continue
            feats["label"] = label
            feats["cu"] = cu
            rows.append(feats)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Model lifecycle (train → persist → incremental retrain)


def _load_persisted_model() -> dict | None:
    try:
        with open(MODEL_PATH, "rb") as fh:
            return pickle.load(fh)
    except Exception:
        return None


def _persist_model(state: dict) -> None:
    try:
        os.makedirs(MODEL_DIR, exist_ok=True)
        with open(MODEL_PATH, "wb") as fh:
            pickle.dump(state, fh)
    except Exception as exc:  # persistence is best-effort
        sys.stderr.write(f"[featured] could not persist model: {exc!r}\n")


def _feature_schema_matches(state: dict | None) -> bool:
    return bool(state and tuple(state.get("features") or ()) == FEATURE_SCHEMA)


def train_featured_models(clean: pd.DataFrame, incremental: bool = True, persist: bool = True) -> dict:
    """Train (or incrementally retrain) the LogReg + GradientBoosting ensemble."""
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    ds = build_training_set(clean)
    if len(ds) < MIN_ROWS or ds["label"].nunique() < 2:
        return {"trained": False, "message": f"Historial insuficiente para el modelo featured ({len(ds)} filas)."}

    # Cap training size on large books — keeps background training snappy while
    # preserving class balance (stratified down-sample). Use the native
    # GroupBy.sample (not .apply): in pandas 3.0 .apply drops the grouping
    # column ("label"), which broke training on books over MAX_TRAIN_ROWS.
    if len(ds) > MAX_TRAIN_ROWS:
        frac = MAX_TRAIN_ROWS / len(ds)
        ds = ds.groupby("label", group_keys=False, sort=False).sample(frac=frac, random_state=42)

    X = ds[FEATURES].astype(float).values
    y = ds["label"].astype(int).values

    logreg = Pipeline([
        ("scale", StandardScaler()),
        ("clf", LogisticRegression(max_iter=400, C=1.0, class_weight="balanced")),
    ])
    logreg.fit(X, y)

    prev = _load_persisted_model() if incremental else None
    if prev and not _feature_schema_matches(prev):
        prev = None
    n_estimators = GB_BASE_ESTIMATORS
    gb = GradientBoostingClassifier(
        n_estimators=n_estimators, max_depth=3, learning_rate=0.08,
        subsample=0.9, random_state=42, warm_start=True,
    )
    if prev and prev.get("gb") is not None:
        # Incremental learning: reuse the previous booster and grow it with
        # extra stages on the fresh dataset (warm_start).
        try:
            gb = prev["gb"]
            gb.set_params(warm_start=True, n_estimators=gb.n_estimators + GB_STEP)
            n_estimators = gb.n_estimators
        except Exception:
            pass
    gb.fit(X, y)

    state = {
        "trained": True,
        "logreg": logreg,
        "gb": gb,
        "trainedAt": datetime.now().isoformat(timespec="seconds"),
        "rows": int(len(ds)),
        "estimators": int(n_estimators),
        "features": list(FEATURE_SCHEMA),
        "message": f"Ensemble LogReg + GradientBoosting ({n_estimators} árboles) entrenado con {len(ds)} días-cliente.",
    }
    if persist:
        _persist_model(state)
    return state


def _ensemble_prob(state: dict, feats: dict) -> float:
    if not _feature_schema_matches(state):
        return _heuristic_prob(feats)
    x = np.array([[feats[f] for f in FEATURES]], dtype=float)
    p_lr = float(state["logreg"].predict_proba(x)[0][1])
    p_gb = float(state["gb"].predict_proba(x)[0][1])
    return 0.5 * p_lr + 0.5 * p_gb


def _heuristic_prob(feats: dict) -> float:
    """Traceable fallback when the book is too thin to train: frequency-based."""
    monthly_rate = min(feats["ops_30d"] / 22.0, 1.0)
    recency = np.exp(-feats["days_since_last"] / max(feats["avg_gap_days"], 1.0) * 0.7)
    cadence = float(feats.get("cadence_due", 0.0))
    dom = float(feats.get("dom_rate", 0.0))
    base = 0.42 * monthly_rate + 0.30 * recency * feats["dow_rate"] * 5
    concentrated = 0.20 * cadence + 0.08 * min(dom * 3.0, 1.0)
    return float(max(0.02, min(0.96, base + concentrated)))


WEEKDAY_NAMES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _cadence_label(avg_gap: float | None, ops_so_far: float | int | None = None) -> str:
    if not avg_gap or avg_gap <= 0 or (ops_so_far is not None and ops_so_far < 3):
        return "esporádico"
    if avg_gap <= 9:
        return "semanal"
    if avg_gap <= 20:
        return "quincenal"
    if avg_gap <= 45:
        return "mensual"
    if avg_gap <= 75:
        return "bimensual"
    return "esporádico"


def build_insight(feats: dict | None, dow_rates: np.ndarray, day: date) -> dict:
    """Frase explicable + señal a partir de las features causales del cliente.

    No inventa nada: todo sale de la frecuencia por día de la semana, la
    recurrencia mensual, la cadencia habitual (avg_gap_days) y la recencia ya
    calculadas. Devuelve {insight, signal: fuerte|media|debil, dowDominant}."""
    if not feats or feats.get("ops_so_far", 0) < 3:
        return {"insight": "Insuficiente historial", "signal": "debil", "dowDominant": None, "cadenceLabel": "esporádico"}

    weekday_rates = np.asarray(dow_rates)[:5] if dow_rates is not None else np.array([])
    dom_idx = int(np.argmax(weekday_rates)) if weekday_rates.size else None
    dom_rate = float(weekday_rates[dom_idx]) if dom_idx is not None else 0.0
    dow_dom = WEEKDAY_NAMES[dom_idx] if (dom_idx is not None and dom_rate > 0) else None

    days_since = feats.get("days_since_last", 999)
    avg_gap = max(feats.get("avg_gap_days", 30.0), 1.0)
    ops_30 = feats.get("ops_30d", 0)
    today_dow_rate = feats.get("dow_rate", 0.0)
    cadence_label = _cadence_label(avg_gap, feats.get("ops_so_far", 0))

    reasons: list[str] = []
    signal = "media"

    # Día de la semana dominante (y si coincide con la fecha evaluada, señal fuerte).
    if dow_dom and today_dow_rate >= 0.30 and day.weekday() == dom_idx:
        reasons.append(f"opera frecuentemente los {dow_dom}")
        signal = "fuerte"
    elif dow_dom and dom_rate >= 0.30:
        reasons.append(f"patrón histórico hacia los {dow_dom}")

    # Recurrencia mensual / semanal.
    if ops_30 >= 4:
        reasons.append("alta recurrencia mensual")
        signal = "fuerte"
    elif ops_30 >= 2:
        reasons.append("recurrencia semanal estable")

    if feats.get("cadence_due", 0.0) >= 0.72 and cadence_label != "esporádico":
        reasons.append(f"cadencia {cadence_label} en punto")
        signal = "fuerte"
    elif feats.get("dom_rate", 0.0) >= 0.25:
        reasons.append("patrón por día del mes")

    # Recencia respecto a la cadencia habitual.
    if days_since <= avg_gap * 0.8:
        reasons.append("actividad reciente alta")
    elif avg_gap * 2 <= days_since <= 90:
        reasons.append(f"no opera hace {int(days_since)} días pero tiene recurrencia histórica")

    if feats.get("month_end"):
        reasons.append("suele operar a fin de mes")

    if not reasons:
        return {"insight": "Sin patrón claro", "signal": "debil", "dowDominant": dow_dom, "cadenceLabel": cadence_label}

    head = reasons[0][0].upper() + reasons[0][1:]
    text = head + (" · " + ", ".join(reasons[1:]) if len(reasons) > 1 else "")
    return {"insight": text + ".", "signal": signal, "dowDominant": dow_dom, "cadenceLabel": cadence_label}


# ---------------------------------------------------------------------------
# Daily prediction payload


def _hour_histogram(g: pd.DataFrame) -> tuple[list[int], int | None]:
    hours = g["fecha_laboral"].dt.hour.dropna()
    hist = [0] * 24
    informative = False
    for h in hours:
        hist[int(h)] += 1
        if int(h) != 0:
            informative = True
    if not informative:  # dates without time → no hour signal
        return [0] * 24, None
    peak = int(np.argmax(hist))
    return hist, peak


def _direction_and_product(g: pd.DataFrame) -> tuple[str, str, float]:
    recent = g.tail(15)
    tipos = recent.get("tipo_ope")
    direction = "Compra"
    if tipos is not None:
        t = tipos.dropna().astype(str).str.lower()
        if len(t) and (t.str.startswith("v")).mean() > 0.5:
            direction = "Venta"
    prods = recent.get("producto")
    product = "Spot"
    if prods is not None:
        p = prods.dropna().astype(str)
        if len(p):
            product = p.mode().iloc[0]
    vols = recent.get("volumen_usd")
    amount = float(vols.dropna().median()) if vols is not None and len(vols.dropna()) else 0.0
    return direction, product, amount


def _dominant_channel(g: pd.DataFrame) -> str:
    """Canal más frecuente; un empate se resuelve por la operación más reciente."""
    if "canal" not in g.columns:
        return ""
    values = g["canal"].astype("string").str.strip()
    usable = values[values.notna() & values.ne("")]
    if usable.empty:
        return ""
    counts = usable.value_counts()
    candidates = set(counts[counts == counts.max()].index.astype(str))
    for value in reversed(usable.astype(str).tolist()):
        if value in candidates:
            return value
    return str(usable.iloc[-1])


def _shift_months(d: date, months: int) -> date:
    """Desplaza una fecha `months` meses (negativo = atrás), clamp de día válido."""
    total = d.year * 12 + (d.month - 1) + months
    y, m = total // 12, total % 12 + 1
    leap = (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0))
    last_day = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    return date(y, m, min(d.day, last_day))


# Solo se consideran clientes que operaron dentro de esta ventana de meses
# (los inactivos hace más tiempo no son candidatos a "cotizar hoy").
RECENT_MONTHS = 6


def predict_featured(clean: pd.DataFrame, model_state: dict | None,
                     today: date | None = None, horizon: str = "day",
                     recent_months: int = RECENT_MONTHS) -> dict:
    """Score every client for `today`. horizon: day | week | month combines the
    daily probabilities over the next 5 / 22 business days.

    Solo se incluyen clientes cuya última operación ocurrió dentro de los
    últimos `recent_months` meses (por defecto 6)."""
    today = today or date.today()
    horizon_days = {"day": 1, "week": 5, "month": 22}.get(horizon, 1)
    cutoff_recent = _shift_months(today, -recent_months) if recent_months else None
    clients = []
    trained = bool(model_state and model_state.get("trained") and _feature_schema_matches(model_state))

    for cu, g in _client_frames(clean).items():
        days = sorted({d.date() for d in g["fecha_laboral"]})
        if not days:
            continue
        dows = np.array([d.weekday() for d in days])
        dow_rates = np.array([(dows == k).mean() for k in range(7)])
        avg_volume = float(g["volumen_usd"].dropna().mean() or 0.0)
        op_arr = np.array(days)
        past = op_arr[op_arr < today]
        if len(past) == 0:
            continue
        # Filtro de recencia: descartar clientes sin operar en los últimos N meses.
        if cutoff_recent is not None and past.max() < cutoff_recent:
            continue

        # Combined probability over the horizon (assuming no new ops, the
        # features evolve deterministically day by day).
        p_none = 1.0
        p_today = None
        scored = 0
        d = today
        while scored < horizon_days:
            if d.weekday() < 5:
                feats = _features_asof(past, d, dow_rates, avg_volume)
                if feats:
                    p = _ensemble_prob(model_state, feats) if trained else _heuristic_prob(feats)
                    if p_today is None:
                        p_today = p
                    p_none *= (1.0 - p)
                scored += 1
            d = d + timedelta(days=1)
        probability = 1.0 - p_none if horizon_days > 1 else (p_today or 0.0)

        direction, product, amount = _direction_and_product(g)
        hist, peak = _hour_histogram(g)
        impact = np.log1p(avg_volume) / 16.0
        ref_feats = _features_asof(past, today, dow_rates, avg_volume)
        insight = build_insight(ref_feats, dow_rates, today)
        clients.append({
            "cu": cu,
            "probability": round(float(min(max(probability, 0.0), 0.99)), 4),
            "probabilityToday": round(float(p_today or 0.0), 4),
            "direction": direction,
            "product": product,
            "amountUsd": round(amount, 0),
            "opsHist": int(len(g)),
            "hourHistogram": hist,
            "peakHour": peak,
            "score": round(float(min(max(probability, 0.0), 0.99)) * (0.6 + 0.4 * min(impact, 1.0)), 4),
            "insight": insight["insight"],
            "signal": insight["signal"],
            "dowDominant": insight["dowDominant"],
            "cadenceLabel": insight.get("cadenceLabel"),
            "daysSinceLast": int(ref_feats["days_since_last"]) if ref_feats else None,
            "avgGapDays": round(ref_feats["avg_gap_days"], 1) if ref_feats else None,
            "ops30d": int(ref_feats["ops_30d"]) if ref_feats else None,
        })

    clients.sort(key=lambda c: c["score"], reverse=True)
    return {
        "ok": True,
        "date": today.isoformat(),
        "horizon": horizon,
        "modelTrained": trained,
        "modelInfo": (model_state or {}).get("message") or "Modo heurístico (historial corto).",
        "trainedAt": (model_state or {}).get("trainedAt"),
        "featureSchema": list(FEATURE_SCHEMA),
        "cacheSchemaVersion": CACHE_SCHEMA_VERSION,
        "datasetKey": dataset_key(clean),
        "clients": clients,
    }


# ---------------------------------------------------------------------------
# Calendario por día — ¿quién opera en cada día hábil de un rango?


def predict_featured_calendar(
    clean: pd.DataFrame,
    model_state: dict | None,
    start: date,
    end: date,
    today: date | None = None,
    threshold: float = 0.5,
    recent_months: int = RECENT_MONTHS,
) -> dict:
    """Para cada día hábil (Lun–Vie) en [start, end], lista los clientes con
    P(opera ESE día) >= threshold según el modelo (o heurística).

    Causal por día: las features de cada cliente se recomputan as-of la mañana
    de ese día. Se permiten fechas futuras (para ver quién operaría en X fecha).
    Solo clientes con última operación dentro de `recent_months` (mismo criterio
    que `predict_featured`). Devuelve {"days": {"YYYY-MM-DD": [ {cu, probability,
    direction, product, amountUsd} ... ordenados por probabilidad desc ]}}.

    El scoring se vectoriza: se arma una sola matriz (cliente×día) y se llama a
    sklearn una vez, en vez de miles de predicciones individuales.
    """
    today = today or date.today()
    trained = bool(model_state and model_state.get("trained") and _feature_schema_matches(model_state))
    cutoff_recent = _shift_months(today, -recent_months) if recent_months else None

    bdays = [d.date() if hasattr(d, "date") else d for d in pd.bdate_range(start, end)]
    days_out: dict[str, list] = {d.isoformat(): [] for d in bdays}

    feats_rows: list[list[float]] = []
    meta_rows: list[tuple] = []  # (cu, day_iso, direction, product, amount, canal)
    cu_insight: dict[str, dict] = {}  # insight as-of today, reused for every day

    for cu, g in _client_frames(clean).items():
        days = sorted({d.date() for d in g["fecha_laboral"]})
        if not days:
            continue
        op_arr = np.array(days)
        past_today = op_arr[op_arr < today]
        if len(past_today) == 0:
            continue
        if cutoff_recent is not None and past_today.max() < cutoff_recent:
            continue
        dows = np.array([d.weekday() for d in days])
        dow_rates = np.array([(dows == k).mean() for k in range(7)])
        avg_volume = float(g["volumen_usd"].dropna().mean() or 0.0)
        direction, product, amount = _direction_and_product(g)
        channel = _dominant_channel(g)
        amount = round(amount, 0)
        cu_insight[cu] = build_insight(_features_asof(past_today, today, dow_rates, avg_volume), dow_rates, today)
        for d in bdays:
            if d.weekday() >= 5:
                continue
            past = op_arr[op_arr < d]
            if len(past) == 0:
                continue
            feats = _features_asof(past, d, dow_rates, avg_volume)
            if not feats:
                continue
            feats_rows.append([feats[f] for f in FEATURES])
            meta_rows.append((cu, d.isoformat(), direction, product, amount, channel))

    if feats_rows:
        X = np.array(feats_rows, dtype=float)
        if trained:
            p_lr = model_state["logreg"].predict_proba(X)[:, 1]
            p_gb = model_state["gb"].predict_proba(X)[:, 1]
            probs = 0.5 * p_lr + 0.5 * p_gb
        else:
            probs = np.array([_heuristic_prob(dict(zip(FEATURES, row))) for row in feats_rows])
        for i, (cu, diso, direction, product, amount, channel) in enumerate(meta_rows):
            p = float(probs[i])
            if p >= threshold:
                ins = cu_insight.get(cu) or {}
                days_out[diso].append({
                    "cu": cu,
                    "probability": round(min(max(p, 0.0), 0.99), 4),
                    "direction": direction,
                    "product": product,
                    "amountUsd": amount,
                    "canal": channel,
                    "insight": ins.get("insight"),
                    "signal": ins.get("signal"),
                    "dowDominant": ins.get("dowDominant"),
                    "cadenceLabel": ins.get("cadenceLabel"),
                })

    for k in days_out:
        days_out[k].sort(key=lambda x: x["probability"], reverse=True)

    return {
        "ok": True,
        "modelTrained": trained,
        "today": today.isoformat(),
        "start": bdays[0].isoformat() if bdays else start.isoformat(),
        "end": bdays[-1].isoformat() if bdays else end.isoformat(),
        "threshold": threshold,
        "featureSchema": list(FEATURE_SCHEMA),
        "cacheSchemaVersion": CACHE_SCHEMA_VERSION,
        "days": days_out,
    }


def predict_featured_calendar_detailed(
    clean: pd.DataFrame,
    model_state: dict | None,
    start: date,
    end: date,
    *,
    recent_months: int | None = RECENT_MONTHS,
) -> pd.DataFrame:
    """Matriz auditable cliente×día del Calendario.

    A diferencia del payload compacto de :func:`predict_featured_calendar`,
    conserva las 12 features causales y las probabilidades separadas de
    LogisticRegression y GradientBoosting. El corte de recencia se evalúa
    ``as-of start`` para que un export histórico sea reproducible y no dependa
    de la fecha en que se ejecuta el proceso.
    """
    trained = bool(model_state and model_state.get("trained") and _feature_schema_matches(model_state))
    cutoff_recent = _shift_months(start, -recent_months) if recent_months else None
    bdays = [d.date() if hasattr(d, "date") else d for d in pd.bdate_range(start, end)]
    rows: list[dict] = []

    for cu, g in _client_frames(clean).items():
        days = sorted({d.date() for d in g["fecha_laboral"]})
        if not days:
            continue
        op_arr = np.array(days)
        past_start = op_arr[op_arr < start]
        if len(past_start) == 0:
            continue
        if cutoff_recent is not None and past_start.max() < cutoff_recent:
            continue

        dows = np.array([d.weekday() for d in days])
        dow_rates = np.array([(dows == k).mean() for k in range(7)])
        avg_volume = float(g["volumen_usd"].dropna().mean() or 0.0)
        direction, product, amount = _direction_and_product(g)
        channel = _dominant_channel(g)
        name = ""
        if "nombre_cliente" in g:
            names = g["nombre_cliente"].dropna().astype(str)
            if len(names):
                name = names.iloc[-1]
        day_set = set(days)

        for day in bdays:
            past = op_arr[op_arr < day]
            if len(past) == 0:
                continue
            feats = _features_asof(past, day, dow_rates, avg_volume)
            if not feats:
                continue
            row = {
                "fecha": day,
                "dia_semana": WEEKDAY_NAMES[day.weekday()].capitalize(),
                "cu": cu,
                "nombre_cliente": name,
                "canal": channel,
                "operacion_real": int(day in day_set),
                "direccion_esperada": direction,
                "producto_esperado": product,
                "monto_estimado_usd": round(amount, 0),
                **{feature: float(feats[feature]) for feature in FEATURES},
            }
            rows.append(row)

    columns = [
        "fecha", "dia_semana", "cu", "nombre_cliente", "canal", "operacion_real",
        "direccion_esperada", "producto_esperado", "monto_estimado_usd",
        *FEATURES, "prob_logreg", "prob_gradient_boosting", "prob_ensemble",
        "modelo_usado",
    ]
    if not rows:
        return pd.DataFrame(columns=columns)

    out = pd.DataFrame(rows)
    X = out[FEATURES].astype(float).to_numpy()
    if trained:
        p_lr = model_state["logreg"].predict_proba(X)[:, 1]
        p_gb = model_state["gb"].predict_proba(X)[:, 1]
        p_ensemble = 0.5 * p_lr + 0.5 * p_gb
        model_used = "Ensemble 50% LogReg + 50% GradientBoosting"
    else:
        p_ensemble = np.array([
            _heuristic_prob(dict(zip(FEATURES, values))) for values in X
        ])
        p_lr = np.full(len(out), np.nan)
        p_gb = np.full(len(out), np.nan)
        model_used = "Heuristica por historial insuficiente"

    out["prob_logreg"] = p_lr
    out["prob_gradient_boosting"] = p_gb
    out["prob_ensemble"] = np.clip(p_ensemble, 0.0, 0.99)
    out["modelo_usado"] = model_used
    out["ranking_fecha"] = (
        out.groupby("fecha")["prob_ensemble"]
        .rank(method="first", ascending=False)
        .astype(int)
    )
    ordered = columns[:-1] + ["ranking_fecha", "modelo_usado"]
    return out[ordered].sort_values(
        ["fecha", "prob_ensemble", "cu"], ascending=[True, False, True]
    ).reset_index(drop=True)


def predict_client_calendar(
    clean: pd.DataFrame,
    model_state: dict | None,
    cu: str,
    start: date,
    end: date,
    today: date | None = None,
) -> dict:
    """Pronóstico por día para UN cliente: P(opera ese día) en cada día hábil de
    [start, end]. Sin umbral ni filtro de recencia (es un cliente ya elegido en
    su perfil). Devuelve {"days": {"YYYY-MM-DD": prob}, "peakDay": "YYYY-MM-DD"}."""
    today = today or date.today()
    trained = bool(model_state and model_state.get("trained") and _feature_schema_matches(model_state))
    out: dict = {"ok": True, "cu": str(cu), "modelTrained": trained, "days": {}}

    g = _client_frames(clean).get(str(cu))
    if g is None or not len(g):
        return out
    days = sorted({d.date() for d in g["fecha_laboral"]})
    if not days:
        return out
    op_arr = np.array(days)
    dows = np.array([d.weekday() for d in days])
    dow_rates = np.array([(dows == k).mean() for k in range(7)])
    avg_volume = float(g["volumen_usd"].dropna().mean() or 0.0)

    bdays = [d.date() if hasattr(d, "date") else d for d in pd.bdate_range(start, end)]
    feats_rows: list[list[float]] = []
    isos: list[str] = []
    for d in bdays:
        if d.weekday() >= 5:
            continue
        past = op_arr[op_arr < d]
        if len(past) == 0:
            continue
        feats = _features_asof(past, d, dow_rates, avg_volume)
        if not feats:
            continue
        feats_rows.append([feats[f] for f in FEATURES])
        isos.append(d.isoformat())

    if feats_rows:
        X = np.array(feats_rows, dtype=float)
        if trained:
            p_lr = model_state["logreg"].predict_proba(X)[:, 1]
            p_gb = model_state["gb"].predict_proba(X)[:, 1]
            probs = 0.5 * p_lr + 0.5 * p_gb
        else:
            probs = np.array([_heuristic_prob(dict(zip(FEATURES, row))) for row in feats_rows])
        for iso, p in zip(isos, probs):
            out["days"][iso] = round(float(min(max(p, 0.0), 0.99)), 4)
        if out["days"]:
            peak = max(out["days"].items(), key=lambda kv: kv[1])
            out["peakDay"], out["peakProb"] = peak[0], peak[1]

    direction, product, amount = _direction_and_product(g)
    out["direction"], out["product"], out["amountUsd"] = direction, product, round(amount, 0)
    past_today = op_arr[op_arr < today]
    if len(past_today):
        ins = build_insight(_features_asof(past_today, today, dow_rates, avg_volume), dow_rates, today)
        out["insight"], out["signal"], out["dowDominant"] = ins["insight"], ins["signal"], ins["dowDominant"]
        out["cadenceLabel"] = ins.get("cadenceLabel")
    out["featureSchema"] = list(FEATURE_SCHEMA)
    return out


# ---------------------------------------------------------------------------
# Per-date disk cache


def dataset_key(clean: pd.DataFrame | None) -> str:
    """Huella del libro activo, para no servirle a un libro el caché de otro.

    Cargar un detalle nuevo el mismo día devolvía las predicciones del libro
    anterior: sus CU no existen en el roster nuevo, así que la vista los filtraba
    a todos y quedaba en "Sin clientes con probabilidad para hoy".

    La huella incluye la lista de CU y no solo cuántos son: el caso que rompe la
    vista es justamente el de dos libros con el mismo tamaño y clientes
    distintos. Ordenar unos miles de CU es despreciable frente a rescorear.
    """
    if clean is None or not len(clean):
        return ""
    parts = [str(len(clean))]
    if "cu" in clean.columns:
        cus = sorted({str(value) for value in clean["cu"].dropna()})
        parts.append(str(len(cus)))
        parts.append(hashlib.sha1(",".join(cus).encode("utf-8")).hexdigest())
    else:
        parts.append("-")
    if "fecha_laboral" in clean.columns:
        dates = pd.to_datetime(clean["fecha_laboral"], errors="coerce").dropna()
        parts.append(f"{dates.min()}|{dates.max()}" if len(dates) else "-")
    else:
        parts.append("-")
    return hashlib.sha1("::".join(parts).encode("utf-8")).hexdigest()[:16]


def load_cached_featured(
    today: date | None = None, key: str | None = None
) -> dict | None:
    today = today or date.today()
    try:
        with open(CACHE_PATH, encoding="utf-8") as fh:
            raw = json.load(fh)
        if (
            raw.get("date") == today.isoformat()
            and tuple(raw.get("featureSchema") or ()) == FEATURE_SCHEMA
            and raw.get("cacheSchemaVersion") == CACHE_SCHEMA_VERSION
            # Un caché sin huella viene de una versión anterior y no se puede
            # atribuir a ningún libro: se descarta en vez de arriesgar mezclarlo.
            and (key is None or raw.get("datasetKey") == key)
        ):
            return raw
    except Exception:
        pass
    return None


def save_cached_featured(payload: dict) -> None:
    try:
        os.makedirs(MODEL_DIR, exist_ok=True)
        payload = {
            **payload,
            "featureSchema": list(FEATURE_SCHEMA),
            "cacheSchemaVersion": CACHE_SCHEMA_VERSION,
        }
        with open(CACHE_PATH, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
    except Exception as exc:
        sys.stderr.write(f"[featured] could not cache result: {exc!r}\n")
