"""El cotizador solo mira lo cotizado en mesa de dinero."""

from __future__ import annotations

import pandas as pd
import pytest

from kyo.operations.application.clean import _filter_md_channel
from kyo.pricing.application.acceptance import _prepare_rows
from kyo.shared.domain.channel import (
    channel_key,
    is_explicitly_other_channel,
    is_mesa_channel,
)


@pytest.mark.parametrize("valor", [
    "Mesa de dinero", "MESA DE DINERO", "mesa de dinero",
    "MD", "md", "MD - Mesa", "Mesa", "MESA", "Mesa de cambios",
])
def test_variantes_de_mesa_se_reconocen(valor):
    """Regresión: 'Mesa' a secas se descartaba y un libro entero se perdía."""
    assert is_mesa_channel(valor)


@pytest.mark.parametrize("valor", [
    "Digital", "Tienda", "App", "Home Banking", "Banca Digital",
    "Telefonico", "Sucursal", "Web", "Cajero",
])
def test_otros_canales_se_descartan(valor):
    assert not is_mesa_channel(valor)
    assert is_explicitly_other_channel(valor)


def test_canal_vacio_no_es_negacion():
    """Sin canal declarado no se descarta: la carga manual suele omitirlo."""
    for vacio in (None, "", "   "):
        assert not is_mesa_channel(vacio)
        assert not is_explicitly_other_channel(vacio)
    assert channel_key(None) == ""


def test_el_libro_conserva_mesa_y_descarta_el_resto():
    df = pd.DataFrame({
        "canal": ["Mesa de dinero", "Digital", "MD", "Tienda", "Mesa"],
        "spread": [10, 20, 11, 30, 12],
    })
    avisos: list[str] = []
    limpio, descartadas = _filter_md_channel(df, avisos)
    assert descartadas == 2
    assert len(limpio) == 3
    assert set(limpio["spread"]) == {10, 11, 12}
    assert set(limpio["canal"]) == {"Mesa de dinero"}


def test_la_calibracion_ignora_cotizaciones_de_otros_canales():
    quotes = [
        {"estado": "aceptada", "spread": 10, "cu": "A", "canal": "Mesa de dinero"},
        {"estado": "rechazada", "spread": 90, "cu": "A", "canal": "Digital"},
        {"estado": "aceptada", "spread": 12, "cu": "A", "canal": "MD"},
        {"estado": "rechazada", "spread": 80, "cu": "A", "canal": "Tienda"},
    ]
    filas = _prepare_rows(quotes, {"A": 11.0}, 20.0)
    assert len(filas) == 2
    assert sorted(f["spread"] for f in filas) == [10.0, 12.0]


def test_la_calibracion_conserva_cotizaciones_sin_canal():
    quotes = [
        {"estado": "aceptada", "spread": 10, "cu": "A"},
        {"estado": "rechazada", "spread": 40, "cu": "A", "canal": ""},
    ]
    assert len(_prepare_rows(quotes, {"A": 11.0}, 20.0)) == 2
