"""USD/PEN volatility engine for the pricing engine and simulator.

Today (no API key): daily realized volatility from the free, no-key
currency-api CDN history (one snapshot per day, fetched in parallel and
cached). When a market-data API key becomes available, set HE_VOL_API_KEY
(or legacy KYO_VOL_API_KEY / TWELVE_DATA_API_KEY) and plug the provider into `_provider_history` —
everything downstream (regime, premium, pricing) stays the same.

Outputs are deliberately desk-friendly:
  regime          Estable · Normal · Volátil · Alta volatilidad · Crisis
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
HISTORY_DAYS = 32           # calendar days fetched (≈22 trading points)
CACHE_TTL_SECONDS = 6 * 3600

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


def compute_vol_stats(history: list[tuple[str, float]]) -> dict:
    """Realized volatility from (date, rate) daily closes. Pure, testable."""
    rates = [(d, float(r)) for d, r in (history or []) if r]
    rates.sort(key=lambda x: x[0])
    if len(rates) < 5:
        return {"available": False, "reason": "Historia diaria insuficiente.",
                "history": rates, "dailyVolPct": None, "annualizedVolPct": None,
                "regime": "No disponible", "volPremiumBps": 0}

    rets = []
    for (_, prev), (_, cur) in zip(rates, rates[1:]):
        if prev > 0 and cur > 0:
            rets.append(math.log(cur / prev))
    if len(rets) < 4:
        return {"available": False, "reason": "Retornos insuficientes.",
                "history": rates, "dailyVolPct": None, "annualizedVolPct": None,
                "regime": "No disponible", "volPremiumBps": 0}

    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / len(rets)
    daily = math.sqrt(var) * 100.0
    annualized = daily * math.sqrt(252)
    regime, premium = regime_for_annualized(annualized)
    return {
        "available": True,
        "dailyVolPct": round(daily, 3),
        "annualizedVolPct": round(annualized, 2),
        "regime": regime,
        "volPremiumBps": premium,
        "points": len(rates),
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


def get_vol_context(use_cache: bool = True) -> dict:
    """Cached USD/PEN volatility context. Never raises."""
    if use_cache and _CACHE["ctx"] and (time.time() - _CACHE["t"]) < CACHE_TTL_SECONDS:
        return _CACHE["ctx"]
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

