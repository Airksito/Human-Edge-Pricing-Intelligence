"""Benchmark condicionado por ticket, ponderado por recencia y tendencia.

Cubre los casos 1-8 del diseño en
``docs/superpowers/specs/2026-08-07-cotizador-benchmark-ticket-recencia-design.md``.
"""

from __future__ import annotations

import math

import pandas as pd
import pytest

from kyo import settings as config
from kyo.pricing.application.benchmark import (
    build_benchmark_index,
    benchmark_for,
    client_trend,
    forward_opportunity,
    weighted_median,
)


REFERENCE = pd.Timestamp("2026-06-30")


def _rows(cu: str, entries, *, moneda="USD/PEN"):
    """entries = [(meses_atras, spread_bps, volumen_usd), ...]"""
    return [
        {
            "cu": cu,
            "moneda": moneda,
            "spread": spread,
            "volumen_usd": volume,
            "fecha_laboral": REFERENCE - pd.Timedelta(days=round(months * 30.4)),
        }
        for months, spread, volume in entries
    ]


def _frame(*groups):
    rows = [row for group in groups for row in group]
    return pd.DataFrame(rows)


# --- Caso 1: entradas vacías o basura ------------------------------------

@pytest.mark.parametrize("bad", [
    None,
    pd.DataFrame(),
    pd.DataFrame({"cu": ["1"], "spread": ["x"], "volumen_usd": [None]}),
    "no soy un DataFrame",
    pd.DataFrame({"nada": [1, 2, 3]}),
])
def test_indice_invalido_devuelve_dict_vacio_sin_lanzar(bad):
    assert build_benchmark_index(bad) == {}


def test_benchmark_for_sobre_indice_vacio_devuelve_none():
    assert benchmark_for({}, "123", 100_000) is None
    assert benchmark_for(None, "123", 100_000) is None


def test_benchmark_for_con_monto_invalido_devuelve_none():
    df = _frame(_rows("A", [(i * 0.5, 100 + i, 10_000 * (i + 1)) for i in range(12)]))
    index = build_benchmark_index(df)
    for amount in (0, -5, None, float("nan"), "hola"):
        assert benchmark_for(index, "A", amount) is None


# --- Caso 2: recencia -----------------------------------------------------

def test_recencia_pondera_la_historia_mas_nueva():
    """Mismos spreads, orden temporal invertido: quien cotiza bajo ahora
    obtiene un ``base`` menor."""
    spreads = [100, 100, 100, 100, 100, 100, 300, 300, 300, 300, 300, 300]
    volume = 100_000

    # A: los 300 son antiguos, los 100 recientes.
    a = _rows("A", [(11 - i, spread, volume) for i, spread in enumerate(spreads[::-1])])
    # B: los 100 son antiguos, los 300 recientes.
    b = _rows("B", [(11 - i, spread, volume) for i, spread in enumerate(spreads)])

    index = build_benchmark_index(_frame(a, b))
    assert index["A"]["base"] < index["B"]["base"]

    bench_a = benchmark_for(index, "A", volume)
    bench_b = benchmark_for(index, "B", volume)
    assert bench_a < bench_b


# --- Caso 3: condicionamiento por ticket ----------------------------------

def test_ticket_pequeno_paga_mas_que_ticket_grande():
    entries = []
    for i in range(16):
        volume = 5_000 * (2 ** (i % 8))
        spread = 800 * (volume / 5_000) ** -0.30
        entries.append((i * 0.4, spread, volume))
    index = build_benchmark_index(_frame(_rows("A", entries)))

    assert index["A"]["elasticity"] < 0
    assert benchmark_for(index, "A", 5_000) > benchmark_for(index, "A", 500_000)


# --- Caso 4: shrinkage ----------------------------------------------------

def test_cliente_con_pocas_operaciones_usa_elasticidad_pooled():
    entries = [(0.5, 300, 10_000), (1.5, 280, 50_000), (2.5, 260, 90_000)]
    index = build_benchmark_index(_frame(_rows("A", entries)))
    assert index["A"]["n"] == 3
    assert index["A"]["elasticity"] == pytest.approx(config.BENCH_ELASTICITY_POOL)
    assert index["A"]["elasticity_source"] == "pool"


def test_cliente_con_mucha_historia_recupera_su_propia_elasticidad():
    own = -0.60
    entries = []
    for i in range(100):
        volume = 5_000 * (2 ** (i % 10))
        spread = 900 * (volume / 5_000) ** own
        entries.append((i * 0.12, spread, volume))
    index = build_benchmark_index(_frame(_rows("A", entries)))

    assert index["A"]["elasticity_source"] == "own"
    # Con n=100 y K=10 el encogimiento hacia el pool es leve.
    assert index["A"]["elasticity"] == pytest.approx(own, abs=0.06)


# --- Caso 5: tendencia ----------------------------------------------------

def test_cliente_plano_es_estable():
    entries = [(i * 0.4, 250.0, 100_000) for i in range(20)]
    index = build_benchmark_index(_frame(_rows("A", entries)))
    assert client_trend(index, "A")["direction"] == "estable"


def test_cliente_que_se_abre_de_forma_consistente():
    # +12 bps por mes durante 8 meses, ticket constante.
    entries = [(8 - i * 0.4, 200.0 + i * 4.8, 100_000) for i in range(21)]
    index = build_benchmark_index(_frame(_rows("A", entries)))
    trend = client_trend(index, "A")
    assert trend["direction"] == "abriéndose"
    assert trend["bps_per_month"] > 0


def test_cliente_con_pocas_operaciones_no_tiene_tendencia():
    entries = [(i * 0.5, 200 + i * 10, 100_000) for i in range(5)]
    index = build_benchmark_index(_frame(_rows("A", entries)))
    trend = client_trend(index, "A")
    assert trend["direction"] == "sin_datos"
    assert trend["bps_per_month"] is None


def test_trend_de_cliente_desconocido_es_sin_datos():
    assert client_trend({}, "nadie")["direction"] == "sin_datos"


def test_banca_empresa_recomienda_forward_ante_compresion_fuerte():
    recommendation = forward_opportunity(
        "Banca Empresa",
        {"direction": "cerrándose", "bps_per_month": -2.0, "confidence": "alta"},
        "Spot",
        15.0,
    )

    assert recommendation["product"] == "Forward"
    assert recommendation["action"] == "switch"
    assert recommendation["compressionVsBenchmark"] == pytest.approx(2 / 15, abs=0.001)


@pytest.mark.parametrize("profile,trend", [
    ("Banca Corporativa", {"direction": "cerrándose", "bps_per_month": -2, "confidence": "alta"}),
    ("Banca Empresa", {"direction": "cerrándose", "bps_per_month": -0.9, "confidence": "alta"}),
    ("Banca Empresa", {"direction": "cerrándose", "bps_per_month": -2, "confidence": "baja"}),
    ("Banca Empresa", {"direction": "estable", "bps_per_month": -2, "confidence": "alta"}),
])
def test_forward_no_se_recomienda_fuera_de_la_puerta_comercial(profile, trend):
    assert forward_opportunity(profile, trend, "Spot", 15.0) is None


# --- Caso 6: regresión clave (residualización por ticket) -----------------

def test_spread_constante_con_tickets_decrecientes_es_estable_no_abriendose():
    """Sin residualizar por ticket este cliente parecería estar abriéndose:
    su spread no se mueve, solo encogió el ticket."""
    entries = []
    for i in range(24):
        months_ago = 9.0 - i * 0.38
        volume = 400_000 * (0.90 ** i)          # ticket decreciente en el tiempo
        entries.append((months_ago, 250.0, volume))
    index = build_benchmark_index(_frame(_rows("A", entries)))

    assert index["A"]["elasticity"] < 0        # el pool aporta pendiente negativa
    assert client_trend(index, "A")["direction"] == "estable"


# --- Caso 7: mediana ponderada -------------------------------------------

def test_mediana_ponderada_con_pesos_iguales_coincide_con_la_simple():
    values = [10.0, 20.0, 30.0, 40.0, 50.0]
    weights = [1.0] * 5
    assert weighted_median(values, weights) == 30.0


def test_mediana_ponderada_sin_interpolacion_devuelve_un_valor_observado():
    values = [10.0, 20.0, 30.0, 40.0]
    weights = [1.0, 1.0, 1.0, 1.0]
    # La mediana simple interpolaría 25.0. La convención acumulada devuelve el
    # primer valor que alcanza el 50% del peso, es decir un valor observado.
    assert weighted_median(values, weights) == 20.0


def test_peso_dominante_manda_sobre_el_resto():
    values = [10.0, 20.0, 30.0, 40.0, 50.0]
    weights = [0.01, 0.01, 0.01, 99.0, 0.01]
    assert weighted_median(values, weights) == 40.0


def test_mediana_ponderada_ignora_pesos_no_positivos():
    assert weighted_median([1.0, 2.0, 3.0], [0.0, 0.0, 0.0]) is None
    assert weighted_median([], []) is None


# --- Caso 8: conversión exacta de la tendencia ---------------------------

def test_conversion_de_pendiente_usa_la_forma_exacta():
    """Para slope ~ 0.3 la linealización se equivoca > 10%; el test las separa."""
    slope = 0.3
    entries = []
    for i in range(24):
        months_ago = 9.0 - i * 0.38
        spread = 200.0 * math.exp(slope * (9.0 - months_ago))
        entries.append((months_ago, spread, 100_000))
    index = build_benchmark_index(_frame(_rows("A", entries)))
    trend = client_trend(index, "A")

    assert trend["direction"] == "abriéndose"
    base = math.exp(index["A"]["base"])
    measured = trend["slope"]
    exact = base * (math.exp(measured) - 1)
    linear = base * measured

    assert abs(exact - linear) / exact > 0.10          # las dos difieren de veras
    assert trend["bps_per_month"] == pytest.approx(round(exact, 1), abs=0.15)
    assert trend["bps_per_month"] != pytest.approx(round(linear, 1), abs=0.15)


# --- Universo de filas ----------------------------------------------------

def test_el_indice_solo_agrega_usd_pen_con_spread_y_volumen_validos():
    good = _rows("A", [(i * 0.5, 200 + i, 50_000) for i in range(10)])
    noise = (
        _rows("A", [(1.0, 900, 50_000)], moneda="EUR/PEN")
        + _rows("A", [(1.0, 0, 50_000)])
        + _rows("A", [(1.0, 900, 0)])
    )
    index_clean = build_benchmark_index(_frame(good))
    index_noisy = build_benchmark_index(_frame(good, noise))
    assert index_noisy["A"]["n"] == index_clean["A"]["n"] == 10
    assert index_noisy["A"]["base"] == pytest.approx(index_clean["A"]["base"])


def test_cliente_bajo_el_minimo_no_entra_al_indice():
    index = build_benchmark_index(_frame(_rows("A", [(0.5, 200, 50_000)])))
    assert "A" not in index
    assert benchmark_for(index, "A", 50_000) is None


# --- Integración: casos 13-15 --------------------------------------------

def _pricing_client():
    import tempfile, pathlib
    from fastapi.testclient import TestClient
    from kyo.bootstrap import app
    from kyo.shared.infrastructure import database
    database.connect(pathlib.Path(tempfile.mkdtemp()) / "bench.db")
    return TestClient(app), database


def test_simulate_devuelve_benchmarks_distintos_por_monto():
    """Caso 13: el mismo cliente, dos montos, dos precios de referencia."""
    from kyo.shared.application.state import app_state

    entries = []
    for i in range(16):
        volume = 5_000 * (2 ** (i % 8))
        entries.append((i * 0.4, 800 * (volume / 5_000) ** -0.30, volume))
    index = build_benchmark_index(_frame(_rows("777", entries)))

    client, database = _pricing_client()
    previous = app_state.benchmark_index
    app_state.benchmark_index = index
    try:
        small = client.post("/api/pricing/simulate",
                            json={"cu": "777", "proposedSpread": 20, "amount": 5_000}).json()
        large = client.post("/api/pricing/simulate",
                            json={"cu": "777", "proposedSpread": 20, "amount": 500_000}).json()
        assert small["result"]["benchmark"] > large["result"]["benchmark"]
        assert small["benchmark_source"] == "cliente_ajustado"
        assert small["trend"]["direction"] in {
            "estable", "abriéndose", "cerrándose", "sin_datos",
        }
    finally:
        app_state.benchmark_index = previous
        database.close()


def test_sin_indice_el_comportamiento_es_el_actual():
    """Caso 15: sin `benchmark_index`, la cascada histórica manda."""
    from kyo.shared.application.state import app_state

    client, database = _pricing_client()
    previous = app_state.benchmark_index
    app_state.benchmark_index = None
    try:
        response = client.post(
            "/api/pricing/simulate",
            json={"cu": "sin-datos", "proposedSpread": 20, "amount": 100_000},
        ).json()
        assert response["ok"] is True
        assert response["benchmark_source"] == "fallback_default"
        assert response["trend"]["direction"] == "sin_datos"
    finally:
        app_state.benchmark_index = previous
        database.close()


# --- Muestra efectiva: el decay no debe degenerar en una sola observación ---

def test_pocas_operaciones_muy_separadas_no_entran_al_indice():
    """Regresión: 3 ops en 18 meses dejan casi todo el peso en la última.

    El benchmark dejaría de ser una mediana para ser "lo que pagó la última
    vez". Ese cliente debe bajar al escalón de mediana plana.
    """
    entries = [(18.0, 40.0, 100_000), (9.0, 30.0, 100_000), (0.2, 12.0, 100_000)]
    index = build_benchmark_index(_frame(_rows("A", entries)))
    assert "A" not in index
    assert benchmark_for(index, "A", 100_000) is None


def test_las_mismas_tres_operaciones_juntas_si_entran():
    """Contraste: mismo n, pero concentradas — el decay no las desbalancea.

    Con n=3 el máximo posible de muestra efectiva es 3, así que el umbral debe
    dejar pasar un grupo compacto; si no, exigir muestra efectiva equivaldría a
    subir el mínimo de operaciones.
    """
    entries = [(0.6, 40.0, 100_000), (0.4, 30.0, 100_000), (0.2, 12.0, 100_000)]
    index = build_benchmark_index(_frame(_rows("A", entries)))
    assert "A" in index
    assert index["A"]["effective_n"] >= config.BENCH_MIN_EFFECTIVE_N
    assert index["A"]["effective_n"] == pytest.approx(3.0, abs=0.05)


def test_el_indice_reporta_la_muestra_efectiva():
    entries = [(i * 0.3, 200.0 + i, 50_000 * (i + 1)) for i in range(20)]
    index = build_benchmark_index(_frame(_rows("A", entries)))
    entry = index["A"]
    assert entry["effective_n"] <= entry["n"]
    assert entry["effective_n"] >= config.BENCH_MIN_EFFECTIVE_N


def test_una_sola_operacion_no_puede_dominar_el_benchmark():
    """El caso patológico real: una op carga el 82% del peso."""
    entries = [(22.0, 60.0, 100_000), (11.0, 45.0, 100_000), (0.1, 15.0, 100_000)]
    index = build_benchmark_index(_frame(_rows("A", entries)))
    assert "A" not in index


# --- Banda del régimen reciente y piso defendible ------------------------

from kyo.pricing.application.benchmark import client_band
from kyo.pricing.domain.constants import spread_candidates


def _cliente_que_se_abre():
    # 24 ops en 9 meses: empieza en ~10 bps y termina en ~26.
    return [(9.0 - i * 0.38, 10.0 + i * 0.7, 100_000) for i in range(24)]


def _cliente_que_se_cierra():
    return [(9.0 - i * 0.38, 26.0 - i * 0.7, 100_000) for i in range(24)]


def test_la_banda_de_un_cliente_que_se_abre_queda_en_la_parte_alta():
    index = build_benchmark_index(_frame(_rows("A", _cliente_que_se_abre())))
    assert client_trend(index, "A")["direction"] == "abriéndose"
    lo, hi = client_band(index, "A", 100_000)

    spreads = [s for _, s, _ in _cliente_que_se_abre()]
    # La banda no arrastra el régimen viejo que el cliente ya abandonó.
    assert lo > min(spreads)
    assert hi > sum(spreads) / len(spreads)


def test_la_banda_de_un_cliente_que_se_cierra_queda_en_la_parte_baja():
    index = build_benchmark_index(_frame(_rows("A", _cliente_que_se_cierra())))
    assert client_trend(index, "A")["direction"] == "cerrándose"
    lo, hi = client_band(index, "A", 100_000)

    spreads = [s for _, s, _ in _cliente_que_se_cierra()]
    assert hi < max(spreads)
    assert lo < sum(spreads) / len(spreads)


def test_la_grilla_sigue_la_banda_en_vez_del_minmax_historico():
    entries = _cliente_que_se_abre()
    index = build_benchmark_index(_frame(_rows("A", entries)))
    band = client_band(index, "A", 100_000)

    spreads = [s for _, s, _ in entries]
    perfil = {
        "total_transactions": len(entries),
        "min_spread": min(spreads), "max_spread": max(spreads),
        "spread_std": 5.0,
    }
    historica = spread_candidates(perfil, 18.0)
    reciente = spread_candidates(perfil, 18.0, band)

    # Sugerir dentro de la apertura, no en la parte que el cliente dejó atrás.
    assert min(reciente) > min(historica)
    assert len(reciente) >= 10


def test_la_banda_se_ajusta_al_monto_cotizado():
    entries = []
    for i in range(16):
        volume = 5_000 * (2 ** (i % 8))
        entries.append((i * 0.4, 800 * (volume / 5_000) ** -0.30, volume))
    index = build_benchmark_index(_frame(_rows("A", entries)))
    chico = client_band(index, "A", 5_000)
    grande = client_band(index, "A", 500_000)
    assert chico[0] > grande[0] and chico[1] > grande[1]


def test_banda_invalida_no_rompe_la_grilla():
    perfil = {"total_transactions": 40, "min_spread": 8.0,
              "max_spread": 24.0, "spread_std": 3.0}
    base = spread_candidates(perfil, 16.0)
    for mala in [None, (0, 0), (10, 5), (float("nan"), 20), (-3, 10)]:
        assert spread_candidates(perfil, 16.0, mala) == base


def test_cliente_sin_indice_no_tiene_banda():
    assert client_band({}, "nadie", 100_000) is None
    assert client_band(None, "nadie", 100_000) is None
