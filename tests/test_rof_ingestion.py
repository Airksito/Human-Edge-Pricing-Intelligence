"""Lectura del ROF y de los importes del libro en las cinco bancas.

El ROF es el numerador de la relación canónica del proyecto
(``ROF_PEN = volumen_usd × spread / 10.000``). Si una banca lo pierde en la
ingesta, el margen desaparece de perfiles, cotizaciones y Cotizador sin que
nada avise, así que el contrato se fija aquí para todos los layouts.
"""

from __future__ import annotations

import pandas as pd
import pytest

from kyo.operations.application import clean
from kyo.operations.domain.models import IngestResult
from kyo.operations.domain.catalog import COLUMN_MAP


# --- Encabezados -----------------------------------------------------------

@pytest.mark.parametrize("header", [
    "ROF", "Rof", "rof", "ROF ", "ROF PEN", "ROF (PEN)", "ROF S/",
    "ROF SOLES", "ROF TOTAL", "R.O.F.", "UTILIDAD", "Utilidad",
    "UTILIDAD (PEN)",
])
def test_los_alias_de_rof_del_libro_mapean_al_campo_canonico(header):
    assert COLUMN_MAP[clean._column_key(header)] == "rof"


# --- Celdas en texto -------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    (400.0, 400.0),
    ("400", 400.0),
    ("400.00", 400.0),
    ("1,116.00", 1116.0),      # miles US
    ("1.116,00", 1116.0),      # miles ES
    ("1 116,00", 1116.0),      # miles con espacio
    ("S/ 400", 400.0),         # símbolo de moneda
    ("S/ 1,116.50", 1116.5),
    ("(150)", -150.0),         # negativo contable
    ("-150", -150.0),
    ("", None),
    ("   ", None),
    ("n/a", None),
])
def test_los_importes_en_texto_del_export_se_leen_como_numero(raw, expected):
    result = clean._to_number(pd.Series([raw])).iloc[0]
    if expected is None:
        assert pd.isna(result)
    else:
        assert result == pytest.approx(expected)


# --- Contrato por banca ----------------------------------------------------

_LAYOUTS = {
    "banca_institucional": (
        ["Fecha Laboral", "CU", "Nombre Cliente", "Producto", "Moneda",
         "Tipo Ope", "ROF", "Volumen DIV", "Volumen USD", "Spread", "USD/PEN",
         "DIV/USD", "USD/PENTR", "DIV/USDTR", "Canal", "OFICINA", "Cód Murex",
         "Cód Told", "Ticket", "Nivel 1", "Nivel 2", "Sectorista", "STRUCTURE"],
        ["2026-07-01", "123", "CLI", "TRADING", "USD", "Compra", "S/ 1,116.00",
         0, "100,000.00", "10.7", "3.75", None, "3.754", None, "MD", "LIMA",
         "M", "T", "TK", "INST", "SEG", "JUAN", "INST"],
    ),
    "banca_empresa": (
        ["Fecha Laboral", "CU", "Nombre Cliente", "Producto", "Moneda",
         "Tipo Ope", "ROF", "Volumen DIV", "Volumen USD", "Spread", "USD/PEN",
         "DIV/USD", "USD/PENTR", "DIV/USDTR", "Canal", "DOC / RUC",
         "Cód Murex", "Cód Told", "Ticket", "Trader de la Cartera Actual",
         "Nivel 1", "Nivel 2", "Nivel 3", "Ejecutivo", "Structure"],
        ["2026-07-01", "123", "CLI", "Spot", "USD", "Compra", "S/ 1,116.00",
         0, "100,000.00", "10.7", "3.75", None, "3.754", None, "MD", "20100",
         "M", "T", "TK", "MESA FX", "N1", "N2", "N3", "ANA", "EST"],
    ),
    "banca_corpo": (
        ["Fecha Laboral", "CU", "Nombre Cliente", "Producto", "Moneda",
         "Tipo Ope", "ROF", "Volumen DIV", "Volumen USD", "Spread", "USD/PEN",
         "DIV/USD", "USD/PENTR", "DIV/USDTR", "Canal", "DOC / RUC",
         "Cód Murex", "Cód Told", "Ticket", "Nivel 1", "Nivel 2", "SECTORISTA",
         "STRUCTURE", "TYPOLOGY_GROUP", "Trader Cartera Actual"],
        ["2026-07-01", "123", "CLI", "Spot", "USD", "Compra", "S/ 1,116.00",
         0, "100,000.00", "10.7", "3.75", None, "3.754", None, "MD", "20100",
         "M", "T", "TK", "N1", "N2", "LUCIA", "EST", "TIPO", "MESA FX"],
    ),
    "banca_negocio": (
        ["Fecha Laboral", "Nombre Cliente", "DOC / RUC", "CU", "Moneda",
         "Tipo Ope", "Canal", "Canal de Atención", "Ticket", "Spread",
         "Volumen USD", "ROF", "USD/PEN", "USD/PENTR", "DIV/USD", "DIV/USDTR",
         "Volumen DIV", "Trader", "Nivel 1", "Nivel 2", "Nivel 3", "Ejecutivo",
         "Cód Murex", "Num Ope", "Fecha CAM", "Hora", "Tipo Transacción"],
        ["2026-07-01", "CLI", "20100", "123", "USD", "Compra", "MD", "MD",
         "TK", "10.7", "100,000.00", "S/ 1,116.00", "3.75", "3.754", None,
         None, 0, "MESA FX", "N1", "N2", "N3", "ANA", "M", "1", "2026-07-01",
         "10:00", "TRADING"],
    ),
}


@pytest.mark.parametrize("schema", sorted(_LAYOUTS))
def test_cada_banca_lee_el_rof_del_libro_aunque_venga_formateado(schema):
    columns, row = _LAYOUTS[schema]
    frame = pd.DataFrame([row], columns=columns)

    result = clean.normalize(
        IngestResult(df=frame, filename=f"{schema}.xlsx", row_count=1),
        schema_hint=schema,
        selected_channels=["todos"],
    )

    assert result.df["rof"].iloc[0] == pytest.approx(1116.0)
    assert result.df["volumen_usd"].iloc[0] == pytest.approx(100_000.0)


def test_avisa_cuando_la_columna_rof_existe_pero_no_trae_numeros():
    """Un ROF ilegible hoy se pierde en silencio y vacía el margen."""
    columns, row = _LAYOUTS["banca_institucional"]
    row = list(row)
    row[6] = "no disponible"
    frame = pd.DataFrame([row], columns=columns)

    result = clean.normalize(
        IngestResult(df=frame, filename="inst.xlsx", row_count=1),
        schema_hint="banca_institucional",
        selected_channels=["todos"],
    )

    assert any("ROF" in warning for warning in result.warnings), result.warnings


def test_avisa_cuando_el_libro_no_trae_columna_rof():
    """Sin columna ROF el margen se vacía en toda la app; debe decirlo."""
    columns, row = _LAYOUTS["banca_institucional"]
    columns = [c for i, c in enumerate(columns) if i != 6]
    row = [v for i, v in enumerate(row) if i != 6]
    frame = pd.DataFrame([row], columns=columns)

    result = clean.normalize(
        IngestResult(df=frame, filename="inst.xlsx", row_count=1),
        schema_hint="banca_institucional",
        selected_channels=["todos"],
    )

    assert "rof" not in result.df.columns
    assert any("ROF" in warning for warning in result.warnings), result.warnings


# --- El ROF ausente no puede viajar como cero ------------------------------

def _clean_frame(schema: str, rof_value) -> pd.DataFrame:
    columns, row = _LAYOUTS[schema]
    row = list(row)
    row[columns.index("ROF")] = rof_value
    return clean.normalize(
        IngestResult(df=pd.DataFrame([row], columns=columns),
                     filename=f"{schema}.xlsx", row_count=1),
        schema_hint=schema,
        selected_channels=["todos"],
    ).df


@pytest.mark.parametrize("rof_value", ["", None])
def test_el_rof_vacio_viaja_como_nulo_en_las_cotizaciones_del_perfil(rof_value):
    """``S/ 0`` en el perfil se leía como margen cero real, no como sin dato."""
    from kyo.operations.application.payload import _build_all_quotes

    df = _clean_frame("banca_empresa", rof_value)
    quotes = _build_all_quotes(df, {"0000000123": "CLI"})

    assert quotes and quotes[0]["rofPen"] is None


@pytest.mark.parametrize("rof_value", ["", None])
def test_el_rof_vacio_viaja_como_nulo_en_api_operations(rof_value):
    """Mismo contrato para el detalle paginado que consume Operaciones."""
    from kyo.operations.presentation.api import _ops_from_df

    operations = _ops_from_df(_clean_frame("banca_negocio", rof_value))

    assert operations and operations[0]["rof"] is None


def test_el_rof_del_libro_sigue_llegando_a_las_dos_vistas():
    from kyo.operations.application.payload import _build_all_quotes
    from kyo.operations.presentation.api import _ops_from_df

    df = _clean_frame("banca_empresa", "S/ 1,116.00")

    assert _build_all_quotes(df, {"0000000123": "CLI"})[0]["rofPen"] == pytest.approx(1116.0)
    assert _ops_from_df(df)[0]["rof"] == pytest.approx(1116.0)
