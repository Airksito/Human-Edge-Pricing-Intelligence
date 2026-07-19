"""Tests del motor de pronóstico de volatilidad (GARCH/EWMA) del pricing."""

from __future__ import annotations

import random
from datetime import date, timedelta

from kyo.market.infrastructure.volatility_provider import (
    _weekday_rates,
    compute_vol_forecast,
    compute_vol_stats,
    regime_for_annualized,
)


def _history(days: int = 90, vol: float = 0.004, seed: int = 7) -> list[tuple[str, float]]:
    """Serie diaria sintética (incluye fines de semana, como la fuente real)."""
    random.seed(seed)
    rate = 3.75
    out = []
    d = date(2026, 1, 1)
    for _ in range(days):
        d += timedelta(days=1)
        rate *= 1 + random.gauss(0, vol)
        out.append((d.isoformat(), rate))
    return out


def test_forecast_available_with_enough_history():
    stats = compute_vol_stats(_history())
    assert stats["available"]
    f = stats["forecast"]
    assert f is not None and f["available"]
    assert f["model"].startswith(("GARCH", "EWMA"))
    assert f["forecastAnnualizedPct"] > 0
    assert f["expectedDailyMovePips"] > 0
    assert f["tcRange95"]["low"] < f["spot"] < f["tcRange95"]["high"]
    assert f["volTrend"] in ("subiendo", "bajando", "estable")


def test_regime_classified_on_forecast():
    stats = compute_vol_stats(_history())
    regime, premium = regime_for_annualized(stats["forecast"]["forecastAnnualizedPct"])
    assert stats["regime"] == regime
    assert stats["volPremiumBps"] == premium


def test_forecast_falls_back_with_short_history():
    f = compute_vol_forecast(_weekday_rates(_history(days=8)))
    assert not f["available"]


def test_weekends_dropped():
    rates = _weekday_rates(_history(days=30))
    assert rates, "la serie filtrada no debe quedar vacía"
    assert all(date.fromisoformat(d).weekday() < 5 for d, _ in rates)


def test_regime_thresholds():
    assert regime_for_annualized(3.0) == ("Estable", 0)
    assert regime_for_annualized(9.0) == ("Volátil", 3)
    assert regime_for_annualized(25.0) == ("Crisis", 12)


def test_garch_recupera_parametros_con_clustering():
    """Regresión del bug de timing en la verosimilitud: al actualizar σ² con el
    retorno actual antes de evaluarlo, el MLE inflaba α hasta el borde (0.35).
    Con el orden correcto, sobre datos GARCH simulados recupera los parámetros."""
    import math
    import numpy as np
    from kyo.market.infrastructure.volatility_provider import _fit_garch11

    rng = np.random.default_rng(11)
    true_a, true_b, omega = 0.12, 0.83, 2e-7
    sigma2 = omega / (1 - true_a - true_b)
    rets = []
    for _ in range(500):
        r = math.sqrt(sigma2) * rng.standard_normal()
        rets.append(r)
        sigma2 = omega + true_a * r * r + true_b * sigma2

    fit = _fit_garch11(rets)
    assert fit is not None
    assert abs(fit["alpha"] - true_a) < 0.08
    assert abs(fit["beta"] - true_b) < 0.15
    assert fit["persistence"] < 0.999
    assert fit["forecastVariance"] > 0
