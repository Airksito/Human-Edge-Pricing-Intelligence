"""Tests del pipeline intradía Bloomberg: parser BQuant, RV diaria, HAR-RV,
perfil horario, repositorio y prioridad de fuentes en el vol provider."""

from __future__ import annotations

import math
import random
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from kyo.market.application.intraday import (
    daily_realized_vol,
    har_forecast,
    hour_profile,
    parse_bars,
)


def _synthetic_csv(days: int = 60, minutes: int = 240, seed: int = 5,
                   header: str = "datetime,close", vol: float = 0.0004,
                   start: date = date(2026, 3, 2)) -> bytes:
    """Export sintético estilo BQuant: barras 1-min, horario Lima 8:00–12:00."""
    random.seed(seed)
    rate = 3.75
    lines = [header]
    d = start
    made = 0
    while made < days:
        if d.weekday() < 5:
            ts = datetime(d.year, d.month, d.day, 8, 0)
            for _ in range(minutes):
                rate *= 1 + random.gauss(0, vol)
                if header.startswith("datetime"):
                    lines.append(f"{ts.isoformat()},{rate:.5f}")
                else:
                    lines.append(f"{ts.date()},{ts.time()},{rate:.5f}")
                ts += timedelta(minutes=1)
            made += 1
        d += timedelta(days=1)
    return "\n".join(lines).encode()


def test_parse_bars_bquant_csv():
    bars, warnings = parse_bars(_synthetic_csv(days=5), "usdpen_1min.csv")
    assert len(bars) == 5 * 240
    assert list(bars.columns) == ["ts", "open", "high", "low", "close"]
    assert bars["close"].between(1.5, 8).all()
    assert not warnings


def test_parse_bars_date_time_separados_y_px_last():
    content = _synthetic_csv(days=3, header="DATE,TIME,PX_LAST")
    bars, _ = parse_bars(content, "export.csv")
    assert len(bars) == 3 * 240


def test_parse_bars_descarta_precios_fuera_de_rango():
    content = _synthetic_csv(days=3) + b"\n2026-03-20T08:00:00,150.0\n"
    bars, warnings = parse_bars(content, "x.csv")
    assert (bars["close"] <= 8).all()
    assert any("fuera del rango" in w for w in warnings)


def test_parse_bars_rechaza_archivo_sin_precio():
    try:
        parse_bars(b"datetime,foo\n2026-01-01T08:00,1\n", "x.csv")
        raise AssertionError("debió lanzar ValueError")
    except ValueError as exc:
        assert "precio" in str(exc)


def test_daily_realized_vol_y_har():
    bars, _ = parse_bars(_synthetic_csv(days=60), "x.csv")
    daily = daily_realized_vol(bars)
    assert len(daily) == 60
    assert (daily["vol_daily"] > 0).all()

    fc = har_forecast(daily)
    assert fc["available"]
    assert fc["model"] == "HAR-RV"
    assert fc["forecastAnnualizedPct"] > 0
    assert fc["harCoefficients"] is not None
    # La vol pronosticada debe tener el orden de magnitud de la simulada:
    # vol 1-min de 0.0004 → diaria ≈ 0.0004·√240 ≈ 0.62%
    assert 0.2 < fc["forecastDailyVolPct"] < 2.0


def test_har_cae_a_ewma_con_pocos_dias():
    bars, _ = parse_bars(_synthetic_csv(days=15), "x.csv")
    fc = har_forecast(daily_realized_vol(bars))
    assert fc["available"]
    assert fc["model"].startswith("EWMA")


def test_hour_profile():
    bars, _ = parse_bars(_synthetic_csv(days=10), "x.csv")
    prof = hour_profile(bars)
    horas = {h["hour"] for h in prof["hours"]}
    assert horas <= {8, 9, 10, 11, 12}
    assert prof["peakLabel"] is not None
    assert abs(sum(h["sharePct"] for h in prof["hours"]) - 100) < 1.5


def test_repositorio_y_prioridad_bloomberg():
    """Con barras persistidas, get_vol_context debe usar Bloomberg (HAR-RV)."""
    from kyo.shared.infrastructure import database as db
    from kyo.market.infrastructure import intraday_repository as repo
    from kyo.market.infrastructure import volatility_provider as vp

    tmp = Path(tempfile.mkdtemp()) / "intraday_test.db"
    db.connect(tmp)
    try:
        conn = db.get_conn()
        # Serie que termina "hoy" para pasar el filtro de frescura.
        end = date.today()
        start = end - timedelta(days=90)
        random.seed(9)
        rate, rows = 3.75, []
        d = start
        while d <= end:
            if d.weekday() < 5:
                ts = datetime(d.year, d.month, d.day, 8, 0)
                for _ in range(120):
                    rate *= 1 + random.gauss(0, 0.0004)
                    rows.append({"ts": ts, "open": None, "high": None, "low": None, "close": rate})
                    ts += timedelta(minutes=1)
            d += timedelta(days=1)
        inserted = repo.upsert_bars(conn, pd.DataFrame(rows))
        assert inserted == len(rows)

        st = repo.status(conn)
        assert st["bars"] == len(rows) and st["days"] >= 60

        # Re-subir lo mismo no duplica (INSERT OR REPLACE por (pair, ts)).
        repo.upsert_bars(conn, pd.DataFrame(rows))
        assert repo.status(conn)["bars"] == len(rows)

        vp.invalidate_cache()
        ctx = vp.get_vol_context(use_cache=False)
        assert ctx["available"]
        assert "Bloomberg" in ctx["source"]
        assert ctx["forecast"]["model"].endswith("(Bloomberg 1-min)")
        assert ctx["forecast"]["peakHoursLabel"] is not None
        assert ctx["hourProfile"]
    finally:
        vp.invalidate_cache()
        db.close()


# ---------------------------------------------------------------------------
# Endpoint batch: POST /api/market/intraday con varios archivos


def _api_client(tmp_name: str):
    """TestClient + BD temporal. El caller cierra con db.close()."""
    from fastapi.testclient import TestClient
    from kyo.bootstrap import app
    from kyo.shared.infrastructure import database as db

    db.connect(Path(tempfile.mkdtemp()) / tmp_name)
    return TestClient(app), db


def _post_files(client, payload: list[tuple[str, bytes]]):
    return client.post(
        "/api/market/intraday",
        files=[("files", (name, content, "text/csv")) for name, content in payload],
    )


def test_endpoint_un_solo_archivo_sigue_funcionando():
    from kyo.market.infrastructure import volatility_provider as vp
    client, db = _api_client("intraday_single.db")
    try:
        resp = _post_files(client, [("ventana.csv", _synthetic_csv(days=10))])
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] and data["filesProcessed"] == 1 and data["filesFailed"] == 0
        assert data["rows"] == 10 * 240
        assert data["store"]["bars"] == 10 * 240
    finally:
        vp.invalidate_cache()
        db.close()


def test_endpoint_batch_merge_de_ventanas_en_una_carga():
    """Dos ventanas contiguas en un POST → la serie combinada, en una transacción."""
    from kyo.market.infrastructure import volatility_provider as vp
    from kyo.shared.infrastructure import upload_history_repository as history_db

    client, db = _api_client("intraday_batch.db")
    try:
        ventana_a = _synthetic_csv(days=10, start=date(2026, 3, 2), seed=1)
        ventana_b = _synthetic_csv(days=10, start=date(2026, 3, 16), seed=2)
        resp = _post_files(client, [("a.csv", ventana_a), ("b.csv", ventana_b)])
        assert resp.status_code == 200
        data = resp.json()
        assert data["filesProcessed"] == 2 and data["filesFailed"] == 0
        assert data["rows"] == 20 * 240
        assert data["store"]["bars"] == 20 * 240 and data["store"]["days"] == 20
        assert data["daysInFile"] == 20
        assert [f["status"] for f in data["files"]] == ["processed", "processed"]

        historial = history_db.list_for(db.get_conn(), "intraday")
        assert len(historial) == 2
        assert all(h["status"] == "processed" for h in historial)

        # Re-subir una de las ventanas no duplica (dedupe por (pair, ts)).
        resp2 = _post_files(client, [("a_de_nuevo.csv", ventana_a)])
        assert resp2.status_code == 200
        assert resp2.json()["store"]["bars"] == 20 * 240
    finally:
        vp.invalidate_cache()
        db.close()


def test_endpoint_archivo_corrupto_no_aborta_el_lote():
    from kyo.market.infrastructure import volatility_provider as vp
    from kyo.shared.infrastructure import upload_history_repository as history_db

    client, db = _api_client("intraday_partial.db")
    try:
        resp = _post_files(client, [
            ("buena.csv", _synthetic_csv(days=5)),
            ("rota.csv", b"esto,no,es\nun,export,valido\n"),
        ])
        assert resp.status_code == 200
        data = resp.json()
        assert data["filesProcessed"] == 1 and data["filesFailed"] == 1
        assert data["store"]["bars"] == 5 * 240
        estados = {f["filename"]: f["status"] for f in data["files"]}
        assert estados == {"buena.csv": "processed", "rota.csv": "error"}

        historial = {h["filename"]: h["status"] for h in history_db.list_for(db.get_conn(), "intraday")}
        assert historial == {"buena.csv": "processed", "rota.csv": "error"}
    finally:
        vp.invalidate_cache()
        db.close()


def test_endpoint_todos_corruptos_devuelve_400():
    from kyo.market.infrastructure import volatility_provider as vp
    client, db = _api_client("intraday_allbad.db")
    try:
        resp = _post_files(client, [("x.csv", b"col1,col2\n1,2\n"), ("y.csv", b"basura")])
        assert resp.status_code == 400
        assert "Ningún archivo" in resp.json()["detail"]
    finally:
        vp.invalidate_cache()
        db.close()


def test_endpoint_cap_de_archivos_413():
    from kyo.market.infrastructure import volatility_provider as vp
    client, db = _api_client("intraday_cap.db")
    try:
        muchos = [(f"v{i}.csv", b"datetime,close\n") for i in range(51)]
        resp = _post_files(client, muchos)
        assert resp.status_code == 413
    finally:
        vp.invalidate_cache()
        db.close()
