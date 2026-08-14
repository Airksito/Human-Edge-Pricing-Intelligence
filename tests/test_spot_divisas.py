"""Contrato económico y de interfaz del Cotizador Spot multimoneda."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from kyo.bootstrap import app
from kyo.operations.application.clean import _derive_fx_economics, _normalize_pairs
from kyo.operations.application.orchestrator import _fx_commercial_scope
from kyo.pricing.application.benchmark import benchmark_details, build_benchmark_index
from kyo.shared.application.state import app_state, DataStatus
from kyo.shared.domain.fx import (
    CURRENCY_CONVENTIONS,
    canonical_from_display,
    client_rate_from_spread,
    display_from_canonical,
    economic_spread_bps,
    quote_amounts,
    spread_from_rates,
)
from kyo.shared.infrastructure.database import _ensure_quote_fx_columns
from kyo.quotes.infrastructure import repository as quote_repository
from kyo.market.infrastructure import data_provider as market_provider


@pytest.mark.parametrize("currency", list(CURRENCY_CONVENTIONS))
def test_las_once_monedas_conservan_tasa_al_normalizar(currency):
    displayed = 1.25 if CURRENCY_CONVENTIONS[currency].direct else 145.0
    canonical = canonical_from_display(displayed, currency)
    assert canonical > 0
    assert display_from_canonical(canonical, currency) == pytest.approx(displayed)


def test_spread_cero_respeta_el_limite_matematico_del_margen():
    assert economic_spread_bps(0, 50_000) == 0
    assert client_rate_from_spread(1.15, 0, 3.4, "Venta") == pytest.approx(1.15)


@pytest.mark.parametrize("side", ["Compra", "Venta"])
@pytest.mark.parametrize("currency", ["EUR", "JPY", "CHF", "BRL", "CAD"])
def test_spread_tc_y_nominales_hacen_roundtrip(side, currency):
    desk_display = 1.15 if CURRENCY_CONVENTIONS[currency].direct else 150.0
    desk = canonical_from_display(desk_display, currency)
    client = client_rate_from_spread(desk, 120.0, 3.40, side)
    assert spread_from_rates(client, desk, 3.40) == pytest.approx(120.0)
    amounts = quote_amounts(
        client_rate_canonical=client, spread_bps=120.0,
        volume_div=25_000, volume_basis="DIV",
    )
    assert amounts["volume_usd"] == pytest.approx(25_000 * client)
    assert amounts["rof_pen"] == pytest.approx(amounts["volume_usd"] * 0.012)


def test_limpieza_preserva_spread_original_y_usa_rof_sobre_volumen():
    frame = pd.DataFrame([{
        "moneda": "15 - EUR", "producto": "Spot", "tipo_ope": "Venta",
        "rof": 1116.0, "volumen_usd": 28124.0, "volumen_div": 24161.32,
        "spread": 999.0, "div_usd": 1.1640, "div_usd_tr": 1.1504,
        "usd_pen": 0.0, "usd_pen_tr": 0.0,
    }])
    frame = _normalize_pairs(frame)
    result = _derive_fx_economics(frame, [])
    assert result.loc[0, "moneda"] == "EUR/USD"
    assert result.loc[0, "spread_source"] == 999.0
    assert result.loc[0, "spread"] == pytest.approx(1116 / 28124 * 10_000)
    assert result.loc[0, "eligible_divisa_spread"]
    assert result.loc[0, "eligible_divisa_rate"]


def test_usd_pen_usa_el_spread_del_libro_y_divisas_lo_recalcula_por_rof():
    """La columna Spread manda en USD/PEN; el recálculo por ROF es solo divisas.

    En USD/PEN el libro ya publica el spread en la unidad canónica del proyecto
    (ROF PEN por USD ×10.000), así que recalcularlo desde ROF sustituye un dato
    bueno por uno derivado. En divisas la columna Spread está en la convención
    del par y no es comparable: ahí sí manda el ROF.
    """
    frame = pd.DataFrame([
        {"moneda": "USD", "producto": "TRADING", "tipo_ope": "Compra",
         "rof": 400.0, "volumen_usd": 100_000.0, "volumen_div": 0.0,
         "spread": 10.7, "usd_pen": 3.75, "usd_pen_tr": 3.7540,
         "div_usd": None, "div_usd_tr": None},
        {"moneda": "15 - EUR", "producto": "Spot", "tipo_ope": "Venta",
         "rof": 1116.0, "volumen_usd": 28_124.0, "volumen_div": 24_161.32,
         "spread": 999.0, "usd_pen": 0.0, "usd_pen_tr": 0.0,
         "div_usd": 1.1640, "div_usd_tr": 1.1504},
    ])

    result = _derive_fx_economics(_normalize_pairs(frame), [])

    # USD/PEN: el spread efectivo es el del libro, no 400/100.000×10.000 = 40.
    assert result.loc[0, "spread"] == pytest.approx(10.7)
    assert result.loc[0, "spread_source"] == pytest.approx(10.7)
    assert result.loc[0, "spread_bps_economic"] == pytest.approx(40.0)
    # Divisas: sigue mandando el ROF sobre el volumen.
    assert result.loc[1, "spread"] == pytest.approx(1116 / 28124 * 10_000)


def test_usd_pen_sin_spread_en_el_libro_cae_al_calculo_por_rof():
    """Si el libro no trae Spread utilizable, el ROF es el único dato posible."""
    frame = pd.DataFrame([
        {"moneda": "USD", "producto": "TRADING", "tipo_ope": "Compra",
         "rof": 400.0, "volumen_usd": 100_000.0, "volumen_div": 0.0,
         "spread": None, "usd_pen": 3.75, "usd_pen_tr": 3.7540,
         "div_usd": None, "div_usd_tr": None},
    ])

    result = _derive_fx_economics(_normalize_pairs(frame), [])

    assert result.loc[0, "spread"] == pytest.approx(40.0)


def test_producto_divisas_pertenece_a_spot_sin_perder_su_etiqueta_original():
    frame = pd.DataFrame([{
        "cu": "A", "moneda": "15 - EUR", "producto": "DIVISAS", "tipo_ope": "Venta",
        "rof": 1_350.0, "volumen_usd": 10_000.0, "volumen_div": 8_700.0,
        "spread": 999.0, "div_usd": 1.1494, "div_usd_tr": 1.14,
        "usd_pen": 0.0, "usd_pen_tr": 0.0,
    }])

    result = _derive_fx_economics(_normalize_pairs(frame), [])

    assert result.loc[0, "producto"] == "DIVISAS"
    assert result.loc[0, "eligible_divisa_spread"]
    index = build_benchmark_index(pd.concat([
        result.assign(
            fecha_laboral=pd.Timestamp("2026-01-01") + pd.Timedelta(days=day),
            volumen_usd=10_000 + day * 500,
        )
        for day in range(8)
    ], ignore_index=True))
    details = benchmark_details(
        index, "A", 11_000, currency="EUR", tipo="Venta", product="Spot",
    )
    assert details["source"] == "cliente_ajustado"
    assert details["valid_operations"] == 8


def test_doble_pierna_y_tc_tr_cero_no_entrenan_el_componente_invalido():
    frame = pd.DataFrame([
        {"moneda": "EUR", "producto": "Spot", "tipo_ope": "Venta", "rof": 100,
         "volumen_usd": 10_000, "volumen_div": 8_700, "spread": 1,
         "div_usd": 1.1494, "div_usd_tr": 0, "usd_pen": 0, "usd_pen_tr": 0},
        {"moneda": "BRL", "producto": "Spot", "tipo_ope": "Venta", "rof": 100,
         "volumen_usd": 10_000, "volumen_div": 52_000, "spread": 1,
         "div_usd": 5.2, "div_usd_tr": 5.1, "usd_pen": 3.4, "usd_pen_tr": 3.39},
    ])
    result = _derive_fx_economics(_normalize_pairs(frame), [])
    assert result.loc[0, "eligible_divisa_spread"]
    assert not result.loc[0, "eligible_divisa_rate"]
    assert result.loc[1, "mixed_leg"]
    assert not result.loc[1, "eligible_divisa_spread"]


def test_rof_invalido_no_reutiliza_el_spread_original_y_mismatch_excluye_tc():
    frame = pd.DataFrame([
        {"moneda": "EUR", "producto": "Spot", "rof": -1,
         "volumen_usd": 10_000, "volumen_div": 8_700, "spread": 777,
         "div_usd": 1.1494, "div_usd_tr": 1.14},
        {"moneda": "EUR", "producto": "Spot", "rof": None,
         "volumen_usd": 10_000, "volumen_div": 8_700, "spread": 888,
         "div_usd": 1.1494, "div_usd_tr": 1.14},
        {"moneda": "EUR", "producto": "Spot", "rof": 100,
         "volumen_usd": 10_000, "volumen_div": 8_700, "spread": 999,
         "div_usd": 2.0, "div_usd_tr": 1.14},
    ])
    result = _derive_fx_economics(_normalize_pairs(frame), [])
    assert pd.isna(result.loc[0, "spread"])
    assert pd.isna(result.loc[1, "spread"])
    assert not result.loc[2, "eligible_divisa_rate"]
    assert "client_rate_mismatch" in result.loc[2, "fx_quality_flags"]


def test_benchmark_segmenta_cliente_moneda_flujo_y_hace_fallback():
    rows = []
    for index in range(10):
        rows.append({
            "cu": "A", "spread": 80 + index, "volumen_usd": 100_000 + index * 1_000,
            "fecha_laboral": pd.Timestamp("2026-01-01") + pd.Timedelta(days=index),
            "moneda": "EUR/USD", "currency_code": "EUR", "tipo_ope": "Venta",
            "producto": "Spot", "eligible_divisa_spread": True, "mixed_leg": False,
        })
    index = build_benchmark_index(pd.DataFrame(rows))
    exact = benchmark_details(index, "A", 105_000, currency="EUR", tipo="Venta", product="Spot")
    fallback = benchmark_details(index, "B", 105_000, currency="EUR", tipo="Venta", product="Spot")
    assert exact["source"] == "cliente_ajustado"
    assert exact["valid_operations"] == 10
    assert exact["confidence"] == "media"
    assert exact["data_sufficiency"] == "sufficient"
    assert fallback["source"] == "moneda_flujo"
    assert fallback["insufficient"]


def test_universo_fx_conserva_lo_seleccionado_y_agrega_divisas_oa():
    """Las divisas del canal seleccionado son del cliente y deben quedarse.

    Recortar la selección a USD/PEN borraba del perfil el ROF, las cotizaciones
    y la actividad de cada divisa operada por Mesa, y dejaba sin historial a los
    clientes que solo operan divisas. OA se suma porque no está seleccionado.
    """
    selected = pd.DataFrame([
        {"cu": "A", "moneda": "USD/PEN", "canal": "Mesa de dinero", "ticket": "usd-md"},
        {"cu": "A", "moneda": "EUR/USD", "canal": "Mesa de dinero", "ticket": "eur-md"},
    ])
    all_channels = pd.DataFrame([
        {"cu": "A", "moneda": "USD/PEN", "canal": "OA", "ticket": "usd-oa"},
        {"cu": "A", "moneda": "EUR/USD", "canal": "OA", "ticket": "eur-oa"},
        {"cu": "A", "moneda": "GBP/USD", "canal": "CE", "ticket": "gbp-ce"},
    ])

    result = _fx_commercial_scope(selected, all_channels, selected_channels={"mesa"})

    assert result["ticket"].tolist() == ["usd-md", "eur-md", "eur-oa"]
    assert result["moneda"].tolist() == ["USD/PEN", "EUR/USD", "EUR/USD"]


def test_universo_fx_no_duplica_divisas_cuando_oa_ya_esta_seleccionado():
    """Con OA dentro de la selección, ``selected`` ya es el universo completo."""
    selected = pd.DataFrame([
        {"cu": "A", "moneda": "USD/PEN", "canal": "Mesa de dinero", "ticket": "usd-md"},
        {"cu": "A", "moneda": "EUR/USD", "canal": "OA", "ticket": "eur-oa"},
    ])
    all_channels = selected.copy()

    result = _fx_commercial_scope(selected, all_channels, selected_channels={"todos"})

    assert result["ticket"].tolist() == ["usd-md", "eur-oa"]


def test_api_operations_puede_recuperar_divisas_oa_sin_mezclar_canales():
    previous_clean = app_state.clean
    previous_report = app_state.report_clean
    previous_status = app_state.data_status
    try:
        app_state.clean = pd.DataFrame([
            {"cu": "A", "moneda": "USD/PEN", "canal": "Mesa de dinero", "producto": "Spot", "volumen_usd": 1_000, "spread": 10},
        ])
        app_state.report_clean = pd.DataFrame([
            {"cu": "A", "moneda": "EUR/USD", "canal": "OA", "producto": "Spot", "volumen_usd": 2_000, "spread": 20, "ticket": "oa"},
            {"cu": "A", "moneda": "EUR/USD", "canal": "CE", "producto": "Spot", "volumen_usd": 3_000, "spread": 30, "ticket": "ce"},
        ])
        app_state.data_status = DataStatus.READY

        response = TestClient(app).get(
            "/api/operations",
            params={"cu": "A", "moneda": "EUR/USD", "canal": "OA", "all_channels": True},
        )

        assert response.status_code == 200
        result = response.json()
        assert result["total"] == 1
        assert result["operations"][0]["ticket"] == "oa"
        assert result["operations"][0]["canal"] == "OA"
        assert result["operations"][0]["recordType"] == "operation"
        assert result["operations"][0]["status"] == "Aceptada"
        assert result["operations"][0]["accepted"] is True
    finally:
        app_state.clean = previous_clean
        app_state.report_clean = previous_report
        app_state.data_status = previous_status


def test_api_multimoneda_devuelve_tasas_rof_y_tres_escenarios(monkeypatch):
    previous = {
        key: getattr(app_state, key)
        for key in ("profiles", "payload", "model_results", "acceptance_state", "benchmark_index")
    }
    try:
        app_state.profiles = pd.DataFrame([{
            "cu": "A", "median_spread": 80, "min_spread": 60,
            "max_spread": 120, "total_transactions": 10,
        }])
        app_state.payload = {"clients": [{
            "cu": "A", "scores": {"neg": 50, "rel": 50, "price": 50},
            "stats": {"medianAccepted": 80, "spreadThreshold": 120},
        }]}
        app_state.model_results = {"client_median_lookup": {}, "portfolio_median_spread": 80}
        app_state.acceptance_state = {"mode": "heuristica_base"}
        app_state.benchmark_index = {}
        monkeypatch.setattr(
            "kyo.market.infrastructure.data_provider.get_spot_quote",
            lambda pair: {"pair": pair, "rate": 1.15 if pair == "EUR/USD" else 3.4,
                          "source": "test", "stale": False},
        )
        monkeypatch.setattr(
            "kyo.pricing.presentation.api._vol_snapshot",
            lambda: ({"available": True, "regime": "Estable", "volPremiumBps": 0}, 0),
        )
        response = TestClient(app).post("/api/pricing/simulate", json={
            "cu": "A", "product": "Spot", "tipo": "Venta", "currency": "EUR",
            "proposedSpread": 100, "volumeUSD": 100_000, "volumeBasis": "USD",
            "deskRate": 1.16, "usdPenReference": 9.9,
        })
        assert response.status_code == 200
        result = response.json()["result"]
        assert result["pair"] == "EUR/USD"
        assert result["clientRate"] > result["deskRate"]
        assert result["deskRateSource"] == "manual"
        assert result["usdPenReference"] == pytest.approx(9.9)
        assert result["usdPenSource"] == "manual"
        assert result["rofPen"] == pytest.approx(1000)
        assert set(result["scenarioRates"]) == {
            "minimumChargeable", "recommended", "maximumChargeable",
        }
        assert result["insufficientData"]

        automatic = TestClient(app).post("/api/pricing/simulate", json={
            "cu": "A", "product": "Spot", "tipo": "Venta", "currency": "EUR",
            "proposedSpread": 100, "volumeUSD": 100_000, "volumeBasis": "USD",
            "deskRate": 1.16,
        })
        assert automatic.status_code == 200
        automatic_result = automatic.json()["result"]
        assert automatic_result["usdPenReference"] == pytest.approx(3.4)
        assert automatic_result["usdPenSource"] == "test"

        payload = {
            "cu": "A", "product": "Spot", "tipo": "Compra", "currency": "JPY",
            "proposedSpread": 90, "volumeDIV": 15_000_000, "volumeBasis": "DIV",
            "deskRate": 150,
        }
        curve = TestClient(app).post("/api/pricing/curve", json=payload)
        assert curve.status_code == 200
        assert curve.json()["result"]["pair"] == "USD/JPY"
        assert curve.json()["result"]["volumeBasis"] == "DIV"
        batch = TestClient(app).post("/api/pricing/simulate-batch", json={
            "items": [{"id": "jpy", **payload}],
        })
        assert batch.status_code == 200
        assert batch.json()["results"][0]["id"] == "jpy"
        assert batch.json()["results"][0]["rofPen"] > 0
    finally:
        for key, value in previous.items():
            setattr(app_state, key, value)


def test_simulador_expone_controles_y_flag_multimoneda():
    source = Path("web/simulator.jsx").read_text(encoding="utf-8")
    assert 'label="Moneda / par"' in source
    assert "TC base mesa" in source
    assert "Volumen ${currency}" in source
    assert "Datos insuficientes · fallback activo" in source
    assert "volumeBasis" in source
    assert 'onChange={e => setUsdPenManual(e.target.value)}' in source
    assert 'setVolumeDIV(Math.max(0, Number(e.target.value) || 0))' in source
    assert "Spread histórico · {selectedPair}" in source
    assert "Últimas cotizaciones · {selectedPair}" in source
    assert '["Fecha", "Producto", "Moneda", "Volumen operado", "ROF PEN", "Spread", "Estado", ""]' in source
    assert 'moneda: selectedPair' in source
    assert "setPairOperations" in source
    assert "data.operations.map(simNormalizeOperation)" in source
    assert 'product === "divisas"' in source
    assert '"Volumen operado"' in source
    assert 'fmt.usd(volumeUsd) + " USD"' in source
    assert 'params.set("canal", "OA")' in source
    assert "const status = simQuoteStatus(q)" in source
    assert 'q.status || (q.accepted ? "Aceptada" : "Rechazada")' not in source
    assert 'fill={yearIndex ? "var(--green-700)" : "var(--blue)"}' in source
    assert 'strokeDasharray={yearIndex ? undefined : "6 4"}' not in source
    assert 'strokeDasharray={yearIndex ? undefined : "3 2"}' not in source
    assert 'fill={yearIndex ? color : "var(--surface)"}' not in source
    assert "<SimAnnualComparison activity={act}" in source


def test_migracion_y_csv_de_cotizaciones_preservan_campos_fx(tmp_path):
    conn = sqlite3.connect(tmp_path / "legacy-quotes.db")
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE quotes (
      id TEXT PRIMARY KEY, fecha TEXT, cu TEXT, cliente TEXT, producto TEXT, moneda TEXT,
      tipo TEXT, volumen_usd REAL, spread REAL, tc REAL, estado TEXT, trader TEXT, canal TEXT,
      motivo_rechazo TEXT, spread_competidor REAL, contraoferta REAL, notas TEXT,
      sim_meta TEXT, source TEXT, created_at TEXT, updated_at TEXT)""")
    _ensure_quote_fx_columns(conn)
    columns = {row[1] for row in conn.execute("PRAGMA table_info(quotes)")}
    assert {"volumen_div", "tc_tr", "usd_pen_reference", "rof_pen",
            "quote_convention", "volume_basis", "quality_flags"} <= columns

    saved = quote_repository.insert_and_get(conn, {
        "id": "fx-1", "cu": "A", "cliente": "Cliente A", "producto": "Spot",
        "moneda": "EUR/USD", "tipo": "Venta", "volumen_usd": 115_000,
        "volumen_div": 100_000, "spread": 100, "spread_source": 98,
        "tc": 1.16, "tc_tr": 1.15, "usd_pen_reference": 3.4,
        "rof_pen": 1_150, "quote_convention": "usd_per_div",
        "volume_basis": "DIV", "quality_flags": "",
    })
    assert saved["volumen_div"] == pytest.approx(100_000)
    csv_text = quote_repository.export_csv(conn).decode("utf-8-sig")
    assert "volumen_div" in csv_text.splitlines()[0]
    assert "EUR/USD" in csv_text
    conn.close()


def test_mercado_spot_solo_usa_valor_real_o_ultimo_real_en_cache(monkeypatch):
    previous = dict(market_provider._LAST_VALID_SPOT)
    market_provider._LAST_VALID_SPOT.clear()
    try:
        monkeypatch.setattr(market_provider, "fetch_currency_api_spot", lambda pair: 1.15)
        fresh = market_provider.get_spot_quote("EUR/USD")
        assert fresh["rate"] == pytest.approx(1.15)
        assert fresh["stale"] is False

        monkeypatch.setattr(market_provider, "fetch_currency_api_spot", lambda pair: None)
        stale = market_provider.get_spot_quote("EUR/USD")
        assert stale["rate"] == pytest.approx(1.15)
        assert stale["stale"] is True
        assert "caché" in stale["source"]

        missing = market_provider.get_spot_quote("USD/CNY")
        assert missing["rate"] is None
    finally:
        market_provider._LAST_VALID_SPOT.clear()
        market_provider._LAST_VALID_SPOT.update(previous)
