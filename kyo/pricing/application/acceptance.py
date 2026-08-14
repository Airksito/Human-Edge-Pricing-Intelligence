"""application/acceptance.py — Probabilidad de aceptación calibrada por datos.

Aprende P(acepta) de la tabla `quotes` (campo `estado` como etiqueta). Modos,
seleccionados por volumen de datos etiquetados (ambas clases presentes):

- "ml":                 regresión logística multi-feature (>= ACCEPT_ML_MIN_LABELED).
- "heuristica_calibrada": logístico 1-D sobre el gap vs benchmark, con ajuste
                          por cliente (shrinkage) (>= ACCEPT_CALIB_MIN_LABELED).
- "heuristica_base":    la heurística fija de service.py (sin datos suficientes).

`fit_acceptance_model` produce un `model_state` dict que se guarda en app_state.
`acceptance_probability` lo consume. Nunca lanza: ante fallo/falta de datos cae
al modo base, idéntico al comportamiento histórico.
"""
from __future__ import annotations

import logging
import math

import pandas as pd

from kyo.shared.domain.fx import currency_code

from kyo import settings as config
from kyo.pricing.domain.profile import canonical_cu
from kyo.shared.domain.channel import is_explicitly_other_channel


logger = logging.getLogger(__name__)

_ACCEPT_STATES = {"aceptada", "ejecutado", "negociada"}
_REJECT_STATES = {"rechazada"}


def label_of(estado) -> int | None:
    s = str(estado or "").strip().lower()
    if s in _ACCEPT_STATES:
        return 1
    if s in _REJECT_STATES:
        return 0
    return None


def _clamp(v, lo=0.05, hi=0.95):
    return max(lo, min(hi, v))


def _sigmoid(z: float) -> float:
    if z < -60:
        return 0.0
    if z > 60:
        return 1.0
    return 1.0 / (1.0 + math.exp(-z))


def _gap(spread: float, benchmark: float) -> float:
    return float(spread) - float(benchmark or 0.0)


def _bench_for(cu, lookup: dict, portfolio_median: float,
               benchmark_index: dict | None = None,
               amount_usd=None, currency=None, tipo=None, product=None) -> float:
    """Benchmark de referencia para el gap de una quote.

    Cuando existe el índice condicionado, cada quote se valora contra el
    benchmark de SU propio volumen: comparar una operación de 5,000 USD contra
    la mediana plana del cliente inflaba el gap y sesgaba la calibración.
    """
    if benchmark_index and amount_usd is not None:
        from kyo.pricing.application.benchmark import benchmark_for
        conditioned = benchmark_for(
            benchmark_index, canonical_cu(cu) or cu, amount_usd,
            currency=currency, tipo=tipo, product=product or "Spot",
        )
        if conditioned is not None:
            return conditioned

    canonical = canonical_cu(cu)
    v = (lookup or {}).get(canonical) if canonical else None
    if v is None:
        v = (lookup or {}).get(cu)
    try:
        return float(v) if v not in (None, "") else float(portfolio_median or 20.0)
    except (TypeError, ValueError):
        return float(portfolio_median or 20.0)


def _prepare_rows(quotes, lookup, portfolio_median, benchmark_index=None):
    """Filas etiquetadas con (label, gap, spread, cu, features crudas)."""
    lookup = {
        canonical_cu(key): value for key, value in (lookup or {}).items()
        if canonical_cu(key)
    }
    rows = []
    for q in quotes or []:
        y = label_of(q.get("estado"))
        if y is None:
            continue
        # El cotizador calibra solo con lo cotizado en mesa: un spread digital
        # o de tienda responde a otra politica de precio. El canal vacio no se
        # descarta, porque la carga manual suele omitirlo.
        if is_explicitly_other_channel(q.get("canal")):
            continue
        estado = str(q.get("estado") or "").lower()
        spread = q.get("contraoferta") if estado == "negociada" else q.get("spread")
        if spread in (None, ""):
            continue
        try:
            spread = float(spread)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(spread):
            continue
        bench = _bench_for(
            q.get("cu"), lookup, portfolio_median, benchmark_index,
            q.get("volumen_usd"), q.get("moneda"), q.get("tipo"), q.get("producto"),
        )
        rows.append({
            "y": y, "cu": canonical_cu(q.get("cu")), "spread": spread,
            "gap": _gap(spread, bench),
            "volumen_usd": q.get("volumen_usd"), "producto": q.get("producto"),
            "tipo": q.get("tipo"),
            "moneda": currency_code(q.get("moneda") or q.get("currency") or q.get("pair")),
            "spread_competidor": q.get("spread_competidor"),
        })
    return rows


def _fit_1d_logistic(xs, ys, iters=200, lr=0.05):
    """Descenso de gradiente simple para P=sigmoid(a+b*x). Devuelve (a, b)."""
    a, b = 0.0, 0.0
    n = len(xs)
    if n == 0:
        return a, b
    mx = sum(xs) / n
    sx = (sum((x - mx) ** 2 for x in xs) / n) ** 0.5 or 1.0
    zs = [(x - mx) / sx for x in xs]  # estandarizar para estabilidad
    for _ in range(iters):
        ga = gb = 0.0
        for z, y in zip(zs, ys):
            p = _sigmoid(a + b * z)
            ga += (p - y)
            gb += (p - y) * z
        a -= lr * ga / n
        b -= lr * gb / n
    # des-estandarizar: a' = a - b*mx/sx ; b' = b/sx
    return a - b * mx / sx, b / sx


def _client_offsets(rows, a, b, k):
    """Ajuste (offset de logit) por cliente con shrinkage. Solo clientes con
    >= ACCEPT_CLIENT_MIN quotes etiquetadas reciben ajuste propio; el resto
    encoge al modelo global (offset 0)."""
    from collections import defaultdict
    agg = defaultdict(lambda: [0.0, 0])
    for r in rows:
        p = _sigmoid(a + b * r["gap"])
        agg[r["cu"]][0] += (r["y"] - p)
        agg[r["cu"]][1] += 1
    offsets = {}
    for cu, (resid, n) in agg.items():
        if n < config.ACCEPT_CLIENT_MIN:
            continue
        offsets[cu] = (resid / (n + k)) * config.ACCEPT_LOGIT_SCALE
    return offsets


def fit_acceptance_model(quotes, client_median_lookup, portfolio_median,
                         benchmark_index=None) -> dict:
    """Devuelve model_state. Nunca lanza."""
    base = {"mode": "heuristica_base", "n_labeled": 0}
    try:
        rows = _prepare_rows(quotes, client_median_lookup, portfolio_median,
                             benchmark_index)
        n = len(rows)
        n_pos = sum(r["y"] for r in rows)
        n_neg = n - n_pos
        if n < config.ACCEPT_CALIB_MIN_LABELED or n_pos == 0 or n_neg == 0:
            return {**base, "n_labeled": n}

        if n >= config.ACCEPT_ML_MIN_LABELED:
            ml = _fit_ml(rows)
            if ml is not None:
                return {"mode": "ml", "n_labeled": n, "ml": ml,
                        "client_counts": _counts(rows)}

        a, b = _fit_1d_logistic([r["gap"] for r in rows], [r["y"] for r in rows])
        if not (math.isfinite(a) and math.isfinite(b)):
            return {**base, "n_labeled": n}
        offsets = _client_offsets(rows, a, b, config.ACCEPT_SHRINK_K)
        return {"mode": "heuristica_calibrada", "n_labeled": n,
                "a": a, "b": b, "client_offsets": offsets,
                "client_counts": _counts(rows)}
    except Exception:
        return base


def _counts(rows) -> dict:
    from collections import Counter
    return dict(Counter(r["cu"] for r in rows))


_ML_NUM = ["gap", "log_volumen", "spread_competidor_gap"]
_ML_CAT = ["producto", "tipo", "moneda"]


def _row_features(r, benchmark=None):
    """Construye el dict de features de una fila cruda para el modelo ML."""
    import numpy as np
    vol = r.get("volumen_usd")
    try:
        vol = float(vol) if vol not in (None, "") else 0.0
    except (TypeError, ValueError):
        vol = 0.0
    sc = r.get("spread_competidor")
    try:
        sc = float(sc) if sc not in (None, "") else None
    except (TypeError, ValueError):
        sc = None
    gap = r.get("gap")
    if gap is None:
        gap = _gap(float(r.get("proposed_spread", 0.0)), benchmark or 0.0)
    return {
        "gap": float(gap),
        "log_volumen": float(np.log1p(max(vol, 0.0))),
        "spread_competidor_gap": float((sc - (benchmark or 0.0)) if sc is not None else 0.0),
        "producto": str(r.get("producto") or r.get("product") or "N/A"),
        "tipo": str(r.get("tipo") or "N/A"),
        "moneda": currency_code(r.get("moneda") or r.get("currency") or r.get("pair")),
    }


def _fit_ml(rows):
    try:
        from sklearn.compose import ColumnTransformer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import OneHotEncoder, StandardScaler

        X = pd.DataFrame([_row_features(r) for r in rows])
        y = [r["y"] for r in rows]
        pre = ColumnTransformer([
            ("num", StandardScaler(), _ML_NUM),
            ("cat", OneHotEncoder(handle_unknown="ignore"), _ML_CAT),
        ])
        pipe = Pipeline([("pre", pre),
                         ("clf", LogisticRegression(max_iter=1000, C=1.0))])
        pipe.fit(X, y)
        return {"pipe": pipe}
    except Exception:
        return None


def acceptance_probability(profile: dict, offer: dict, benchmark: float,
                           model_state: dict | None) -> float:
    """P(acepta) en [0.05, 0.95]. Cae a la heurística base ante cualquier duda."""
    state = model_state or {}
    mode = state.get("mode", "heuristica_base")
    try:
        if mode == "ml":
            return _predict_ml(profile, offer, benchmark, state)
        if mode == "heuristica_calibrada":
            spread = float(offer.get("proposed_spread", 0.0))
            gap = _gap(spread, benchmark)
            z = state["a"] + state["b"] * gap
            cu = canonical_cu(profile.get("cu")) or None
            z += state.get("client_offsets", {}).get(cu, 0.0)
            return _clamp(_sigmoid(z))
    except Exception:
        pass
    from kyo.pricing.domain.service import calculate_acceptance_probability
    return calculate_acceptance_probability(profile, offer, benchmark)


def acceptance_probabilities(cases, model_state: dict | None, *,
                             return_source: bool = False):
    """Evalua varias ofertas con la misma semantica de ``acceptance_probability``.

    En modo ML arma un unico DataFrame y llama ``predict_proba`` una sola vez.
    Los otros modos conservan exactamente el evaluador escalar, que ademas es
    el fallback historico si el pipeline ML no estuviera disponible.

    Cada caso es una tupla ``(profile, offer, benchmark)``.
    """
    def result(values, source):
        return (values, source) if return_source else values

    rows = list(cases or [])
    if not rows:
        mode = (model_state or {}).get("mode", "heuristica_base")
        return result([], mode if mode in {
            "ml", "heuristica_calibrada", "heuristica_base",
        } else "heuristica_base")

    state = model_state or {}
    mode = state.get("mode", "heuristica_base")
    if mode != "ml":
        effective_mode = mode if mode in {
            "heuristica_calibrada", "heuristica_base",
        } else "heuristica_base"
        values = [acceptance_probability(profile, offer, benchmark, state)
                  for profile, offer, benchmark in rows]
        return result(values, effective_mode)

    try:
        ml = state.get("ml") or {}
        pipe = ml.get("pipe")
        if pipe is None:
            raise ValueError("no pipe")
        features = []
        for _profile, offer, benchmark in rows:
            spread = float(offer.get("proposed_spread", 0.0))
            raw = {
                "gap": _gap(spread, benchmark),
                "volumen_usd": offer.get("volumen_usd") or offer.get("amount_usd"),
                "spread_competidor": offer.get("spread_competidor"),
                "producto": offer.get("producto") or offer.get("product"),
                "tipo": offer.get("tipo"),
                "moneda": offer.get("moneda") or offer.get("currency") or offer.get("pair"),
            }
            features.append(_row_features(raw, benchmark=benchmark))
        raw_probabilities = pipe.predict_proba(pd.DataFrame(features))
        if getattr(raw_probabilities, "ndim", None) != 2:
            raise ValueError("predict_proba debe devolver una matriz 2-D")
        if len(raw_probabilities) != len(rows) or raw_probabilities.shape[1] != 2:
            raise ValueError("predict_proba devolvio una forma inesperada")
        probabilities = []
        for raw_row in raw_probabilities:
            rejected, accepted = (float(raw_row[0]), float(raw_row[1]))
            if (
                not math.isfinite(rejected) or not math.isfinite(accepted)
                or not 0.0 <= rejected <= 1.0
                or not 0.0 <= accepted <= 1.0
                or not math.isclose(rejected + accepted, 1.0, abs_tol=1e-6)
            ):
                raise ValueError("predict_proba devolvio una probabilidad invalida")
            probabilities.append(_clamp(accepted))
        return result(probabilities, "ml")
    except Exception:
        # Es el mismo fallback que aplica acceptance_probability cuando falla
        # _predict_ml, sin reintentar el pipeline una vez por fila.
        logger.warning(
            "Fallo la inferencia ML batch de aceptacion; se usa heuristica_base.",
            exc_info=True,
        )
        from kyo.pricing.domain.service import calculate_acceptance_probability
        values = [calculate_acceptance_probability(profile, offer, benchmark)
                  for profile, offer, benchmark in rows]
        return result(values, "heuristica_base")


def _predict_ml(profile, offer, benchmark, state):
    ml = state.get("ml") or {}
    pipe = ml.get("pipe")
    if pipe is None:
        raise ValueError("no pipe")
    spread = float(offer.get("proposed_spread", 0.0))
    row = {"gap": _gap(spread, benchmark), "volumen_usd": offer.get("volumen_usd") or offer.get("amount_usd"),
           "spread_competidor": offer.get("spread_competidor"),
           "producto": offer.get("producto") or offer.get("product"),
           "tipo": offer.get("tipo"),
           "moneda": offer.get("moneda") or offer.get("currency") or offer.get("pair")}
    X = pd.DataFrame([_row_features(row, benchmark=benchmark)])
    p = float(pipe.predict_proba(X)[0][1])
    return _clamp(p)
