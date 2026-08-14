"""Benchmark condicionado por ticket y ponderado por recencia.

El benchmark deja de ser un escalar por cliente y pasa a ser una función del
monto cotizado:

    antes:  client_median_lookup[cu]        -> 412.0
    ahora:  benchmark_for(index, cu, monto) -> 380.0  (monto = 50,000)
                                            -> 610.0  (monto =  5,000)

Vive en la capa de aplicación —igual que ``model.py`` y ``acceptance.py``—
porque ajusta parámetros sobre DataFrames. El índice resultante es un dict
serializable, sin objetos sklearn, de modo que cabe en ``app_state`` y en el
export.

``client_trend`` comparte la residualización por ticket con el benchmark, así
que vive en el mismo módulo: separarlos duplicaría esa lógica.
"""

from __future__ import annotations

import logging
import math
import unicodedata

import numpy as np
import pandas as pd

from kyo import settings as config
from kyo.shared.domain.fx import currency_code

logger = logging.getLogger("kyo.pricing.benchmark")

# Un mes comercial promedio. Se usa tanto para la antigüedad del decay como
# para el span de la tendencia, de modo que ambos hablen la misma unidad.
DAYS_PER_MONTH = 30.4

REQUIRED_COLUMNS = ("cu", "spread", "volumen_usd", "fecha_laboral")
FX_INDEX_KEY = "__fx__"


def weighted_quantile(values, weights, q: float) -> float | None:
    """Cuantil ponderado sin interpolación.

    El peso no es una frecuencia, así que la convención hay que fijarla: se
    ordenan los valores ascendentemente, se acumulan los pesos normalizados y
    se devuelve el primer valor cuyo acumulado alcanza ``q``. El resultado es
    siempre un valor observado, nunca un punto intermedio.
    """
    pairs = [
        (float(value), float(weight))
        for value, weight in zip(values, weights)
        if weight is not None and float(weight) > 0
        and value is not None and math.isfinite(float(value))
    ]
    if not pairs:
        return None
    pairs.sort(key=lambda pair: pair[0])
    total = sum(weight for _, weight in pairs)
    if total <= 0:
        return None
    acc = 0.0
    for value, weight in pairs:
        acc += weight
        if acc >= q * total:
            return value
    return pairs[-1][0]


def weighted_median(values, weights) -> float | None:
    return weighted_quantile(values, weights, 0.5)


def _ols_slope(x: np.ndarray, y: np.ndarray, w: np.ndarray) -> tuple[float, float] | None:
    """Pendiente OLS ponderada y su error estándar. ``None`` si no es estimable."""
    if x.size < 2:
        return None
    w_sum = float(w.sum())
    if w_sum <= 0:
        return None
    x_mean = float((w * x).sum() / w_sum)
    y_mean = float((w * y).sum() / w_sum)
    dx = x - x_mean
    sxx = float((w * dx * dx).sum())
    if sxx <= 1e-12:
        return None
    slope = float((w * dx * (y - y_mean)).sum() / sxx)
    resid = y - y_mean - slope * dx
    dof = x.size - 2
    if dof <= 0:
        return slope, float("inf")
    sigma2 = float((w * resid * resid).sum() / (w_sum * dof / x.size))
    se = math.sqrt(max(sigma2, 0.0) / sxx) if sxx > 0 else float("inf")
    return slope, se


def _clean_frame(clean_df) -> pd.DataFrame | None:
    if not isinstance(clean_df, pd.DataFrame) or clean_df.empty:
        return None
    if any(column not in clean_df.columns for column in REQUIRED_COLUMNS):
        return None

    columns = list(REQUIRED_COLUMNS)
    for optional in (
        "moneda", "currency_code", "tipo_ope", "producto",
        "eligible_divisa_spread", "mixed_leg",
    ):
        if optional in clean_df.columns:
            columns.append(optional)
    df = clean_df.loc[:, columns].copy()
    df["spread"] = pd.to_numeric(df["spread"], errors="coerce")
    df["volumen_usd"] = pd.to_numeric(df["volumen_usd"], errors="coerce")
    df["fecha_laboral"] = pd.to_datetime(df["fecha_laboral"], errors="coerce")
    if "currency_code" not in df.columns:
        source = df["moneda"] if "moneda" in df.columns else pd.Series("USD/PEN", index=df.index)
        df["currency_code"] = source.apply(currency_code)
    if "moneda" not in df.columns:
        df["moneda"] = "USD/PEN"
    if "tipo_ope" not in df.columns:
        df["tipo_ope"] = "N/A"
    if "producto" not in df.columns:
        df["producto"] = "Spot"
    # ``DIVISAS`` y ``Trading`` son etiquetas históricas de la misma familia
    # Spot. El DataFrame es una copia: esta normalización afecta las claves del
    # benchmark, no el valor original que se muestra o exporta.
    product_family = df["producto"].astype(str).str.strip().str.lower()
    df.loc[product_family.isin(("spot", "trading", "divisas")), "producto"] = "Spot"
    df["_is_fx"] = df["currency_code"].astype(str).ne("USD")
    if "eligible_divisa_spread" in df.columns:
        fx_eligible = df["eligible_divisa_spread"].fillna(False).astype(bool)
    else:
        mixed = df.get("mixed_leg", pd.Series(False, index=df.index)).fillna(False).astype(bool)
        spot = df["producto"].astype(str).str.strip().str.lower().eq("spot")
        fx_eligible = df["_is_fx"] & spot & ~mixed
    df["_fx_eligible"] = fx_eligible
    df = df[
        df["spread"].notna() & (df["spread"] > 0)
        & df["volumen_usd"].notna() & (df["volumen_usd"] > 0)
        & df["fecha_laboral"].notna()
    ]
    return df if not df.empty else None


def build_benchmark_index(clean_df) -> dict:
    """Índice por cliente: base, elasticidad, referencia de volumen y tendencia.

    Ante cualquier fallo devuelve ``{}`` y la cascada existente de
    ``service.resolve_benchmark`` toma el control: el peor caso es exactamente
    el comportamiento anterior.
    """
    try:
        return _build_benchmark_index(clean_df)
    except Exception:
        logger.exception("build_benchmark_index failed; falling back to empty index")
        return {}


def _build_benchmark_index(clean_df) -> dict:
    df = _clean_frame(clean_df)
    if df is None:
        return {}

    df["_log_spread"] = np.log(df["spread"].to_numpy(dtype=float))
    df["_log_volume"] = np.log(df["volumen_usd"].to_numpy(dtype=float))

    index: dict[str, dict] = {}
    usd_pen = df[~df["_is_fx"]]
    for cu, group in usd_pen.groupby("cu", sort=False):
        entry = _client_entry(group)
        if entry is not None:
            index[str(cu)] = entry
    if index:
        _apply_pooled_elasticity(index)

    fx = df[df["_is_fx"] & df["_fx_eligible"]].copy()
    if not fx.empty:
        fx_clients: dict[str, dict] = {}
        fx_pools: dict[str, dict] = {}
        for keys, group in fx.groupby(
            ["cu", "currency_code", "tipo_ope", "producto"], sort=False,
        ):
            entry = _client_entry(group)
            if entry is not None:
                fx_clients[_fx_key(*keys)] = entry
        for keys, group in fx.groupby(
            ["currency_code", "tipo_ope", "producto"], sort=False,
        ):
            entry = _client_entry(group)
            if entry is not None:
                fx_pools[_fx_pool_key(*keys)] = entry
        portfolio = _client_entry(fx)
        if fx_clients:
            _apply_pooled_elasticity(fx_clients)
        if fx_pools:
            _apply_pooled_elasticity(fx_pools)
        if portfolio is not None:
            portfolio_box = {"portfolio": portfolio}
            _apply_pooled_elasticity(portfolio_box)
            portfolio = portfolio_box["portfolio"]
        index[FX_INDEX_KEY] = {
            "clients": fx_clients,
            "pools": fx_pools,
            "portfolio": portfolio,
            "rows": int(len(fx)),
        }
    return index


def _fx_part(value) -> str:
    return str(value or "").strip().lower()


def _fx_key(cu, currency, tipo, product) -> str:
    return "|".join((str(cu), currency_code(currency), _fx_part(tipo), _fx_part(product)))


def _fx_pool_key(currency, tipo, product) -> str:
    return "|".join((currency_code(currency), _fx_part(tipo), _fx_part(product)))


def _client_entry(group: pd.DataFrame) -> dict | None:
    n = len(group)
    if n < config.BENCH_MIN_TX_INDEX:
        return None

    dates = group["fecha_laboral"]
    last = dates.max()
    # La antigüedad se mide contra la última operación *del cliente*, de modo
    # que su cotización más reciente pese 1.0 aunque lleve meses inactivo.
    age_months = ((last - dates).dt.total_seconds() / (86400.0 * DAYS_PER_MONTH)).to_numpy()
    weights = np.power(0.5, age_months / float(config.BENCH_HALFLIFE_MONTHS))

    # El decay pondera, pero con pocas operaciones repartidas en mucho tiempo
    # concentra casi todo el peso en la última y el benchmark deja de ser una
    # mediana para ser una sola observación. El tamaño de muestra efectivo de
    # Kish mide justo eso; por debajo del umbral la cascada toma el control.
    weight_sum = float(weights.sum())
    if weight_sum <= 0:
        return None
    effective_n = weight_sum ** 2 / float((weights ** 2).sum())
    if effective_n < float(config.BENCH_MIN_EFFECTIVE_N):
        return None

    log_spread = group["_log_spread"].to_numpy(dtype=float)
    log_volume = group["_log_volume"].to_numpy(dtype=float)

    base = weighted_median(log_spread, weights)
    ref_log_vol = weighted_median(log_volume, weights)
    if base is None or ref_log_vol is None:
        return None

    own_elasticity = None
    distinct_volumes = int(np.unique(np.round(log_volume, 9)).size)
    if (n >= config.BENCH_MIN_TX_ELASTICITY
            and distinct_volumes >= config.BENCH_MIN_DISTINCT_VOL):
        fit = _ols_slope(log_volume, log_spread, weights)
        if fit is not None and math.isfinite(fit[0]):
            own_elasticity = fit[0]

    span_months = float(
        (last - dates.min()).total_seconds() / (86400.0 * DAYS_PER_MONTH)
    )
    months_relative = -age_months  # crece hacia el presente

    return {
        "base": float(base),
        "ref_log_vol": float(ref_log_vol),
        "n": int(n),
        "effective_n": round(effective_n, 2),
        "span_months": round(span_months, 2),
        "distinct_volumes": distinct_volumes,
        "_own_elasticity": own_elasticity,
        "_log_spread": log_spread,
        "_log_volume": log_volume,
        "_weights": weights,
        "_months": months_relative,
        "history_profile": {
            "avg_spread": float(group["spread"].mean()),
            "median_spread": float(group["spread"].median()),
            "min_spread": float(group["spread"].min()),
            "max_spread": float(group["spread"].max()),
            "spread_std": float(group["spread"].std(ddof=0) or 0.0),
            "total_transactions": int(n),
        },
    }


def _apply_pooled_elasticity(index: dict) -> None:
    """Encoge la elasticidad propia hacia el pool y calcula la tendencia."""
    pool = float(config.BENCH_ELASTICITY_POOL)
    k = float(config.BENCH_SHRINK_K)

    for entry in index.values():
        own = entry.pop("_own_elasticity", None)
        n = entry["n"]
        if own is None:
            entry["elasticity"] = pool
            entry["elasticity_source"] = "pool"
        else:
            entry["elasticity"] = (n * own + k * pool) / (n + k)
            entry["elasticity_source"] = "own"

        # La tendencia residualiza con la elasticidad PROPIA cuando existe, no
        # con la encogida. El encogimiento sirve para predecir (paga sesgo por
        # varianza), pero al residualizar una elasticidad mal especificada
        # inyecta una tendencia falsa proporcional a la deriva del ticket del
        # cliente: un cliente de spread plano cuyo ticket encoge aparecería
        # "cerrándose" sin haber movido su precio. Es justo el artefacto que la
        # residualización existe para prevenir.
        entry["trend"] = _trend_block(entry, pool if own is None else own)
        _apply_band(entry)
        for key in ("_log_spread", "_log_volume", "_weights", "_months"):
            entry.pop(key, None)


def _apply_band(entry: dict) -> None:
    """Banda del régimen reciente, en log-espacio y ya limpia del ticket.

    Es lo que sostiene la sugerencia de rango: un cliente que se está abriendo
    debe recibir candidatos dentro de su apertura, no dentro del min/max de
    toda su historia —que incluye un régimen que ya abandonó—. Los cuantiles
    van ponderados por el mismo decay que el benchmark, así que la banda sigue
    al cliente sin extrapolar la pendiente hacia adelante.
    """
    residual = entry["_log_spread"] - entry["elasticity"] * (
        entry["_log_volume"] - entry["ref_log_vol"]
    )
    weights = entry["_weights"]
    low = weighted_quantile(residual, weights, config.BAND_LOW_QUANTILE)
    high = weighted_quantile(residual, weights, config.BAND_HIGH_QUANTILE)
    if low is None or high is None or not (math.isfinite(low) and math.isfinite(high)):
        entry["band_lo_log"] = entry["band_hi_log"] = None
        return
    if high <= low:
        # Un cliente de precio plano no tiene banda: se le deja un margen
        # simétrico mínimo para que la grilla no colapse a un punto.
        margin = math.log(1.0 + float(config.BAND_MIN_RELATIVE_MARGIN))
        low, high = low - margin, high + margin
    entry["band_lo_log"] = float(low)
    entry["band_hi_log"] = float(high)


def _fx_entry(index, cu, currency, tipo, product) -> tuple[dict | None, str | None]:
    block = index.get(FX_INDEX_KEY) if isinstance(index, dict) else None
    if not isinstance(block, dict):
        return None, None
    exact = (block.get("clients") or {}).get(_fx_key(cu, currency, tipo, product))
    if isinstance(exact, dict):
        source = "cliente_ajustado" if exact.get("elasticity_source") == "own" else "cliente_pool"
        return exact, source
    pool = (block.get("pools") or {}).get(_fx_pool_key(currency, tipo, product))
    if isinstance(pool, dict):
        return pool, "moneda_flujo"
    portfolio = block.get("portfolio")
    if isinstance(portfolio, dict):
        return portfolio, "cartera_divisas"
    return None, None


def _entry_value(entry, amount_usd) -> float | None:
    if not isinstance(entry, dict):
        return None
    try:
        amount = float(amount_usd)
        value = math.exp(
            entry["base"]
            + float(entry["elasticity"]) * (math.log(amount) - entry["ref_log_vol"])
        )
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) and value > 0 else None


def benchmark_details(index, cu, amount_usd, *, currency=None, tipo=None,
                      product="Spot") -> dict:
    """Benchmark y suficiencia de datos para una combinación cotizable."""
    code = currency_code(currency)
    if code == "USD" or str(product or "Spot").strip().lower() != "spot":
        entry = index.get(str(cu)) if isinstance(index, dict) else None
        value = _entry_value(entry, amount_usd)
        source = None
        if isinstance(entry, dict):
            source = "cliente_ajustado" if entry.get("elasticity_source") == "own" else "cliente_pool"
    else:
        entry, source = _fx_entry(index, cu, code, tipo, product)
        value = _entry_value(entry, amount_usd)
    n = int((entry or {}).get("n") or 0)
    confidence = "alta" if n >= 20 else "media" if n >= 8 else "baja"
    exact_source = source in {"cliente_ajustado", "cliente_pool"}
    sufficiency = "sufficient" if exact_source and n >= 8 else "limited" if exact_source else "fallback"
    return {
        "value": value,
        "source": source,
        "valid_operations": n,
        "effective_n": (entry or {}).get("effective_n"),
        "confidence": confidence,
        "data_sufficiency": sufficiency,
        "insufficient": sufficiency != "sufficient",
        "profile": dict((entry or {}).get("history_profile") or {}),
    }


def client_band(index, cu, amount_usd, *, currency=None, tipo=None,
                product="Spot") -> tuple[float, float] | None:
    """Banda reciente del cliente en bps, condicionada al monto cotizado."""
    if not isinstance(index, dict) or not index:
        return None
    if currency_code(currency) != "USD" and str(product or "Spot").strip().lower() == "spot":
        entry, _source = _fx_entry(index, cu, currency, tipo, product)
    else:
        entry = index.get(str(cu))
    if not isinstance(entry, dict):
        return None
    low, high = entry.get("band_lo_log"), entry.get("band_hi_log")
    if low is None or high is None:
        return None
    try:
        amount = float(amount_usd)
        if not math.isfinite(amount) or amount <= 0:
            return None
        shift = float(entry["elasticity"]) * (math.log(amount) - entry["ref_log_vol"])
        lo_bps, hi_bps = math.exp(low + shift), math.exp(high + shift)
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if not (math.isfinite(lo_bps) and math.isfinite(hi_bps)) or lo_bps <= 0 or hi_bps <= lo_bps:
        return None
    return lo_bps, hi_bps


def _trend_block(entry: dict, elasticity: float) -> dict:
    """Tendencia sobre el residuo ya limpio del efecto ticket.

    Sin residualizar, un cliente que empezó a operar tickets más chicos
    parecería estar abriéndose cuando su precio no se movió.
    """
    empty = {
        "direction": "sin_datos", "slope": None, "bps_per_month": None,
        "months": entry.get("span_months"), "n_ops": entry.get("n"),
        "confidence": _confidence(entry.get("n") or 0),
    }
    n = entry["n"]
    if n < config.TREND_MIN_TX or entry["span_months"] < config.TREND_MIN_SPAN_MONTHS:
        return empty

    resid = entry["_log_spread"] - float(elasticity) * (
        entry["_log_volume"] - entry["ref_log_vol"]
    )
    fit = _ols_slope(entry["_months"], resid, entry["_weights"])
    if fit is None:
        return empty
    slope, se = fit
    if not math.isfinite(slope):
        return empty

    tstat = abs(slope) / se if se and math.isfinite(se) and se > 0 else float("inf")
    if tstat < config.TREND_MIN_TSTAT:
        direction = "estable"
    else:
        direction = "abriéndose" if slope > 0 else "cerrándose"

    # Conversión exacta a bps por mes. La linealización exp(base)*slope no es
    # aceptable: en p99 (slope = 0.313) se equivoca un 17.4%, y la forma exacta
    # cuesta lo mismo de calcular.
    bps_per_month = math.exp(entry["base"]) * (math.exp(slope) - 1.0)

    return {
        "direction": direction,
        "slope": round(float(slope), 6),
        "bps_per_month": round(float(bps_per_month), 1),
        "months": entry["span_months"],
        "n_ops": n,
        "confidence": _confidence(n),
    }


def _confidence(n: int) -> str:
    if n >= 20:
        return "alta"
    if n >= 8:
        return "media"
    return "baja"


def benchmark_for(index, cu, amount_usd, *, currency=None, tipo=None,
                  product="Spot") -> float | None:
    """Benchmark del cliente para el monto cotizado, o ``None`` ante duda."""
    if not isinstance(index, dict) or not index:
        return None
    if currency_code(currency) != "USD" and str(product or "Spot").strip().lower() == "spot":
        entry, _source = _fx_entry(index, cu, currency, tipo, product)
    else:
        entry = index.get(str(cu))
    return _entry_value(entry, amount_usd)


def benchmark_source_for(index, cu, *, currency=None, tipo=None,
                         product="Spot") -> str | None:
    """Escalón de la cascada que aportaría este índice, o ``None``."""
    if not isinstance(index, dict):
        return None
    if currency_code(currency) != "USD" and str(product or "Spot").strip().lower() == "spot":
        _entry, source = _fx_entry(index, cu, currency, tipo, product)
        return source
    entry = index.get(str(cu))
    if not isinstance(entry, dict):
        return None
    return "cliente_ajustado" if entry.get("elasticity_source") == "own" else "cliente_pool"


def client_trend(index, cu, *, currency=None, tipo=None, product="Spot") -> dict:
    """Señal de display. NUNCA entra al cálculo del precio."""
    default = {
        "direction": "sin_datos", "slope": None, "bps_per_month": None,
        "months": None, "n_ops": None, "confidence": "baja",
    }
    if not isinstance(index, dict):
        return default
    if currency_code(currency) != "USD" and str(product or "Spot").strip().lower() == "spot":
        entry, _source = _fx_entry(index, cu, currency, tipo, product)
    else:
        entry = index.get(str(cu))
    if not isinstance(entry, dict):
        return default
    trend = entry.get("trend")
    return dict(trend) if isinstance(trend, dict) else default


def forward_opportunity(bank_profile, trend, current_product, benchmark_bps) -> dict | None:
    """Recomienda conversar un Forward ante una compresion fuerte.

    Es una senal comercial exclusiva de Banca Empresa. No cambia el spread ni
    selecciona el producto automaticamente: la mesa conserva la decision.
    """
    profile = unicodedata.normalize("NFKD", str(bank_profile or ""))
    profile = "".join(char for char in profile if not unicodedata.combining(char))
    if " ".join(profile.casefold().split()) != "banca empresa":
        return None
    if not isinstance(trend, dict) or trend.get("direction") != "cerrándose":
        return None
    if str(trend.get("confidence") or "").casefold() not in {"media", "alta"}:
        return None

    try:
        monthly_move = float(trend.get("bps_per_month"))
        benchmark = float(benchmark_bps)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(monthly_move) and monthly_move < 0):
        return None
    if not (math.isfinite(benchmark) and benchmark > 0):
        return None

    compression = abs(monthly_move)
    relative = compression / benchmark
    if (compression < float(config.FORWARD_COMPRESSION_MIN_BPS_PER_MONTH)
            or relative < float(config.FORWARD_COMPRESSION_MIN_RELATIVE)):
        return None

    already_forward = str(current_product or "").strip().casefold() == "forward"
    action = "keep" if already_forward else "switch"
    verb = "Prioriza cerrar este Forward" if already_forward else "Evalúa ofrecer un Forward"
    return {
        "code": "forward_spread_compression",
        "product": "Forward",
        "action": action,
        "title": "Oportunidad de cobertura con Forward",
        "message": (
            f"El spread del cliente se comprime {compression:.1f} bps/mes "
            f"({relative:.0%} de su benchmark). {verb} para asegurar hoy sus "
            "condiciones de cobertura."
        ),
        "compressionBpsPerMonth": round(compression, 1),
        "compressionVsBenchmark": round(relative, 3),
        "thresholdBpsPerMonth": round(max(
            float(config.FORWARD_COMPRESSION_MIN_BPS_PER_MONTH),
            benchmark * float(config.FORWARD_COMPRESSION_MIN_RELATIVE),
        ), 1),
        "confidence": trend.get("confidence"),
    }
