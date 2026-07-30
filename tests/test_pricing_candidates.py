"""Tests de la grilla de candidatos de spread por cliente."""
from __future__ import annotations

from kyo.pricing.domain.constants import SPREAD_CANDIDATES, spread_candidates


def test_sin_perfil_ni_benchmark_usa_grilla_por_defecto():
    grid = spread_candidates(profile={}, benchmark=None)
    assert grid == SPREAD_CANDIDATES


def test_cliente_rango_alto_recibe_candidatos_altos():
    # Cliente con historial ~120 bps: la grilla debe rodear su nivel, no topar en 80.
    profile = {"total_transactions": 40, "min_spread": 90.0,
               "max_spread": 160.0, "spread_std": 20.0, "median_spread": 120.0}
    grid = spread_candidates(profile=profile, benchmark=120.0)
    assert max(grid) > 80          # ya no topa en 80
    assert any(g >= 120 for g in grid)
    assert min(grid) >= 3.0        # respeta piso


def test_cliente_pocas_tx_usa_multiplos_del_benchmark():
    profile = {"total_transactions": 3, "median_spread": 15.0}
    grid = spread_candidates(profile=profile, benchmark=15.0)
    # rango aprox 0.5x..2.5x del benchmark
    assert min(grid) <= 8
    assert max(grid) >= 30
    assert max(grid) <= 400.0      # respeta techo


def test_respeta_piso_y_techo_global():
    profile = {"total_transactions": 40, "min_spread": 0.1,
               "max_spread": 999.0, "spread_std": 300.0, "median_spread": 500.0}
    grid = spread_candidates(profile=profile, benchmark=500.0)
    assert min(grid) >= 3.0
    assert max(grid) <= 400.0


def test_grilla_ordenada_y_sin_duplicados():
    profile = {"total_transactions": 40, "min_spread": 10.0,
               "max_spread": 30.0, "spread_std": 5.0, "median_spread": 20.0}
    grid = spread_candidates(profile=profile, benchmark=20.0)
    assert list(grid) == sorted(grid)
    assert len(grid) == len(set(grid))


from kyo.pricing.domain.service import generate_spread_scenarios, recommend_spread


def test_escenarios_cliente_rango_alto_incluyen_spread_alto():
    profile = {"total_transactions": 40, "min_spread": 90.0,
               "max_spread": 160.0, "spread_std": 20.0, "median_spread": 120.0}
    offer = {"amount_usd": 1_000_000, "product": "Spot"}
    scenarios = generate_spread_scenarios(profile, offer, benchmark_spread=120.0)
    spreads = [s["spread"] for s in scenarios]
    assert max(spreads) > 80
    assert all(s["spread"] >= 3.0 for s in scenarios)


def test_cliente_rango_alto_no_recomienda_muy_por_debajo():
    profile = {"total_transactions": 40, "min_spread": 90.0, "max_spread": 160.0,
               "spread_std": 20.0, "median_spread": 120.0,
               "relationship_depth_score": 3.0, "price_sensitivity_proxy": 3.0}
    offer = {"amount_usd": 1_000_000, "product": "Spot"}
    rec = recommend_spread(profile, offer, benchmark_spread=120.0)
    # No debe recomendar por debajo de la mitad del benchmark del cliente.
    assert rec["spread"] >= 60.0
