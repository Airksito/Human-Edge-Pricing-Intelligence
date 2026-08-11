"""Paridad y eficiencia del evaluador compartido de pricing."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from kyo.bootstrap import app
from kyo.shared.application.state import app_state


class CountingPipe:
    def __init__(self):
        self.calls = 0
        self.batch_sizes = []

    def predict_proba(self, frame):
        self.calls += 1
        self.batch_sizes.append(len(frame))
        gaps = frame["gap"].astype(float).to_numpy()
        accepted = 1.0 / (1.0 + np.exp(gaps / 8.0))
        return np.column_stack([1.0 - accepted, accepted])


class BrokenPipe:
    def predict_proba(self, _frame):
        raise RuntimeError("pipeline roto")


class InvalidPipe:
    def __init__(self, value):
        self.value = value

    def predict_proba(self, frame):
        accepted = np.full(len(frame), self.value)
        return np.column_stack([1.0 - accepted, accepted])


def _seed_state(mode: str):
    app_state.profiles = pd.DataFrame([{
        "cu": "0001",
        "median_spread": 14.0,
        "min_spread": 8.0,
        "max_spread": 26.0,
        "total_transactions": 30,
        "price_sensitivity_proxy": 3.4,
        "urgency_proxy_score": 3.0,
        "relationship_depth_score": 3.7,
        "negotiation_proxy_score": 3.1,
        "sophistication_score": 3.2,
    }])
    app_state.payload = {"clients": [{
        "cu": "0001", "name": "Cliente Uno",
        "scores": {"neg": 55, "rel": 75, "price": 60},
        "stats": {"medianAccepted": 14, "spreadThreshold": 24},
    }]}
    app_state.model_results = {
        "client_median_lookup": {"0001": 15.0},
        "portfolio_median_spread": 18.0,
    }
    if mode == "heuristica_calibrada":
        app_state.acceptance_state = {
            "mode": mode, "a": 0.7, "b": -0.12,
            "client_offsets": {"0001": 0.15}, "client_counts": {"0001": 12},
        }
    elif mode == "ml":
        pipe = CountingPipe()
        app_state.acceptance_state = {
            "mode": mode, "ml": {"pipe": pipe}, "client_counts": {"0001": 20},
        }
        return pipe
    else:
        app_state.acceptance_state = {"mode": "heuristica_base"}
    return None


@pytest.fixture(autouse=True)
def _restore_app_state(monkeypatch):
    fields = ("profiles", "payload", "model_results", "acceptance_state")
    previous = {field: getattr(app_state, field) for field in fields}
    monkeypatch.setattr(
        "kyo.pricing.presentation.api._vol_snapshot",
        lambda: ({"available": True, "regime": "Estable", "volPremiumBps": 1.5}, 1.5),
    )
    yield
    for field, value in previous.items():
        setattr(app_state, field, value)


@pytest.mark.parametrize("mode", ["heuristica_base", "heuristica_calibrada", "ml"])
def test_individual_y_batch_tienen_paridad_exacta(mode):
    pipe = _seed_state(mode)
    client = TestClient(app)
    offer = {
        "cu": "0001", "proposedSpread": 17.5, "volumeUSD": 325_000,
        "product": "Spot", "tipo": "Compra",
    }

    individual = client.post("/api/pricing/simulate", json=offer).json()
    calls_after_individual = pipe.calls if pipe else 0
    batch = client.post("/api/pricing/simulate-batch", json={
        "items": [{"id": "fila-1", **offer}],
    }).json()["results"][0]

    assert individual["ok"] is True
    assert batch["id"] == "fila-1"
    assert batch["cu"] == "0001"
    assert batch["conservative"] == individual["result"]["conservative"]
    assert batch["recommended"] == individual["result"]["recommended"]
    assert batch["aggressive"] == individual["result"]["aggressive"]
    assert batch["benchmark"] == individual["result"]["benchmark"]
    assert batch["recommendedProbability"] == individual["result"]["recommendedProbability"]
    assert batch["confidence"] == individual["result"]["confidence"]
    assert batch["benchmarkSource"] == individual["benchmark_source"]
    assert batch["acceptanceSource"] == individual["acceptance_source"]
    if pipe:
        assert pipe.calls - calls_after_individual == 1


def test_curve_expone_contrato_consumible_y_modo_reactivacion():
    _seed_state("heuristica_base")
    app_state.payload["clients"][0]["activity"] = {
        "risk": True,
        "riskReason": "Rompió su cadencia habitual de operación.",
        "monthsSinceLast": 3,
    }
    client = TestClient(app)
    offer = {
        "cu": "0001", "proposedSpread": 17, "volumeUSD": 325_000,
        "product": "Spot", "tipo": "Compra",
    }

    response = client.post("/api/pricing/curve", json=offer)
    body = response.json()

    assert response.status_code == 200
    assert body["ok"] is True
    assert body["pricingMode"] == "reactivacion"
    assert len(body["curve"]) >= 2
    assert len(body["curve"]) == len(body["scenarios"])
    assert all({"spread", "probability", "expRevenue"} <= point.keys()
               for point in body["curve"])
    assert all(point["spread"] >= 8.0 for point in body["curve"])
    assert max(point["expRevenue"] for point in body["curve"]) > 0


def test_batch_deduplica_firmas_y_vectoriza_una_sola_inferencia(monkeypatch):
    pipe = _seed_state("ml")
    import kyo.pricing.application.evaluation as evaluation

    generated = {"calls": 0}
    original = evaluation.generate_spread_scenarios

    def counted(*args, **kwargs):
        generated["calls"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(evaluation, "generate_spread_scenarios", counted)
    client = TestClient(app)
    base = {
        "cu": "0001", "proposedSpread": 17, "volumeUSD": 250_000,
        "product": "Spot", "tipo": "Compra",
    }
    response = client.post("/api/pricing/simulate-batch", json={"items": [
        {"id": "a", **base},
        {"id": "b", **base},
        {"id": "c", **base, "proposedSpread": 19},
    ]}).json()

    assert response["ok"] is True
    assert [row["id"] for row in response["results"]] == ["a", "b", "c"]
    assert response["results"][0] | {"id": "b"} == response["results"][1]
    assert generated["calls"] == 2
    assert pipe.calls == 1
    assert pipe.batch_sizes[0] > 2


@pytest.mark.parametrize(
    "profile,lookup,portfolio,expected_source,expected_benchmark",
    [
        ({"median_spread": 14.0}, {"X": 12.0}, 18.0, "cliente_mediana", 13.5),
        ({"median_spread": 14.0}, {}, 18.0, "cliente_mediana", 14.0),
        ({}, {}, 18.0, "cartera", 19.5),
        ({}, {}, None, "fallback_default", 20.0),
    ],
)
def test_batch_respeta_cascada_de_benchmark(profile, lookup, portfolio,
                                             expected_source, expected_benchmark):
    app_state.profiles = pd.DataFrame([{"cu": "X", **profile}]) if profile else pd.DataFrame(columns=["cu"])
    app_state.payload = {"clients": []}
    app_state.model_results = {
        "client_median_lookup": lookup,
        "portfolio_median_spread": portfolio,
    }
    app_state.acceptance_state = {"mode": "heuristica_base"}
    response = TestClient(app).post("/api/pricing/simulate-batch", json={"items": [{
        "id": "fallback", "cu": "X", "proposedSpread": 16,
        "volumeUSD": 100_000, "product": "Spot", "tipo": "Venta",
    }]}).json()["results"][0]

    assert response["benchmarkSource"] == expected_source
    assert response["benchmark"] == expected_benchmark
    assert all(math.isfinite(float(response[key])) for key in (
        "conservative", "recommended", "aggressive", "benchmark",
        "recommendedProbability", "confidence",
    ))


def test_batch_sanitiza_numeros_invalidos_y_valida_items():
    _seed_state("heuristica_base")
    client = TestClient(app)
    invalid = client.post("/api/pricing/simulate-batch", json={}).json()
    assert "items" in invalid["detail"]

    response = client.post("/api/pricing/simulate-batch", json={"items": [{
        "id": "safe", "cu": "0001", "proposedSpread": "invalido",
        "volumeUSD": -5, "product": "", "tipo": "",
    }]}).json()["results"][0]
    assert response["id"] == "safe"
    assert all(math.isfinite(float(response[key])) for key in (
        "conservative", "recommended", "aggressive", "benchmark",
        "recommendedProbability", "confidence",
    ))


@pytest.mark.parametrize("raw_rf", [0, -4.0, float("nan"), "no-es-numero"])
def test_rf_invalido_cae_al_cliente_antes_de_aplicar_prima(raw_rf):
    _seed_state("heuristica_base")
    app_state.model_results["client_median_lookup"] = {"0001": raw_rf}
    client = TestClient(app)
    offer = {
        "cu": "0001", "proposedSpread": 17, "volumeUSD": 200_000,
        "product": "Spot", "tipo": "Compra",
    }

    individual = client.post("/api/pricing/simulate", json=offer).json()
    batch = client.post(
        "/api/pricing/simulate-batch", json={"items": [offer]},
    ).json()["results"][0]

    assert individual["benchmark"] is None
    assert individual["result"]["benchmark"] == 14.0
    assert individual["benchmark_source"] == "cliente_mediana"
    assert batch["benchmark"] == 14.0
    assert batch["benchmarkSource"] == "cliente_mediana"


def test_rf_invalido_sigue_hasta_cartera_si_no_hay_perfil():
    app_state.profiles = pd.DataFrame(columns=["cu"])
    app_state.payload = {"clients": []}
    app_state.model_results = {
        "client_median_lookup": {"X": -2},
        "portfolio_median_spread": 18.0,
    }
    app_state.acceptance_state = {"mode": "heuristica_base"}

    result = TestClient(app).post("/api/pricing/simulate-batch", json={
        "items": [{"cu": "X", "proposedSpread": 15, "volumeUSD": 100_000}],
    }).json()["results"][0]

    assert result["benchmark"] == 19.5
    assert result["benchmarkSource"] == "cartera"


@pytest.mark.parametrize("pipe", [BrokenPipe(), InvalidPipe(float("nan")), InvalidPipe(1.2)])
def test_batch_reporta_fuente_heuristica_si_ml_falla(pipe, caplog):
    _seed_state("heuristica_base")
    app_state.acceptance_state = {"mode": "ml", "ml": {"pipe": pipe}}

    with caplog.at_level("WARNING", logger="kyo.pricing.application.acceptance"):
        response = TestClient(app).post("/api/pricing/simulate-batch", json={
            "items": [{
                "cu": "0001", "proposedSpread": 17, "volumeUSD": 250_000,
                "product": "Spot", "tipo": "Compra",
            }],
        }).json()["results"][0]

    assert response["acceptanceSource"] == "heuristica_base"
    assert math.isfinite(response["recommendedProbability"])
    assert "se usa heuristica_base" in caplog.text


def test_dedupe_no_mezcla_perfiles_fallback_distintos(monkeypatch):
    _seed_state("heuristica_base")
    app_state.profiles = pd.DataFrame(columns=["cu"])
    app_state.model_results = {
        "client_median_lookup": {}, "portfolio_median_spread": 18.0,
    }
    import kyo.pricing.application.evaluation as evaluation

    generated = {"calls": 0}
    original = evaluation.generate_spread_scenarios

    def counted(*args, **kwargs):
        generated["calls"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(evaluation, "generate_spread_scenarios", counted)
    base = {
        "cu": "SIN-PERFIL", "proposedSpread": 17, "volumeUSD": 250_000,
        "product": "Spot", "tipo": "Compra",
    }
    results = TestClient(app).post("/api/pricing/simulate-batch", json={"items": [
        {"id": "p10", **base, "clientProfile": {"median_spread": 10}},
        {"id": "p30", **base, "clientProfile": {"median_spread": 30}},
    ]}).json()["results"]

    assert generated["calls"] == 2
    assert [row["benchmark"] for row in results] == [10.0, 30.0]
    assert results[0]["recommended"] != results[1]["recommended"]


def test_dedupe_no_mezcla_perfiles_con_spread_std_distinto(monkeypatch):
    _seed_state("heuristica_base")
    app_state.profiles = pd.DataFrame(columns=["cu"])
    app_state.model_results = {
        "client_median_lookup": {}, "portfolio_median_spread": 18.0,
    }
    import kyo.pricing.application.evaluation as evaluation

    generated = {"calls": 0}
    original = evaluation.generate_spread_scenarios

    def counted(*args, **kwargs):
        generated["calls"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(evaluation, "generate_spread_scenarios", counted)
    base = {
        "cu": "STD-DISTINTO", "proposedSpread": 17, "volumeUSD": 250_000,
        "product": "Spot", "tipo": "Compra",
    }
    common_profile = {
        "median_spread": 10, "total_transactions": 30,
        "min_spread": 8, "max_spread": 12,
    }
    results = TestClient(app).post("/api/pricing/simulate-batch", json={"items": [
        {
            "id": "rango-estrecho", **base,
            "clientProfile": {**common_profile, "spread_std": 0},
        },
        {
            "id": "rango-amplio", **base,
            "clientProfile": {**common_profile, "spread_std": 20},
        },
    ]}).json()["results"]

    assert generated["calls"] == 2
    assert (
        results[0]["conservative"], results[0]["recommended"],
        results[0]["aggressive"],
    ) != (
        results[1]["conservative"], results[1]["recommended"],
        results[1]["aggressive"],
    )


def test_cu_de_client_profile_es_canonico_para_calibracion_y_dedupe(monkeypatch):
    app_state.profiles = pd.DataFrame(columns=["cu"])
    app_state.payload = {"clients": []}
    app_state.model_results = {
        "client_median_lookup": {}, "portfolio_median_spread": 18.0,
    }
    app_state.acceptance_state = {
        "mode": "heuristica_calibrada", "a": 0.0, "b": 0.0,
        "client_offsets": {"0001": 2.0}, "client_counts": {"0001": 12},
    }
    import kyo.pricing.application.evaluation as evaluation

    generated = {"calls": 0}
    original = evaluation.generate_spread_scenarios

    def counted(*args, **kwargs):
        generated["calls"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(evaluation, "generate_spread_scenarios", counted)
    client = TestClient(app)
    base = {
        "cu": "SIN-PERFIL", "proposedSpread": 17,
        "volumeUSD": 250_000, "product": "Spot", "tipo": "Compra",
    }
    compact = (
        "conservative", "recommended", "aggressive",
        "recommendedProbability", "confidence",
    )
    offers = [
        {"id": "trim", **base, "clientProfile": {
            "cu": "0001", "median_spread": 14, "total_transactions": 30,
        }},
        {"id": "spaces", **base, "clientProfile": {
            "cu": " 0001 ", "median_spread": 14, "total_transactions": 30,
        }},
    ]
    individual = []
    for offer in offers:
        response = client.post("/api/pricing/simulate", json=offer).json()
        individual.append({key: response["result"][key] for key in compact})

    assert individual[0] == individual[1]
    assert individual[0]["recommendedProbability"] > 0.8
    generated["calls"] = 0
    batch = client.post(
        "/api/pricing/simulate-batch", json={"items": offers},
    ).json()["results"]

    assert generated["calls"] == 1
    assert [{key: row[key] for key in compact} for row in batch] == individual


def test_normalizacion_de_perfil_aplica_dominios_y_coherencia():
    from kyo.pricing.domain.profile import normalise_profile

    invalid = normalise_profile({
        "cu": " 0001 ", "client_segment": " Opportunistic / Variable Client ",
        "median_spread": 14, "min_spread": -8, "max_spread": -1,
        "spread_std": -2, "total_transactions": -3,
        "price_sensitivity_proxy": -5, "urgency_proxy_score": 6,
        "relationship_depth_score": float("inf"),
        "negotiation_proxy_score": 0, "sophistication_score": "invalido",
    })
    assert invalid == {
        "cu": "0001",
        "client_segment": "opportunistic / variable client",
        "median_spread": 14.0,
    }

    assert normalise_profile({
        "median_spread": 14, "min_spread": 30, "max_spread": 10,
    }) == {"median_spread": 14.0}
    assert normalise_profile({
        "median_spread": -1, "total_transactions": True,
        "price_sensitivity_proxy": False,
    }) == {}
    valid = {
        "median_spread": 14, "min_spread": 8, "max_spread": 26,
        "spread_std": 0, "total_transactions": 0,
        "price_sensitivity_proxy": 1, "urgency_proxy_score": 5,
        "relationship_depth_score": 3,
        "negotiation_proxy_score": 2, "sophistication_score": 4,
    }
    assert normalise_profile(valid) == {
        key: float(value) for key, value in valid.items()
    }


@pytest.mark.parametrize("profile_source", ["stored", "clientProfile"])
def test_perfiles_fuera_de_dominio_caen_a_defaults_sin_contaminar_batch(
        profile_source, monkeypatch):
    app_state.payload = {"clients": []}
    app_state.model_results = {
        "client_median_lookup": {}, "portfolio_median_spread": 18.0,
    }
    app_state.acceptance_state = {"mode": "heuristica_base"}
    invalid_profile = {
        "median_spread": 14, "min_spread": -8, "max_spread": -1,
        "spread_std": -2, "total_transactions": -9,
        "price_sensitivity_proxy": -5, "urgency_proxy_score": 7,
        "relationship_depth_score": -5, "negotiation_proxy_score": 9,
        "sophistication_score": -5,
    }
    default_profile = {"median_spread": 14}
    incoherent_profile = {
        "median_spread": 14, "min_spread": 30, "max_spread": 10,
    }
    valid_profile = {
        "median_spread": 14, "min_spread": 8, "max_spread": 26,
        "spread_std": 2, "total_transactions": 30,
        "price_sensitivity_proxy": 5, "urgency_proxy_score": 1,
        "relationship_depth_score": 5, "negotiation_proxy_score": 5,
        "sophistication_score": 5,
    }
    profiles = [
        ("invalid", invalid_profile), ("default", default_profile),
        ("incoherent", incoherent_profile), ("valid", valid_profile),
    ]
    if profile_source == "stored":
        app_state.profiles = pd.DataFrame([
            {"cu": f" {name.upper()} ", **profile}
            for name, profile in profiles
        ])
        offers = [{
            "id": name, "cu": name.upper(), "proposedSpread": 17,
            "volumeUSD": 250_000, "product": "Spot", "tipo": "Compra",
        } for name, _profile in profiles]
    else:
        app_state.profiles = pd.DataFrame(columns=["cu"])
        offers = [{
            "id": name, "cu": "INLINE", "proposedSpread": 17,
            "volumeUSD": 250_000, "product": "Spot", "tipo": "Compra",
            "clientProfile": {"cu": " INLINE ", **profile},
        } for name, profile in profiles]

    import kyo.pricing.application.evaluation as evaluation
    generated = {"calls": 0}
    original = evaluation.generate_spread_scenarios

    def counted(*args, **kwargs):
        generated["calls"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(evaluation, "generate_spread_scenarios", counted)
    client = TestClient(app)
    keys = (
        "conservative", "recommended", "aggressive",
        "recommendedProbability", "confidence",
    )
    individual = {}
    for offer in offers:
        result = client.post("/api/pricing/simulate", json=offer).json()["result"]
        individual[offer["id"]] = tuple(result[key] for key in keys)

    assert individual["invalid"] == individual["default"]
    assert individual["incoherent"] == individual["default"]
    assert individual["valid"] != individual["default"]

    generated["calls"] = 0
    batch = client.post(
        "/api/pricing/simulate-batch", json={"items": offers},
    ).json()["results"]
    for row in batch:
        outcome = tuple(row[key] for key in keys)
        assert outcome == individual[row["id"]]
        assert row["conservative"] <= row["recommended"] <= row["aggressive"]
        assert all(math.isfinite(float(value)) for value in outcome)

    # Los tres perfiles equivalentes se deduplican solo cuando son fallback
    # inline del mismo CU; el perfil valido siempre conserva evaluacion propia.
    assert generated["calls"] == (4 if profile_source == "stored" else 2)


def test_perfiles_invalidos_no_degeneran_individual_y_batch():
    _seed_state("heuristica_base")
    app_state.model_results = {
        "client_median_lookup": {}, "portfolio_median_spread": 18.0,
    }
    client = TestClient(app)
    base_profile = {
        "median_spread": 10, "total_transactions": 30,
        "min_spread": 8, "max_spread": 12, "spread_std": 2,
    }
    stored_profiles = [
        {
            "cu": "SPREAD-STD-NAN", **base_profile,
            "spread_std": float("nan"),
        },
        {"cu": "MIN-NAN", **base_profile, "min_spread": float("nan")},
    ]
    app_state.profiles = pd.DataFrame(stored_profiles)
    invalid_profiles = [
        ("spread-std-nan", "SPREAD-STD-NAN", None),
        ("min-nan", "MIN-NAN", None),
        # ``None`` si puede llegar en clientProfile JSON y debe equivaler a
        # una columna ausente, sin alcanzar la comparacion de above_history.
        ("max-none", "MAX-NONE", {**base_profile, "max_spread": None}),
    ]
    items = []
    individual_by_id = {}
    for item_id, cu, profile in invalid_profiles:
        offer = {
            "id": item_id, "cu": cu,
            "proposedSpread": 17, "volumeUSD": 250_000,
            "product": "Spot", "tipo": "Compra",
        }
        if profile is not None:
            offer["clientProfile"] = profile
        response = client.post("/api/pricing/simulate", json=offer)
        assert response.status_code == 200
        individual_by_id[item_id] = response.json()["result"]
        items.append(offer)

    batch_response = client.post(
        "/api/pricing/simulate-batch", json={"items": items},
    )
    assert batch_response.status_code == 200
    results = batch_response.json()["results"]
    assert [row["id"] for row in results] == [row[0] for row in invalid_profiles]
    for row in results:
        individual = individual_by_id[row["id"]]
        assert row["conservative"] == individual["conservative"]
        assert row["recommended"] == individual["recommended"]
        assert row["aggressive"] == individual["aggressive"]
        assert row["recommended"] < 400
        assert all(math.isfinite(float(row[key])) for key in (
            "conservative", "recommended", "aggressive", "benchmark",
            "recommendedProbability", "confidence",
        ))


def test_todos_los_numericos_opcionales_invalidos_caen_a_defaults_seguros():
    _seed_state("heuristica_base")
    app_state.model_results = {
        "client_median_lookup": {}, "portfolio_median_spread": 18.0,
    }
    profile = {
        "cu": "TODO-INVALIDO",
        "median_spread": float("inf"),
        "min_spread": float("nan"),
        "max_spread": None,
        "spread_std": "invalido",
        "total_transactions": float("nan"),
        "price_sensitivity_proxy": None,
        "urgency_proxy_score": float("inf"),
        "relationship_depth_score": "invalido",
        "negotiation_proxy_score": float("-inf"),
        "sophistication_score": None,
    }
    app_state.profiles = pd.DataFrame([profile])
    offer = {
        "cu": "TODO-INVALIDO", "proposedSpread": 17,
        "volumeUSD": 250_000,
    }
    client = TestClient(app)

    individual = client.post("/api/pricing/simulate", json=offer)
    batch = client.post(
        "/api/pricing/simulate-batch", json={"items": [offer]},
    )

    assert individual.status_code == 200
    assert batch.status_code == 200
    individual_result = individual.json()["result"]
    batch_result = batch.json()["results"][0]
    assert batch_result["recommended"] == individual_result["recommended"]
    assert all(math.isfinite(float(batch_result[key])) for key in (
        "conservative", "recommended", "aggressive", "benchmark",
        "recommendedProbability", "confidence",
    ))


def test_evaluador_genera_la_grilla_una_sola_vez(monkeypatch):
    _seed_state("heuristica_base")
    import kyo.pricing.application.evaluation as evaluation
    import kyo.pricing.domain.service as service

    calls = {"count": 0}
    original = evaluation.spread_candidates

    def counted(*args, **kwargs):
        calls["count"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(evaluation, "spread_candidates", counted)
    monkeypatch.setattr(service, "spread_candidates", counted)
    response = TestClient(app).post("/api/pricing/simulate-batch", json={
        "items": [{"cu": "0001", "proposedSpread": 17, "volumeUSD": 250_000}],
    })

    assert response.status_code == 200
    assert calls["count"] == 1


@pytest.mark.parametrize("payload", [
    None,
    [],
    {"items": None},
    {"items": [None]},
    {"items": ["oferta"]},
    {"items": [7]},
])
def test_batch_rechaza_cuerpos_e_items_no_objeto(payload):
    response = TestClient(app).post("/api/pricing/simulate-batch", json=payload)
    assert response.status_code == 400
    assert "detail" in response.json()


def test_batch_limita_a_500_items():
    response = TestClient(app).post(
        "/api/pricing/simulate-batch",
        json={"items": [{} for _ in range(501)]},
    )
    assert response.status_code == 400
    assert "500" in response.json()["detail"]


def test_batch_ejecuta_evaluacion_en_threadpool(monkeypatch):
    _seed_state("heuristica_base")
    import kyo.pricing.presentation.api as pricing_api

    calls = []

    async def fake_threadpool(function, *args, **kwargs):
        calls.append(function)
        return function(*args, **kwargs)

    monkeypatch.setattr(pricing_api, "run_in_threadpool", fake_threadpool)
    response = TestClient(app).post("/api/pricing/simulate-batch", json={
        "items": [{"cu": "0001", "proposedSpread": 17, "volumeUSD": 250_000}],
    })

    assert response.status_code == 200
    assert calls == [pricing_api.evaluate_pricing_items]


def test_simulate_conserva_contrato_consumido_por_frontend():
    _seed_state("heuristica_base")
    response = TestClient(app).post("/api/pricing/simulate", json={
        "cu": "0001", "proposedSpread": 17, "volumeUSD": 250_000,
        "product": "Spot", "tipo": "Compra",
    }).json()

    assert response["benchmark"] == 16.5  # RF + prima: semantica historica.
    assert response["result"]["benchmark"] == 16.5
    assert {
        "ok", "result", "probability", "likelihood", "recommendation",
        "scenarios", "benchmark", "vol", "marketContext", "profile_found",
        "benchmark_source", "acceptance_source", "client_data_points",
    } <= response.keys()
    assert {
        "probability", "recommendedProbability", "decision", "recommended",
        "conservative", "aggressive", "counteroffer", "relationshipRisk",
        "expRevenue", "maxRevenue", "recRevenue", "drivers", "benchmark",
        "threshold", "confidence", "vol",
    } <= response["result"].keys()

    app_state.model_results["client_median_lookup"] = {}
    without_rf = TestClient(app).post("/api/pricing/simulate", json={
        "cu": "0001", "proposedSpread": 17, "volumeUSD": 250_000,
    }).json()
    assert without_rf["benchmark"] is None
    assert without_rf["result"]["benchmark"] == 14.0
