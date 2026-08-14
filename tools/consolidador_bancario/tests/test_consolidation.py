from io import BytesIO
from pathlib import Path
import sys
import unittest

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from consolidation import (
    consolidate_operation_files,
    inspect_channel_values,
    inspect_operation_file,
    normalize_source,
)


def detail_bytes(rows):
    frame = pd.DataFrame(rows, columns=[
        "Fecha Laboral", "CU", "Nombre Cliente", "Producto", "Moneda",
        "Tipo Ope", "Volumen USD", "Spread", "Canal", "Ticket", "Trader",
    ])
    return frame.to_csv(index=False).encode("utf-8-sig")


def banca_negocio_bytes():
    columns = [
        "Fecha Laboral", "Nombre Cliente", "CU", "Producto", "Moneda",
        "Tipo Ope", "Canal", "Canal de Atención", "Volumen USD", "Spread",
        "Ticket", "Trader", "ROF", "Fecha CAM", "Num Ope", "Tipo Transacción",
    ]
    rows = [
        ["2026-07-01", "Cliente Mesa", "1", "Spot", "USD", "Compra", "MD", "Banca Negocio", 100000, 10, "T1", "Trader A", 100, "2026-07-01", "OP1", "TRADING"],
        ["2026-07-02", "Cliente Web", "2", "Spot", "USD", "Venta", "CE", "MESA DE DINERO", 200000, 12, "T2", "Trader B", 240, "2026-07-02", "OP2", "TRADING"],
        ["2026-07-03", "Cliente Agencia", "3", "Spot", "USD", "Compra", "TIENDA", "Agencia Norte", 300000, 14, "T3", "Trader C", 420, "2026-07-03", "OP3", "TRADING"],
    ]
    return pd.DataFrame(rows, columns=columns).to_csv(index=False).encode("utf-8-sig")


def enterprise_position_bytes():
    columns = [
        "Fecha Laboral", "CU", "Nombre Cliente", "Producto", "Moneda",
        "Tipo Ope", "ROF", "Volumen DIV", "Volumen USD", "Spread",
        "USD/PEN", "DIV/USD", "USD/PENTR", "DIV/USDTR", "Origen comercial",
        "Col P", "Col Q", "Col R", "Ticket", "Trader",
        "Col U", "Col V", "Col W", "Col X", "Col Y",
    ]
    rows = [
        ["2026-07-01", "1", "Mesa", "Spot", "USD", "Compra", 100, 100000, 100000, 10, 3.5, 1, 3.5, 1, "MD", "", "", "", "T1", "A", "", "", "", "", ""],
        ["2026-07-02", "2", "Digital", "Spot", "USD", "Compra", 120, 100000, 100000, 12, 3.5, 1, 3.5, 1, "CE", "", "", "", "T2", "B", "", "", "", "", ""],
    ]
    return pd.DataFrame(rows, columns=columns).to_csv(index=False).encode("utf-8-sig")


class ConsolidationTests(unittest.TestCase):
    def test_inspects_and_suggests_portfolio(self):
        content = detail_bytes([["2026-07-01", "123", "Cliente Uno", "Spot", "USD", "Compra", 100000, 12, "MD", "T-1", "Mesa A"]])
        result = inspect_operation_file(content, "Detalle_Empresa.csv")
        self.assertEqual(result["validRows"], 1)
        self.assertEqual(result["suggestedPortfolio"], "empresa")
        self.assertEqual(result["detectedSchema"], "empresa_corporativa")

    def test_consolidates_and_removes_duplicates(self):
        content = detail_bytes([["01/07/2026", "123", "Cliente Uno", "Spot", "USD", "Compra", 100000, 12, "Mesa de Dinero", "T-1", "Mesa A"]])
        result = consolidate_operation_files([
            (content, "Empresa_1.csv", "empresa", "auto"),
            (content, "Empresa_2.csv", "empresa", "auto"),
        ])
        self.assertEqual(result.files, 2)
        self.assertEqual(result.rows, 1)
        self.assertEqual(result.duplicates_removed, 1)
        workbook = pd.ExcelFile(BytesIO(result.workbook))
        self.assertEqual(workbook.sheet_names, ["Consolidado", "Resumen"])

    def test_rejects_file_without_required_columns(self):
        with self.assertRaisesRegex(ValueError, "faltan columnas requeridas"):
            inspect_operation_file(b"Cliente,VPC,Segmento\nUno,Ana,Empresa\n", "clientes.csv")

    def test_blanks_client_names_but_keeps_the_column(self):
        content = detail_bytes([["2026-07-01", "123", "Cliente Uno", "Spot", "USD", "Compra", 100000, 12, "MD", "T-1", "Mesa A"]])
        result = consolidate_operation_files(
            [(content, "Empresa.csv", "empresa", "auto")],
            blank_client_names=True,
        )

        exported = pd.read_excel(
            BytesIO(result.workbook), sheet_name="Consolidado"
        )
        self.assertIn("nombre_cliente", exported.columns)
        self.assertTrue(exported["nombre_cliente"].isna().all())
        self.assertEqual("0000000123", str(exported.loc[0, "cu"]).zfill(10))

    def test_banca_negocio_detects_g_h_and_filters_exact_selected_contents(self):
        content = banca_negocio_bytes()

        inventory = inspect_channel_values(content, "Banca_Negocio.csv", "banca_negocio")
        fields = {item["field"]: item for item in inventory}
        self.assertEqual("G", fields["canal"]["columnLetter"])
        self.assertEqual("H", fields["canal_atencion"]["columnLetter"])
        self.assertEqual(
            {"MD", "CE", "TIENDA"},
            {item["value"] for item in fields["canal"]["values"]},
        )
        self.assertEqual(
            {"Banca Negocio", "MESA DE DINERO", "Agencia Norte"},
            {item["value"] for item in fields["canal_atencion"]["values"]},
        )

        selected = normalize_source(
            content,
            "Banca_Negocio.csv",
            "banca_negocio",
            selected_channel_values={
                "canal": ["CE"],
                "canal_atencion": ["Agencia Norte"],
            },
        )

        self.assertEqual({"0000000002", "0000000003"}, set(selected.frame["cu"]))
        self.assertEqual(2, len(selected.frame))

    def test_enterprise_banks_fall_back_to_column_o(self):
        content = enterprise_position_bytes()
        for schema in ("banca_empresa", "banca_corpo", "banca_institucional"):
            with self.subTest(schema=schema):
                inventory = inspect_channel_values(content, "Detalle.csv", schema)
                channel = next(item for item in inventory if item["field"] == "canal")
                self.assertEqual("O", channel["columnLetter"])
                self.assertIn("posición", channel["detectedBy"])
                selected = normalize_source(
                    content, "Detalle.csv", schema,
                    selected_channel_values={"canal": ["CE"]},
                )
                self.assertEqual(["0000000002"], selected.frame["cu"].tolist())

    def test_legacy_layout_falls_back_to_column_i(self):
        columns = [
            "Fecha Laboral", "CU", "Nombre Cliente", "Producto", "Moneda",
            "Tipo Ope", "Volumen USD", "Spread", "Origen", "Ticket", "Trader",
        ]
        row = ["2026-07-01", "1", "Mesa", "Spot", "USD", "Compra", 100000, 10, "MD", "T1", "A"]
        content = pd.DataFrame([row], columns=columns).to_csv(index=False).encode("utf-8-sig")
        inventory = inspect_channel_values(content, "Legado.csv", "empresa_corporativa")
        self.assertEqual("I", inventory[0]["columnLetter"])
        self.assertIn("posición", inventory[0]["detectedBy"])

    def test_inmobiliaria_detects_cangen_and_applies_or(self):
        columns = [
            "FECLABORAL", "Sectorista", "Cliente", "Grupo Economico", "CODUNICO",
            "Num Doc", "CANGEN", "Canal", "Tipo OP", "Utilidad", "Monto USD",
            "CODOPERACION", "Num OP", "Producto", "Spread", "Flag",
        ]
        rows = [
            ["2026-07-01", "Ana", "Proyecto Uno", "Grupo Uno", "1", "", "Red comercial", "CE", "Compra", 100, 100000, "", "1", "Spot", 10, ""],
            ["2026-07-02", "Ana", "Proyecto Dos", "Grupo Dos", "2", "", "Mesa", "MD", "Compra", 120, 100000, "", "2", "Spot", 12, ""],
        ]
        content = pd.DataFrame(rows, columns=columns).to_csv(index=False).encode("utf-8-sig")
        inventory = inspect_channel_values(content, "Inmobiliaria.csv", "banca_negocio_real_estate")
        fields = {item["field"]: item for item in inventory}
        self.assertEqual("G", fields["canal_general"]["columnLetter"])
        self.assertEqual("H", fields["canal"]["columnLetter"])
        selected = normalize_source(
            content, "Inmobiliaria.csv", "banca_negocio_real_estate",
            selected_channel_values={"canal": ["MD"], "canal_general": ["Red comercial"]},
        )
        self.assertEqual({"0000000001", "0000000002"}, set(selected.frame["cu"]))

    def test_reports_manual_schema_conflict_before_filtering(self):
        with self.assertRaisesRegex(ValueError, "formato seleccionado.*Banca Empresa.*Banca Negocio"):
            normalize_source(
                banca_negocio_bytes(), "Negocio.csv", "banca_empresa",
                selected_channel_values={"canal": ["MD"]},
            )


if __name__ == "__main__":
    unittest.main()
