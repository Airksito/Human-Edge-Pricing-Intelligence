"""Tests de los disparos de recalibración del modelo de aceptación."""
from __future__ import annotations

import pandas as pd

from kyo.operations.application.orchestrator import _refit_acceptance
from kyo.shared.application.state import app_state


def test_refit_acceptance_con_quotes_etiquetadas():
    # Sembrar quotes etiquetadas directamente en la tabla.
    from kyo import settings as config
    from kyo.shared.infrastructure import database as db
    from kyo.shared.infrastructure.database import connection_scope
    from kyo.quotes.infrastructure import repository as qdb

    # Asegurar conexión a la BD real (los tests se corren desde la raíz del repo).
    try:
        db.get_conn()
    except RuntimeError:
        db.connect(config.DB_PATH)

    rows = []
    for _ in range(10):
        rows.append({"cu": "0000001", "spread": 12.0, "estado": "aceptada",
                     "volumen_usd": 1_000_000, "producto": "Spot", "tipo": "Compra",
                     "source": "test"})
    for _ in range(10):
        rows.append({"cu": "0000001", "spread": 40.0, "estado": "rechazada",
                     "volumen_usd": 1_000_000, "producto": "Spot", "tipo": "Compra",
                     "source": "test"})
    with connection_scope() as conn:
        qdb.upsert_many(conn, rows)

    app_state.model_results = {"client_median_lookup": {"0000001": 20.0},
                               "portfolio_median_spread": 20.0}
    _refit_acceptance()
    assert app_state.acceptance_state is not None
    assert app_state.acceptance_state["mode"] in ("heuristica_calibrada", "ml")

    # Limpieza
    with connection_scope() as conn:
        conn.execute("DELETE FROM quotes WHERE source = 'test'")
        conn.commit()


def test_import_rejected_dispara_refit(monkeypatch):
    import kyo.quotes.presentation.api as quotes_api
    called = {"n": 0}

    def _fake_refit():
        called["n"] += 1

    monkeypatch.setattr(quotes_api, "_refit_acceptance_bg", _fake_refit)

    import asyncio, io
    from fastapi import UploadFile
    csv = ("Fecha;CU;Nombre Cliente;Producto;Moneda;Tipo Ope;Spread Cotizado;Estado;"
           "Motivo Rechazo;Spread Competidor;Contraoferta;Volumen USD;Trader;Notas\n"
           "2026-07-20;0000001;ACME;Spot;USD;Compra;40;Rechazada;precio;35;;1000000;T1;\n")
    up = UploadFile(filename="rechazos.csv", file=io.BytesIO(csv.encode("utf-8")))
    resp = asyncio.run(quotes_api.import_rejected_quotes(up))
    assert resp["ok"] is True
    assert called["n"] == 1

    from kyo.shared.infrastructure.database import connection_scope
    with connection_scope() as conn:
        conn.execute("DELETE FROM quotes WHERE source = 'upload_rechazos'")
        conn.commit()


def test_benchmark_source_helper():
    from kyo.pricing.presentation.api import _benchmark_source
    # Refleja la cascada de service._benchmark: RF lookup -> mediana cliente -> cartera -> default.
    assert _benchmark_source(rf_bench=12.0, profile={}, portfolio=20.0) == "cliente_mediana"
    assert _benchmark_source(rf_bench=None, profile={"median_spread": 15.0}, portfolio=20.0) == "cliente_mediana"
    assert _benchmark_source(rf_bench=None, profile={}, portfolio=20.0) == "cartera"
    assert _benchmark_source(rf_bench=None, profile={}, portfolio=None) == "fallback_default"
