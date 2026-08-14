"""El caché de predicciones pertenece a UN libro, no al día.

Al cargar un detalle nuevo el mismo día, ``/api/featured`` devolvía las
predicciones del libro anterior —el caché en disco solo validaba la fecha—. Sus
CU no existen en el roster nuevo, así que Inicio los filtraba a todos y mostraba
"Sin clientes con probabilidad para hoy en la cartera activa." con el libro
recién cargado.
"""

from __future__ import annotations

import json
from datetime import date

import pandas as pd
import pytest

from kyo.forecasting.application import service


@pytest.fixture(autouse=True)
def cache_en_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "CACHE_PATH", str(tmp_path / "featured_cache.json"))
    monkeypatch.setattr(service, "MODEL_DIR", str(tmp_path))


def _book(rows: int, first_cu: int = 1) -> pd.DataFrame:
    return pd.DataFrame({
        "cu": [f"{first_cu + index:010d}" for index in range(rows)],
        "fecha_laboral": pd.date_range("2026-07-01", periods=rows, freq="D"),
        "volumen_usd": [100_000.0] * rows,
    })


def _cache(key: str | None, today: date) -> dict:
    payload = {
        "ok": True, "date": today.isoformat(), "horizon": "day",
        "featureSchema": list(service.FEATURE_SCHEMA),
        "cacheSchemaVersion": service.CACHE_SCHEMA_VERSION,
        "clients": [{"cu": "0000000001", "probability": 0.7}],
    }
    if key is not None:
        payload["datasetKey"] = key
    return payload


# --- Huella del libro ------------------------------------------------------

def test_dos_libros_distintos_tienen_huellas_distintas():
    assert service.dataset_key(_book(10)) != service.dataset_key(_book(20))
    assert service.dataset_key(_book(10)) != service.dataset_key(_book(10, first_cu=500))


def test_el_mismo_libro_da_siempre_la_misma_huella():
    assert service.dataset_key(_book(10)) == service.dataset_key(_book(10))


def test_un_libro_vacio_no_revienta():
    assert service.dataset_key(pd.DataFrame()) == ""
    assert service.dataset_key(None) == ""


# --- Alcance del caché -----------------------------------------------------

def test_el_cache_del_libro_anterior_no_se_sirve_al_libro_nuevo():
    today = date.today()
    anterior, nuevo = _book(10), _book(20)
    service.save_cached_featured(_cache(service.dataset_key(anterior), today))

    assert service.load_cached_featured(today, key=service.dataset_key(nuevo)) is None


def test_el_cache_del_mismo_libro_si_se_reutiliza():
    today = date.today()
    libro = _book(10)
    service.save_cached_featured(_cache(service.dataset_key(libro), today))

    cached = service.load_cached_featured(today, key=service.dataset_key(libro))

    assert cached is not None and cached["clients"][0]["cu"] == "0000000001"


def test_un_cache_sin_huella_se_descarta():
    """Lo escribió una versión anterior; no se puede atribuir a ningún libro."""
    today = date.today()
    service.save_cached_featured(_cache(None, today))

    assert service.load_cached_featured(today, key=service.dataset_key(_book(10))) is None


def test_el_cache_de_ayer_sigue_caducando():
    libro = _book(10)
    service.save_cached_featured(_cache(service.dataset_key(libro), date(2020, 1, 1)))

    assert service.load_cached_featured(date.today(), key=service.dataset_key(libro)) is None


def test_las_predicciones_viajan_estampadas_con_su_libro():
    libro = _book(10)
    stored = json.loads(json.dumps(_cache(service.dataset_key(libro), date.today())))

    assert stored["datasetKey"] == service.dataset_key(libro)
