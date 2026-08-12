"""Tests de la grilla de candidatos de spread por cliente."""
from __future__ import annotations

import math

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
    assert min(grid) >= 90.0       # respeta el minimo historico


def test_cliente_pocas_tx_usa_multiplos_del_benchmark():
    profile = {"total_transactions": 3, "median_spread": 15.0}
    grid = spread_candidates(profile=profile, benchmark=15.0)
    # rango aprox 0.5x..2.5x del benchmark
    assert min(grid) <= 8
    assert max(grid) >= 30
    assert max(grid) <= 400.0      # respeta techo


def test_respeta_piso_y_techo_global():
    from kyo import settings as _config

    profile = {"total_transactions": 40, "min_spread": 0.1,
               "max_spread": 999.0, "spread_std": 300.0, "median_spread": 500.0}
    grid = spread_candidates(profile=profile, benchmark=500.0)
    assert min(grid) >= 3.0
    # El techo global pasó de 400 a 10,000 bps: es un control de errores de
    # captura, no una política de precio. El techo real lo fija el cliente.
    assert max(grid) <= _config.SPREAD_CEIL_BPS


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


def test_cliente_rango_alto_recomienda_dentro_del_historial_y_con_cierre():
    profile = {"total_transactions": 40, "min_spread": 90.0, "max_spread": 160.0,
               "spread_std": 20.0, "median_spread": 120.0,
               "relationship_depth_score": 3.0, "price_sensitivity_proxy": 3.0}
    offer = {"amount_usd": 1_000_000, "product": "Spot"}
    rec = recommend_spread(profile, offer, benchmark_spread=120.0)
    assert rec["spread"] >= profile["min_spread"]
    assert rec["probability"] >= 0.66


def test_recomendado_maximiza_rof_sostenible_sobre_promedio():
    from kyo.pricing.domain.service import recommend_from_scenarios

    profile = {"min_spread": 70.0, "avg_spread": 100.0,
               "median_spread": 95.0, "total_transactions": 30}
    scenarios = [
        {"spread": 90.0, "probability": 0.90, "expected_revenue": 81.0},
        {"spread": 100.0, "probability": 0.72, "expected_revenue": 72.0},
        {"spread": 110.0, "probability": 0.66, "expected_revenue": 72.6},
        {"spread": 120.0, "probability": 0.58, "expected_revenue": 69.6},
    ]

    rec = recommend_from_scenarios(profile, {}, 95.0, scenarios)

    assert rec["spread"] == 90.0


def test_cliente_en_riesgo_puede_bajar_del_promedio_sin_bajar_del_minimo():
    from kyo.pricing.domain.service import recommend_from_scenarios

    profile = {"min_spread": 70.0, "avg_spread": 100.0,
               "median_spread": 95.0, "total_transactions": 30}
    scenarios = [
        {"spread": 70.0, "probability": 0.85, "expected_revenue": 59.5},
        {"spread": 80.0, "probability": 0.75, "expected_revenue": 60.0},
        {"spread": 100.0, "probability": 0.55, "expected_revenue": 55.0},
    ]

    normal = recommend_from_scenarios(profile, {}, 95.0, scenarios)
    reactivation = recommend_from_scenarios(
        profile, {"client_at_risk": True}, 95.0, scenarios,
    )

    assert normal["spread"] == 80.0
    assert reactivation["spread"] == 80.0
    assert reactivation["spread"] >= profile["min_spread"]


def test_sin_precio_sostenible_elige_el_mas_aceptable_cerca_del_promedio():
    from kyo.pricing.domain.service import recommend_from_scenarios

    profile = {"min_spread": 60.0, "avg_spread": 100.0,
               "median_spread": 95.0, "total_transactions": 30}
    scenarios = [
        {"spread": 100.0, "probability": 0.55, "expected_revenue": 55.0},
        {"spread": 130.0, "probability": 0.30, "expected_revenue": 39.0},
        {"spread": 300.0, "probability": 0.05, "expected_revenue": 15.0},
    ]

    rec = recommend_from_scenarios(profile, {}, 95.0, scenarios)

    assert rec["spread"] == 100.0


def test_grilla_nunca_baja_del_minimo_historico():
    profile = {"total_transactions": 40, "min_spread": 100.0,
               "max_spread": 198.2, "spread_std": 49.0,
               "median_spread": 149.1}

    assert min(spread_candidates(profile, 149.1)) >= 100.0
    assert min(spread_candidates(profile, 149.1, (120.0, 180.0))) >= 100.0


# --- Grilla adaptativa: casos 9-12 del diseño de benchmark ----------------

from kyo import settings as config
from kyo.pricing.domain.constants import _round_grid


def test_cliente_rango_alto_obtiene_grilla_completa_sin_pegarse_al_techo():
    """Caso 9: antes este cliente colapsaba a un solo candidato en 400 bps."""
    profile = {"total_transactions": 40, "min_spread": 3480.0,
               "max_spread": 7250.0, "spread_std": 900.0, "median_spread": 5200.0}
    grid = spread_candidates(profile, benchmark=5200.0)

    assert len(grid) == config.SPREAD_GRID_POINTS
    assert len(set(grid)) == len(grid)
    assert max(grid) > 400.0
    assert sum(1 for value in grid if value == 400.0) == 0


def test_ningun_candidato_queda_bajo_el_piso_tras_redondear():
    """Caso 10: con pasos grandes, redondear antes de acotar producía 0 bps."""
    grid = _round_grid([3.0, 500.0, 1000.0, 2000.0, 4000.0])
    assert min(grid) >= config.SPREAD_FLOOR_BPS
    assert all(value <= config.SPREAD_CEIL_BPS for value in grid)

    profile = {"total_transactions": 40, "min_spread": 3.0,
               "max_spread": 6800.0, "spread_std": 1200.0}
    grid = spread_candidates(profile, benchmark=400.0)
    assert min(grid) >= config.SPREAD_FLOOR_BPS


def test_cliente_rango_bajo_conserva_el_caracter_de_su_grilla():
    """Caso 11: un paso grueso no debe aplastar a los clientes estrechos."""
    profile = {"total_transactions": 40, "min_spread": 8.0,
               "max_spread": 24.0, "spread_std": 3.0}
    grid = spread_candidates(profile, benchmark=16.0)

    assert len(grid) >= 10
    assert min(grid) >= config.SPREAD_FLOOR_BPS
    assert max(grid) <= 30.0
    # El paso fino sigue disponible para rangos estrechos.
    assert min(round(b - a, 6) for a, b in zip(grid, grid[1:])) <= 2.5


def test_la_grilla_usa_la_maxima_resolucion_entera():
    """Caso 12: el bps entero es la unidad de cotización y la resolución tope.

    Agrupar a pasos gruesos (5, 25, 250...) clavaba al recomendado en múltiplos
    y restaba precisión justo en el rango donde más se cotiza.
    """
    n = config.SPREAD_GRID_POINTS
    for lo, hi in [(8.0, 24.0), (90.0, 160.0), (40.0, 70.0), (3480.0, 7250.0)]:
        grid = _round_grid(_linspace_for_test(lo, hi, n))
        raw = (hi - lo) / (n - 1)
        pasos = [round(b - a, 6) for a, b in zip(grid, grid[1:])]
        # Ningún salto excede el crudo redondeado: no se agrupa de más.
        assert max(pasos) <= math.ceil(raw), (lo, hi, pasos)
        # Un rango que admite 13 enteros distintos entrega 13 candidatos.
        if hi - lo >= n:
            assert len(grid) == n, (lo, hi, grid)


def test_rango_medio_no_queda_clavado_a_multiplos_de_cinco():
    """Regresión: el cliente 90–160 perdió resolución al agrupar a paso 5."""
    profile = {"total_transactions": 40, "min_spread": 90.0,
               "max_spread": 160.0, "spread_std": 20.0}
    grid = spread_candidates(profile, benchmark=120.0)

    assert len(grid) == config.SPREAD_GRID_POINTS
    assert any(value % 5 != 0 for value in grid), grid


def _linspace_for_test(lo, hi, n):
    step = (hi - lo) / (n - 1)
    return [lo + step * i for i in range(n)]


# --- La mesa cotiza en bps enteros ---------------------------------------

def test_todos_los_candidatos_son_enteros():
    perfiles = [
        {"total_transactions": 40, "min_spread": 8.0, "max_spread": 24.0, "spread_std": 3.0},
        {"total_transactions": 40, "min_spread": 90.0, "max_spread": 160.0, "spread_std": 20.0},
        {"total_transactions": 40, "min_spread": 3480.0, "max_spread": 7250.0, "spread_std": 900.0},
        {"total_transactions": 40, "min_spread": 3.0, "max_spread": 6800.0, "spread_std": 1200.0},
        {"total_transactions": 2, "min_spread": 5.0, "max_spread": 9.0, "spread_std": 1.0},
    ]
    for profile in perfiles:
        for benchmark in (None, 7.0, 16.0, 123.4, 5200.0):
            for value in spread_candidates(profile, benchmark):
                assert float(value).is_integer(), (profile, benchmark, value)


def test_la_grilla_por_defecto_tambien_es_entera():
    assert all(float(value).is_integer() for value in SPREAD_CANDIDATES)
