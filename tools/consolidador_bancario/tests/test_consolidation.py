from io import BytesIO
from pathlib import Path
import sys
import unittest

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from consolidation import consolidate_operation_files, inspect_operation_file


def detail_bytes(rows):
    frame = pd.DataFrame(rows, columns=[
        "Fecha Laboral", "CU", "Nombre Cliente", "Producto", "Moneda",
        "Tipo Ope", "Volumen USD", "Spread", "Canal", "Ticket", "Trader",
    ])
    return frame.to_csv(index=False).encode("utf-8-sig")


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


if __name__ == "__main__":
    unittest.main()
