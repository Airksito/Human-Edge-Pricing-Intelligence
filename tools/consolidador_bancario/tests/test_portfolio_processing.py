from io import BytesIO
from pathlib import Path
import sys
import unittest

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from consolidation import consolidate_operation_files
from kyo.operations.application.consolidation import (
    consolidate_operation_files as consolidate_from_principal,
)


def detail_bytes() -> bytes:
    frame = pd.DataFrame([
        {
            "Fecha Laboral": "2025-04-15", "CU": "123",
            "Nombre Cliente": "Cliente Uno", "Producto": "Spot",
            "Moneda": "USD", "Tipo Ope": "Compra", "ROF": 100,
            "Volumen DIV": 0, "Volumen USD": 10_000, "Spread": 100,
            "USD/PEN": 3.7, "DIV/USD": None, "USD/PENTR": 3.71,
            "DIV/USDTR": None, "Canal": "MD", "DOC / RUC": "201",
            "Cód Murex": "M1", "Cód Told": "T1", "Ticket": "1",
            "Trader de la Cartera Actual": "Trader A", "Nivel 1": "Cartera A",
            "Nivel 2": "Nivel A", "Nivel 3": "Nivel B",
            "Ejecutivo": "Ejecutivo A", "Structure": "S",
        },
        {
            "Fecha Laboral": "2026-04-15", "CU": "123",
            "Nombre Cliente": "Cliente Uno", "Producto": "Spot",
            "Moneda": "USD", "Tipo Ope": "Venta", "ROF": 240,
            "Volumen DIV": 0, "Volumen USD": 20_000, "Spread": 120,
            "USD/PEN": 3.7, "DIV/USD": None, "USD/PENTR": 3.69,
            "DIV/USDTR": None, "Canal": "MD", "DOC / RUC": "201",
            "Cód Murex": "M2", "Cód Told": "T2", "Ticket": "2",
            "Trader de la Cartera Actual": "Trader A", "Nivel 1": "Cartera A",
            "Nivel 2": "Nivel A", "Nivel 3": "Nivel B",
            "Ejecutivo": "Ejecutivo A", "Structure": "S",
        },
    ])
    return frame.to_csv(index=False).encode("utf-8-sig")


def vpc_bytes() -> bytes:
    frame = pd.DataFrame([{
        "CODUNICOCLI": "123",
        "RUC": "20123456789",
        "NOMBRE COMPLETO": "Cliente Uno",
        "BANCA": "EMPRESA",
        "BANCA_MARKET": "MARKET A",
        "NOMBRE_JEFE": "Jefe A",
        "ENCARGADO": "Ejecutivo VPC",
        "SEGMENTACION_2": "SEG A",
        "¿Tiene Cuenta?": "CTA PEN",
        "FLG_BORROWER": "SI",
        "SOW DIR IBK": "35%",
        "SOW INDIR IBK": 40,
        "IMP_2025": 100,
        "EXP_2025": 50,
        "IMP a Abr-26": 300,
        "EXP a Abr-26": 200,
        "ROF_2024": 10,
        "ROF_2025": 20,
        "ROF a Jun26": 30,
        "IZI_IBK_2025": 1_000,
        "IZI_OB_2025": 2_000,
        "TIENE_PRODUCTO_DES": "RECA |POS",
        "NOTIENE_PRODUCTO_DES": "PROV. OUT |PROV. IN",
        "EGP_VENTAS_TOTAL_202512": 900,
    }])
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, startrow=4, sheet_name="clientes")
    return output.getvalue()


class PortfolioProcessingTests(unittest.TestCase):
    def test_crosses_may_vpc_and_preserves_external_rof(self):
        result = consolidate_operation_files([
            (detail_bytes(), "Detalle_Empresa.csv", "empresa", "auto"),
            (vpc_bytes(), "VPC_Mayo.xlsx", "vpc", "auto"),
        ])
        workbook = pd.ExcelFile(BytesIO(result.workbook))
        self.assertEqual(
            ["Consolidado", "Operaciones_Unificadas", "VPC_Limpia", "Resumen"],
            workbook.sheet_names,
        )
        final = pd.read_excel(BytesIO(result.workbook), sheet_name="Consolidado")
        row = final.iloc[0]
        self.assertEqual("0000000123", str(row["CU"]).zfill(10))
        self.assertEqual("Trader A", row["TRADER"])
        self.assertEqual("Cartera A", row["CARTERA"])
        self.assertEqual("MARKET A", row["BANCA_MARKET"])
        self.assertEqual("PEN", row["CUENTAS"])
        self.assertAlmostEqual(0.35, row["SOW DIRECTAS"])
        self.assertAlmostEqual(0.40, row["SOW INDIRECTAS"])
        self.assertEqual(300, row["IMP_TOTAL"])
        self.assertEqual(200, row["EXP_TOTAL"])
        self.assertEqual(240, row["ROF_2026"])
        self.assertEqual(30, row["ROF_VPC_2026_REF"])
        self.assertEqual("RECA |POS", row["TIENE PRODUCTOS"])
        self.assertEqual("PROV. OUT |PROV. IN", row["NO TIENE PRODUCTOS"])

    def test_principal_uses_the_same_vpc_engine(self):
        result = consolidate_from_principal([
            (detail_bytes(), "Detalle_Empresa.csv", "empresa", "auto"),
            (vpc_bytes(), "VPC_Mayo.xlsx", "vpc", "auto"),
        ])
        workbook = pd.ExcelFile(BytesIO(result.workbook))
        self.assertEqual(
            ["Consolidado", "Operaciones_Unificadas", "VPC_Limpia", "Resumen"],
            workbook.sheet_names,
        )

    def test_blanks_client_names_in_vpc_workbook_without_removing_columns(self):
        result = consolidate_operation_files(
            [
                (detail_bytes(), "Detalle_Empresa.csv", "empresa", "auto"),
                (vpc_bytes(), "VPC_Mayo.xlsx", "vpc", "auto"),
            ],
            blank_client_names=True,
        )

        expected = {
            "Operaciones_Unificadas": "nombre_cliente",
            "VPC_Limpia": "NOMBRE COMPLETO",
        }
        for sheet, column in expected.items():
            exported = pd.read_excel(BytesIO(result.workbook), sheet_name=sheet)
            self.assertIn(column, exported.columns)
            self.assertTrue(exported[column].isna().all())


if __name__ == "__main__":
    unittest.main()
