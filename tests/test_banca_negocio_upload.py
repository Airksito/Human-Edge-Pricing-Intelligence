"""Cobertura del upload de Banca Negocio y filtro de canal MD."""

from __future__ import annotations

import io
import unittest

import pandas as pd

from kyo.operations.application import clean, ingest
from kyo.operations.domain.models import IngestResult


BN_COLUMNS = [
    "Fecha Laboral", "Nombre Cliente", "DOC / RUC", "CU", "Moneda",
    "Tipo Ope", "Canal", "Canal de Atención", "Ticket", "Spread",
    "Volumen USD", "ROF", "USD/PEN", "USD/PENTR", "DIV/USD",
    "DIV/USDTR", "Volumen DIV", "Trader", "Nivel 1", "Nivel 2",
    "Nivel 3", "Ejecutivo", "Cód Murex", "Num Ope", "Fecha CAM",
    "Hora", "Tipo Transacción",
]


def _banca_negocio_df() -> pd.DataFrame:
    rows = [
        {
            "Fecha Laboral": "2026-05-01",
            "Nombre Cliente": "Cliente MD",
            "DOC / RUC": "20111111111",
            "CU": 60657,
            "Moneda": "USD",
            "Tipo Ope": "Compra",
            "Canal": "MD",
            "Canal de Atención": "Banca Negocio",
            "Ticket": "T1",
            "Spread": 12,
            "Volumen USD": 10000,
            "ROF": 120,
            "USD/PEN": 3.7,
            "USD/PENTR": 3.701,
            "DIV/USD": None,
            "DIV/USDTR": None,
            "Volumen DIV": None,
            "Trader": "Trader A",
            "Nivel 1": "Cartera A",
            "Nivel 2": "Zona",
            "Nivel 3": "Subzona",
            "Ejecutivo": "Ejecutivo A",
            "Cód Murex": "MX1",
            "Num Ope": "OP1",
            "Fecha CAM": "2026-05-01",
            "Hora": "10:00",
            "Tipo Transacción": "TRADING",
        },
        {
            "Fecha Laboral": "01/05/2026",
            "Nombre Cliente": "Cliente CE",
            "DOC / RUC": "20222222222",
            "CU": 60658,
            "Moneda": "USD",
            "Tipo Ope": "Venta",
            "Canal": "CE",
            "Canal de Atención": "MESA DE DINERO",
            "Ticket": "T2",
            "Spread": 15,
            "Volumen USD": 20000,
            "ROF": 150,
            "USD/PEN": 3.7,
            "USD/PENTR": 3.702,
            "DIV/USD": None,
            "DIV/USDTR": None,
            "Volumen DIV": None,
            "Trader": "Trader B",
            "Nivel 1": "Cartera B",
            "Nivel 2": "Zona",
            "Nivel 3": "Subzona",
            "Ejecutivo": "Ejecutivo B",
            "Cód Murex": "MX2",
            "Num Ope": "OP2",
            "Fecha CAM": "01/05/2026",
            "Hora": "11:00",
            "Tipo Transacción": None,
        },
    ]
    return pd.DataFrame(rows, columns=BN_COLUMNS)


class BancaNegocioUploadTest(unittest.TestCase):
    def test_banca_negocio_detects_schema_and_filters_canal_md_only(self) -> None:
        df = _banca_negocio_df()
        shuffled = df[list(reversed(BN_COLUMNS))]
        result = clean.normalize(IngestResult(shuffled, "negocio.csv", row_count=len(shuffled)))

        self.assertEqual("banca_negocio", result.meta["detected_schema"])
        self.assertEqual(2, result.row_count)
        self.assertEqual(0, result.meta["dropped_non_md_channel"])
        self.assertEqual(["Mesa de dinero", "Mesa de dinero"], result.df["canal"].tolist())
        self.assertEqual(["Spot", "Spot"], result.df["producto"].tolist())
        self.assertIn("canal_atencion", result.df.columns)

    def test_banca_negocio_csv_and_excel_ingest_share_clean_contract(self) -> None:
        df = _banca_negocio_df().iloc[:1]

        csv_bytes = df.to_csv(index=False).encode("utf-8-sig")
        csv_result = clean.normalize(ingest.load(csv_bytes, "negocio.csv"), schema_hint="banca_negocio")
        self.assertEqual(1, csv_result.row_count)
        self.assertEqual("0000060657", csv_result.df["cu"].iloc[0])

        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df.to_excel(writer, index=False)
        excel_result = clean.normalize(ingest.load(buf.getvalue(), "negocio.xlsx"), schema_hint="banca_negocio")
        self.assertEqual(1, excel_result.row_count)
        self.assertEqual("Mesa de dinero", excel_result.df["canal"].iloc[0])

    def test_empresa_corporativa_keeps_md_and_drops_other_channels(self) -> None:
        df = pd.DataFrame([
            {"Fecha Laboral": "2026-05-01", "CU": "1", "Nombre Cliente": "A", "Producto": "Spot", "Moneda": "USD", "Tipo Ope": "Compra", "Volumen USD": 100, "Spread": 10, "Canal": "MD", "Ticket": "T1", "Trader": "Mesa"},
            {"Fecha Laboral": "2026-05-01", "CU": "2", "Nombre Cliente": "B", "Producto": "Spot", "Moneda": "USD", "Tipo Ope": "Compra", "Volumen USD": 100, "Spread": 10, "Canal": "CE", "Ticket": "T2", "Trader": "Mesa"},
        ])
        result = clean.normalize(IngestResult(df, "empresa.csv", row_count=len(df)), schema_hint="empresa_corporativa")

        self.assertEqual(1, result.row_count)
        self.assertEqual("0000000001", result.df["cu"].iloc[0])
        self.assertEqual("Mesa de dinero", result.df["canal"].iloc[0])

    def test_forced_wrong_schema_fails_clearly(self) -> None:
        with self.assertRaisesRegex(ValueError, "Banca Negocio"):
            clean.normalize(
                IngestResult(_banca_negocio_df(), "negocio.csv", row_count=2),
                schema_hint="empresa_corporativa",
            )

    def test_institucional_uses_sectorista_as_trader(self) -> None:
        row = {
            "Fecha Laboral": "2026-05-01",
            "CU": 123,
            "Nombre Cliente": "Institución A",
            "Producto": "Spot",
            "Moneda": "USD",
            "Tipo Ope": "Compra",
            "ROF": 100,
            "Volumen DIV": 0,
            "Volumen USD": 10_000,
            "Spread": 10,
            "USD/PEN": 3.5,
            "DIV/USD": None,
            "USD/PENTR": 3.501,
            "DIV/USDTR": None,
            "Canal": "MD",
            "OFICINA": "Lima",
            "Cód Murex": "M1",
            "Cód Told": "T1",
            "Ticket": "1",
            "Nivel 1": "EDUCACIÓN",
            "Nivel 2": "COLEGIOS",
            "Sectorista": "ANGELLA PAMELA CARBAJAL CABALLER",
            "STRUCTURE": "ESTRUCTURA",
        }
        result = clean.normalize(
            IngestResult(pd.DataFrame([row]), "institucional.xlsx", row_count=1)
        )
        self.assertEqual("banca_institucional", result.meta["detected_schema"])
        self.assertEqual("ANGELLA PAMELA CARBAJAL CABALLER", result.df["trader"].iloc[0])
        self.assertEqual("EDUCACIÓN", result.df["cartera"].iloc[0])
        self.assertEqual("COLEGIOS", result.df["level2"].iloc[0])
        self.assertEqual("0000000123", result.df["cu"].iloc[0])


if __name__ == "__main__":
    unittest.main()
