"""USD/PEN volatility engine for the pricing engine and simulator.

Two layers:

1. **Realized** (backward-looking): daily realized volatility over the fetched
   history — the classic std of log returns, annualized.
2. **Forecast** (predictive, quant): next-day volatility projected with a
   GARCH(1,1) fit (variance targeting, MLE via scipy) and an EWMA
   (RiskMetrics λ=0.94) fallback. From the forecast we derive desk insights:
   expected daily move in points, a 95% TC range for today, and a vol trend.

Data (no API key needed): free currency-api CDN history, one snapshot per day,
fetched in parallel and cached. Weekends are dropped (FX is static → zero
returns would bias the estimate down). When a market-data API key becomes
available, set HE_VOL_API_KEY (or legacy KYO_VOL_API_KEY / TWELVE_DATA_API_KEY)
and plug the provider into `_provider_history` — everything downstream stays
the same.

Outputs are deliberately desk-friendly:
  regime          Estable · Normal · Volátil · Alta volatilidad · Crisis
                  (classified on the FORECAST vol when available)
  volPremiumBps   additive spread premium the engine applies to the benchmark
"""

from __future__ import annotations

import math
import os
import ssl
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import json

HTTP_TIMEOUT = 6
HISTORY_DAYS = 90           # calendar days fetched (≈62 trading points — enough for GARCH)
CACHE_TTL_SECONDS = 6 * 3600
PIP = 0.0001                # 1 punto de mesa sobre el TC USD/PEN
EWMA_LAMBDA = 0.94          # RiskMetrics
GARCH_MIN_RETURNS = 40      # below this the GARCH fit is noise — use EWMA

_CACHE: dict = {"t": 0.0, "ctx": None}

# Annualized vol (%) thresholds → (regime, additive premium in bps).
REGIMES = [
    (5.0, "Estable", 0),
    (8.0, "Normal", 1),
    (12.0, "Volátil", 3),
    (20.0, "Alta volatilidad", 6),
    (float("inf"), "Crisis", 12),
]


def _ssl_context():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        try:
            return ssl.create_default_context()
        except Exception:
            return None


def regime_for_annualized(annualized_pct: float) -> tuple[str, int]:
    for ceiling, name, premium in REGIMES:
        if annualized_pct < ceiling:
            return name, premium
    return "Crisis", 12


def _weekday_rates(history: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """Ordered (iso_date, rate) keeping only trading days (Mon-Fri)."""
    rates = []
    for d, r in (history or []):
        if not r:
            continue
        try:
            if date.fromisoformat(str(d)[:10]).weekday() >= 5:
                continue
        except ValueError:
            pass
        rates.append((str(d), float(r)))
    rates.sort(key=lambda x: x[0])
    return rates


def _log_returns(rates: list[tuple[str, float]]) -> list[float]:
    out = []
    for (_, prev), (_, cur) in zip(rates, rates[1:]):
        if prev > 0 and cur > 0:
            out.append(math.log(cur / prev))
    return out


def _ewma_variance(returns: list[float], lam: float = EWMA_LAMBDA) -> float:
    """RiskMetrics EWMA next-day variance forecast."""
    var = returns[0] ** 2 or 1e-10
    for r in returns[1:]:
        var = lam * var + (1.0 - lam) * r * r
    return var


def _fit_garch11(returns: list[float]) -> dict | None:
    """GARCH(1,1) con variance targeting: ω = σ²_LR·(1−α−β); MLE sobre (α, β).
    Devuelve el pronóstico de varianza a 1 día, o None si el ajuste no es sano.

    Detalles numéricos importantes:
    - Los retornos se ESTANDARIZAN (var≈1) antes del fit — con varianzas ~1e-6 el
      optimizador pierde precisión.
    - En la verosimilitud, cada retorno se evalúa contra la varianza predicha con
      el PASADO y recién después se actualiza σ² — actualizar primero deja que el
      modelo "vea" el dato que debe predecir y sesga α hacia arriba.
    - Nelder-Mead (sin gradiente): en esta superficie el line search de L-BFGS-B
      termina de forma anormal; con 2 parámetros el simplex es robusto y barato.
    """
    n = len(returns)
    if n < GARCH_MIN_RETURNS:
        return None
    try:
        import numpy as np
        from scipy.optimize import minimize

        r = np.asarray(returns, dtype=float)
        var_lr = float(np.var(r)) or 1e-10
        z = r / math.sqrt(var_lr)

        def neg_loglik(params):
            a, b = params
            omega = 1.0 - a - b
            if omega <= 0 or not (0.005 <= a <= 0.40) or not (0.30 <= b <= 0.98):
                return 1e9
            s2, ll = 1.0, 0.0
            for x in z:
                ll += math.log(s2) + (x * x) / s2
                s2 = omega + a * x * x + b * s2
                if s2 <= 1e-12:
                    return 1e9
            return 0.5 * ll

        fit = minimize(neg_loglik, x0=[0.08, 0.88], method="Nelder-Mead",
                       options={"xatol": 1e-4, "fatol": 1e-6, "maxiter": 400})
        a, b = float(fit.x[0]), float(fit.x[1])
        persistence = a + b
        if not fit.success or persistence >= 0.999 or neg_loglik(fit.x) >= 1e9:
            return None
        # Filtro final: tras consumir todos los retornos, s2 ES el pronóstico a
        # 1 día (en unidades estandarizadas) — se des-estandariza con var_lr.
        omega = 1.0 - persistence
        s2 = 1.0
        for x in z:
            s2 = omega + a * x * x + b * s2
        forecast_var = float(s2) * var_lr
        return {
            "alpha": round(a, 4), "beta": round(b, 4),
            "persistence": round(persistence, 4),
            "longRunAnnualizedPct": round(math.sqrt(var_lr) * math.sqrt(252) * 100, 2),
            "forecastVariance": forecast_var,
        }
    except Exception:
        return None


def compute_vol_forecast(rates: list[tuple[str, float]]) -> dict:
    """Pronóstico quant de vol a 1 día + insights de mesa. Puro y testeable.
    `rates`: (iso_date, rate) ya filtrados a días hábiles y ordenados."""
    returns = _log_returns(rates)
    if len(returns) < 10:
        return {"available": False, "reason": "Retornos insuficientes para el pronóstico."}

    spot = rates[-1][1]
    garch = _fit_garch11(returns)
    ewma_var = _ewma_variance(returns)
    if garch is not None:
        model, forecast_var = "GARCH(1,1)", garch["forecastVariance"]
    else:
        model, forecast_var = f"EWMA(λ={EWMA_LAMBDA})", ewma_var
    daily = math.sqrt(forecast_var)

    # Tendencia: vol reciente (EWMA) vs vol de toda la ventana.
    full_var = sum(x * x for x in returns) / len(returns)
    ratio = math.sqrt(ewma_var / full_var) if full_var > 0 else 1.0
    trend = "subiendo" if ratio > 1.15 else "bajando" if ratio < 0.87 else "estable"

    move = spot * daily                      # movimiento 1σ esperado hoy, en PEN
    z95 = 1.645
    return {
        "available": True,
        "model": model,
        "forecastDailyVolPct": round(daily * 100, 3),
        "forecastAnnualizedPct": round(daily * math.sqrt(252) * 100, 2),
        "expectedDailyMovePips": round(move / PIP, 1),
        "tcRange95": {"low": round(spot - z95 * move, 4), "high": round(spot + z95 * move, 4)},
        "volTrend": trend,
        "spot": round(spot, 4),
        "garch": {k: v for k, v in (garch or {}).items() if k != "forecastVariance"} or None,
    }


def compute_vol_stats(history: list[tuple[str, float]]) -> dict:
    """Realized + forecast volatility from (date, rate) daily closes. Pure, testable.
    El régimen (y la prima en bps) se clasifica sobre el PRONÓSTICO cuando está
    disponible — el pricing debe reaccionar a la vol esperada, no solo a la pasada."""
    rates = _weekday_rates(history)
    if len(rates) < 5:
        return {"available": False, "reason": "Historia diaria insuficiente.",
                "history": rates, "dailyVolPct": None, "annualizedVolPct": None,
                "regime": "No disponible", "volPremiumBps": 0, "forecast": None}

    rets = _log_returns(rates)
    if len(rets) < 4:
        return {"available": False, "reason": "Retornos insuficientes.",
                "history": rates, "dailyVolPct": None, "annualizedVolPct": None,
                "regime": "No disponible", "volPremiumBps": 0, "forecast": None}

    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / len(rets)
    daily = math.sqrt(var) * 100.0
    annualized = daily * math.sqrt(252)

    forecast = compute_vol_forecast(rates)
    regime_vol = forecast["forecastAnnualizedPct"] if forecast.get("available") else annualized
    regime, premium = regime_for_annualized(regime_vol)
    return {
        "available": True,
        "dailyVolPct": round(daily, 3),
        "annualizedVolPct": round(annualized, 2),
        "regime": regime,
        "volPremiumBps": premium,
        "points": len(rates),
        "forecast": forecast if forecast.get("available") else None,
        "history": [{"date": d, "rate": r} for d, r in rates],
    }


def _fetch_day(day: date) -> tuple[str, float] | None:
    iso = day.isoformat()
    urls = [
        f"https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{iso}/v1/currencies/usd.json",
        f"https://{iso}.currency-api.pages.dev/v1/currencies/usd.json",
    ]
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "HumanEdge-vol/1.0"})
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT, context=_ssl_context()) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            pen = (data.get("usd") or {}).get("pen")
            if pen:
                return iso, float(pen)
        except Exception:
            continue
    return None


def _free_history(days: int = HISTORY_DAYS) -> list[tuple[str, float]]:
    today = date.today()
    targets = [today - timedelta(days=i) for i in range(1, days + 1)]
    out: list[tuple[str, float]] = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        for res in pool.map(_fetch_day, targets):
            if res:
                out.append(res)
    return out


def _provider_history(days: int = HISTORY_DAYS) -> list[tuple[str, float]] | None:
    """Future paid/keyed provider hook (e.g. Twelve Data daily series). Returns
    None until HE_VOL_API_KEY / KYO_VOL_API_KEY / TWELVE_DATA_API_KEY is configured AND a
    provider implementation is wired here."""
    key = os.environ.get("HE_VOL_API_KEY") or os.environ.get("KYO_VOL_API_KEY") or os.environ.get("TWELVE_DATA_API_KEY")
    if not key:
        return None
    # TODO(api-key): implement provider fetch (daily USD/PEN closes) when the
    # key arrives; shape must be [(iso_date, rate), ...].
    return None


def invalidate_cache() -> None:
    """Fuerza recálculo en la próxima consulta (p.ej. tras subir intradía nuevo)."""
    _CACHE["t"], _CACHE["ctx"] = 0.0, None


# Máxima antigüedad de la última barra Bloomberg para considerarla fuente
# primaria (días calendario). Más vieja → se avisa y se cae al CDN diario.
BLOOMBERG_MAX_AGE_DAYS = 7
BLOOMBERG_MIN_DAYS = 15


def _bloomberg_context() -> dict | None:
    """Contexto de vol desde las barras intradía Bloomberg persistidas (si hay).
    RV diaria desde retornos 1-min + pronóstico HAR-RV + perfil horario.
    Devuelve None si no hay data suficiente o está muy vieja."""
    from kyo.market.application import intraday as iq
    from kyo.market.infrastructure import intraday_repository as bars_repo
    from kyo.shared.infrastructure.database import connection_scope

    with connection_scope() as conn:
        bars = bars_repo.load_bars(conn)
    if bars.empty:
        return None

    daily = iq.daily_realized_vol(bars)
    if len(daily) < BLOOMBERG_MIN_DAYS:
        return None
    last_day = daily["date"].iloc[-1]
    age_days = (date.today() - last_day).days
    if age_days > BLOOMBERG_MAX_AGE_DAYS * 4:      # más de ~1 mes vieja: inservible
        return None

    forecast = iq.har_forecast(daily)
    if not forecast.get("available"):
        return None

    spot = float(daily["close"].iloc[-1])
    daily_vol = forecast["forecastDailyVolPct"] / 100.0
    move = spot * daily_vol
    z95 = 1.645
    profile = iq.hour_profile(bars)

    realized_daily = float(daily["vol_daily"].tail(30).mean())
    regime, premium = regime_for_annualized(forecast["forecastAnnualizedPct"])
    model_label = f"{forecast['model']} (Bloomberg 1-min)"
    ctx = {
        "available": True,
        "dailyVolPct": round(realized_daily * 100, 3),
        "annualizedVolPct": round(realized_daily * math.sqrt(252) * 100, 2),
        "regime": regime,
        "volPremiumBps": premium,
        "points": int(len(daily)),
        "forecast": {
            "available": True,
            "model": model_label,
            "forecastDailyVolPct": forecast["forecastDailyVolPct"],
            "forecastAnnualizedPct": forecast["forecastAnnualizedPct"],
            "expectedDailyMovePips": round(move / PIP, 1),
            "tcRange95": {"low": round(spot - z95 * move, 4), "high": round(spot + z95 * move, 4)},
            "volTrend": forecast["volTrend"],
            "spot": round(spot, 4),
            "garch": None,
            "harR2": forecast.get("harR2"),
            "peakHoursLabel": profile.get("peakLabel"),
            "peakHoursSharePct": profile.get("peakSharePct"),
        },
        "hourProfile": profile.get("hours") or [],
        "source": "Bloomberg intradía (BQuant, 1-min)",
        "history": [],
    }
    if age_days > BLOOMBERG_MAX_AGE_DAYS:
        ctx["warnings"] = [f"La serie intradía tiene {age_days} días de antigüedad — sube un export más reciente."]
    return ctx


def get_vol_context(use_cache: bool = True) -> dict:
    """Cached USD/PEN volatility context. Never raises.

    Prioridad de fuentes: barras intradía Bloomberg subidas por el trader
    (RV + HAR-RV) → proveedor con API key → CDN diario (GARCH/EWMA)."""
    if use_cache and _CACHE["ctx"] and (time.time() - _CACHE["t"]) < CACHE_TTL_SECONDS:
        return _CACHE["ctx"]
    ctx = None
    try:
        ctx = _bloomberg_context()
    except Exception:
        ctx = None    # sin DB conectada o data corrupta → seguir la cascada
    if ctx is None:
        try:
            history = _provider_history()
            source = "proveedor (API key)" if history else "currency-api (CDN, diario)"
            if not history:
                history = _free_history()
            ctx = compute_vol_stats(history)
            ctx["source"] = source
            ctx["keyConfigured"] = bool(os.environ.get("HE_VOL_API_KEY") or os.environ.get("KYO_VOL_API_KEY") or os.environ.get("TWELVE_DATA_API_KEY"))
        except Exception as exc:
            ctx = {"available": False, "reason": repr(exc), "regime": "No disponible",
                   "volPremiumBps": 0, "dailyVolPct": None, "annualizedVolPct": None,
                   "source": "error", "keyConfigured": False}
    _CACHE["t"], _CACHE["ctx"] = time.time(), ctx
    return ctx

