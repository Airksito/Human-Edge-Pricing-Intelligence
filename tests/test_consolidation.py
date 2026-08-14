from io import BytesIO

import pandas as pd

from kyo.operations.application.consolidation import (
    consolidate_operation_files,
)


def _detail_bytes(rows: list[list]) -> bytes:
    frame = pd.DataFrame(
        rows,
        columns=[
            "Fecha Laboral",
            "CU",
            "Nombre Cliente",
            "Producto",
            "Moneda",
            "Tipo Ope",
            "Volumen USD",
            "Spread",
            "Canal",
            "Ticket",
            "Trader",
        ],
    )
    return frame.to_csv(index=False).encode("utf-8-sig")


def test_consolidates_multiple_portfolios_into_one_workbook():
    shared = [
        "2026-07-01", "123", "Cliente Uno", "Spot", "USD",
        "Compra", 100_000, 12, "MD", "T-1", "Mesa A",
    ]
    empresa = _detail_bytes([
        shared,
        [
            "2026-07-02", "456", "Cliente Dos", "Forward", "USD",
            "Venta", 250_000, 15, "MD", "T-2", "Mesa A",
        ],
    ])
    corpo = _detail_bytes([[
        "2026-07-03", "789", "Cliente Tres", "Spot", "USD",
        "Compra", 300_000, 10, "MD", "T-3", "Mesa B",
    ]])

    result = consolidate_operation_files([
        (empresa, "Detalle_Empresa.csv", "empresa", "auto"),
        (corpo, "Detalle_Corpo.csv", "corpo", "auto"),
    ])

    assert result.files == 2
    assert result.rows == 3
    assert result.clients == 3
    workbook = pd.ExcelFile(BytesIO(result.workbook))
    assert workbook.sheet_names == ["Consolidado", "Resumen"]
    consolidated = pd.read_excel(
        BytesIO(result.workbook), sheet_name="Consolidado"
    )
    assert consolidated.columns[:2].tolist() == [
        "tipo_cartera", "archivo_origen"
    ]
    assert set(consolidated["tipo_cartera"]) == {
        "Banca Empresa", "Banca Corporativa"
    }
    assert set(consolidated["cu"].astype(str).str.zfill(10)) == {
        "0000000123", "0000000456", "0000000789"
    }


def test_consolidation_removes_exact_duplicates_from_same_portfolio():
    row = [[
        "2026-07-01", "123", "Cliente Uno", "Spot", "USD",
        "Compra", 100_000, 12, "MD", "T-1", "Mesa A",
    ]]
    content = _detail_bytes(row)
    result = consolidate_operation_files([
        (content, "Empresa_1.csv", "empresa", "auto"),
        (content, "Empresa_2.csv", "empresa", "auto"),
    ])

    assert result.source_rows == 2
    assert result.rows == 1
    assert result.duplicates_removed == 1


def test_consolidation_rejects_non_operation_file():
    content = b"Cliente,VPC,Segmento\nCliente Uno,Ana,Empresa\n"
    try:
        consolidate_operation_files([
            (content, "Clientes-VPC.csv", "vpc", "auto"),
        ])
    except ValueError as exc:
        assert "Detalle de Operaciones" in str(exc)
    else:
        raise AssertionError("Expected a validation error")


def test_real_estate_remains_a_separate_portfolio_when_consolidated():
    regular = _detail_bytes([[
        "2026-07-01", "60657", "Proyecto Inmobiliario Uno S.A.C.",
        "Spot", "USD", "Compra", 100_000, 12, "MD", "T-1", "Mesa A",
    ]])
    real_estate = pd.DataFrame([{
        "FECLABORAL": "2026-07-02",
        "SECTORISTA": "Sectorista Inmobiliario",
        "CLIENTE": "Proyecto Inmobiliario Dos S.A.C.",
        "GRUPO ECONOMICO": "Grupo Inmobiliario Demo",
        "CODUNICO": "60657",
        "NUM_DOC": "20999993002",
        "TICKET": "RE-2",
        "CANGEN": "BANCA NEGOCIO",
        "CANAL": "MD",
        "TIPO_OP": "Venta",
        "UTILIDAD": 420,
        "MONTO_USD": 150_000,
        "MONEDA": "USD",
        "CODOPERACION": "OP-RE-2",
        "NUM_OP": "10002",
        "PRODUCTO": "Forward",
        "SPREAD": 16,
        "FLAG": "REAL ESTATE",
    }]).to_csv(index=False).encode("utf-8-sig")

    result = consolidate_operation_files([
        (regular, "Negocio.csv", "banca_negocio", "auto"),
        (
            real_estate,
            "Negocio_Real_Estate.csv",
            "real_estate",
            "banca_negocio_real_estate",
        ),
    ])
    consolidated = pd.read_excel(
        BytesIO(result.workbook), sheet_name="Consolidado"
    )

    assert result.rows == 2
    assert set(consolidated["tipo_cartera"]) == {
        "Banca Negocio", "Banca Inmobiliaria"
    }
    regular_row = consolidated[
        consolidated["tipo_cartera"] == "Banca Negocio"
    ].iloc[0]
    real_estate_row = consolidated[
        consolidated["tipo_cartera"] == "Banca Inmobiliaria"
    ].iloc[0]
    assert regular_row["nombre_cliente"] == "Proyecto Inmobiliario Uno S.A.C."
    assert real_estate_row["nombre_cliente"] == "Grupo Inmobiliario Demo"
    assert real_estate_row["cliente_legal"] == "Proyecto Inmobiliario Dos S.A.C."


def test_consolidation_processes_only_selected_channels():
    content = _detail_bytes([
        ["2026-07-01", "123", "Mesa", "Spot", "USD", "Compra", 100_000, 12, "MD", "T-1", "Mesa A"],
        ["2026-07-02", "456", "Digital", "Spot", "USD", "Compra", 120_000, 11, "CE", "T-2", "Mesa A"],
    ])

    result = consolidate_operation_files(
        [(content, "Detalle_Empresa.csv", "empresa", "auto")],
        selected_channels=["electronico"],
    )
    consolidated = pd.read_excel(BytesIO(result.workbook), sheet_name="Consolidado")

    assert result.rows == 1
    assert consolidated.iloc[0]["nombre_cliente"] == "Digital"
    assert consolidated.iloc[0]["canal"] == "Canal electrónico"
