"""Tests del modelo de aceptación híbrido (base / calibrado / ML)."""
from __future__ import annotations

from kyo.pricing.application.acceptance import (
    fit_acceptance_model, acceptance_probability, label_of,
)


def _profile(**kw):
    base = {"total_transactions": 30, "price_sensitivity_proxy": 3.0,
            "urgency_proxy_score": 3.0, "relationship_depth_score": 3.0,
            "median_spread": 20.0}
    base.update(kw)
    return base


def test_label_of_mapea_estados():
    assert label_of("aceptada") == 1
    assert label_of("ejecutado") == 1
    assert label_of("rechazada") == 0
    assert label_of("negociada") == 1
    assert label_of("pendiente") is None


def test_sin_datos_devuelve_modo_base():
    state = fit_acceptance_model(quotes=[], client_median_lookup={}, portfolio_median=20.0)
    assert state["mode"] == "heuristica_base"


def test_modo_base_reproduce_la_heuristica():
    from kyo.pricing.domain.service import calculate_acceptance_probability
    state = fit_acceptance_model(quotes=[], client_median_lookup={}, portfolio_median=20.0)
    prof = _profile()
    offer = {"proposed_spread": 25.0, "amount_usd": 1_000_000, "product": "Spot"}
    p_state = acceptance_probability(prof, offer, benchmark=20.0, model_state=state)
    p_base  = calculate_acceptance_probability(prof, offer, 20.0)
    assert abs(p_state - p_base) < 1e-9


def _labeled_quotes(n_accept, n_reject, cu="0000001"):
    """Rechazos concentrados en spreads altos, aceptaciones en bajos."""
    rows = []
    for i in range(n_accept):
        rows.append({"cu": cu, "spread": 12.0, "estado": "aceptada",
                     "volumen_usd": 1_000_000, "producto": "Spot", "tipo": "Compra"})
    for i in range(n_reject):
        rows.append({"cu": cu, "spread": 40.0, "estado": "rechazada",
                     "volumen_usd": 1_000_000, "producto": "Spot", "tipo": "Compra"})
    return rows


def test_calibrado_baja_prob_al_subir_spread():
    # 20 quotes etiquetadas -> modo calibrado (>=15, <60)
    quotes = _labeled_quotes(10, 10)
    state = fit_acceptance_model(quotes, client_median_lookup={"0000001": 20.0},
                                 portfolio_median=20.0)
    assert state["mode"] == "heuristica_calibrada"
    prof = _profile()
    p_bajo = acceptance_probability(prof, {"proposed_spread": 12.0}, 20.0, state)
    p_alto = acceptance_probability(prof, {"proposed_spread": 40.0}, 20.0, state)
    assert p_bajo > p_alto
    assert 0.05 <= p_alto <= 0.95 and 0.05 <= p_bajo <= 0.95


def test_spread_nan_no_corrompe_el_modelo():
    import math
    quotes = _labeled_quotes(10, 10)
    quotes.append({"cu": "0000001", "spread": float("nan"), "estado": "aceptada",
                   "volumen_usd": 1_000_000, "producto": "Spot", "tipo": "Compra"})
    state = fit_acceptance_model(quotes, client_median_lookup={"0000001": 20.0},
                                 portfolio_median=20.0)
    prof = _profile(cu="0000001")
    p = acceptance_probability(prof, {"proposed_spread": 20.0}, 20.0, state)
    assert math.isfinite(p) and 0.05 <= p <= 0.95


def test_una_sola_clase_cae_a_base():
    quotes = _labeled_quotes(20, 0)  # solo aceptadas
    state = fit_acceptance_model(quotes, client_median_lookup={"0000001": 20.0},
                                 portfolio_median=20.0)
    assert state["mode"] == "heuristica_base"


def test_offset_por_cliente_diverge_entre_clientes():
    # Cliente A acepta caro; cliente B rechaza barato. Sus offsets deben divergir.
    a = _labeled_quotes(20, 5, cu="A")     # mayormente acepta
    b = _labeled_quotes(5, 20, cu="B")     # mayormente rechaza
    state = fit_acceptance_model(a + b,
                                 client_median_lookup={"A": 20.0, "B": 20.0},
                                 portfolio_median=20.0)
    offs = state.get("client_offsets", {})
    assert offs.get("A", 0.0) > offs.get("B", 0.0)


def test_modo_ml_se_activa_con_suficientes_datos():
    quotes = _labeled_quotes(40, 40)  # 80 >= 60
    state = fit_acceptance_model(quotes, client_median_lookup={"0000001": 20.0},
                                 portfolio_median=20.0)
    assert state["mode"] == "ml"
    prof = _profile()
    p_bajo = acceptance_probability(prof, {"proposed_spread": 12.0, "volumen_usd": 1_000_000,
                                           "product": "Spot"}, 20.0, state)
    p_alto = acceptance_probability(prof, {"proposed_spread": 40.0, "volumen_usd": 1_000_000,
                                           "product": "Spot"}, 20.0, state)
    assert p_bajo > p_alto
    assert 0.05 <= p_alto <= 0.95 and 0.05 <= p_bajo <= 0.95


def test_ml_degrada_a_base_si_falla_prediccion():
    quotes = _labeled_quotes(40, 40)
    state = fit_acceptance_model(quotes, client_median_lookup={"0000001": 20.0},
                                 portfolio_median=20.0)
    # Corromper el estado ML para forzar el fallback sin lanzar.
    state["ml"] = {"broken": True}
    from kyo.pricing.domain.service import calculate_acceptance_probability
    prof = _profile()
    offer = {"proposed_spread": 25.0, "amount_usd": 1_000_000, "product": "Spot"}
    p = acceptance_probability(prof, offer, 20.0, state)
    assert abs(p - calculate_acceptance_probability(prof, offer, 20.0)) < 1e-9


def test_recommend_spread_usa_prob_fn():
    from kyo.pricing.domain.service import recommend_spread
    quotes = _labeled_quotes(10, 10)
    state = fit_acceptance_model(quotes, client_median_lookup={"0000001": 20.0},
                                 portfolio_median=20.0)
    prof = _profile(cu="0000001")
    offer = {"amount_usd": 1_000_000, "product": "Spot"}
    prob_fn = lambda p, o, b: acceptance_probability(p, o, b, state)
    rec = recommend_spread(prof, offer, benchmark_spread=20.0, prob_fn=prob_fn)
    assert rec is not None
    assert "spread" in rec and "probability" in rec
