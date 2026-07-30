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
