"""Cobertura del motor de Reportes FX portado a kyo.reports."""

from __future__ import annotations

import io
import unittest
from pathlib import Path

import pandas as pd

from kyo.reports.domain.engine import (
    analyze_operations,
    export_workbook,
    finalize_operations,
    normalize_group_progress,
    normalize_target_source,
    normalize_targets,
)


OPS_COLUMNS = ["date", "client", "cu", "operation_type", "channel", "spread", "volume", "rof", "executive", "product"]

OPS_ROWS = [
    ["2025-01-10", "Cliente A", "1", "Compra", "MD", 10, 1000, 100, "FIORELLA MATOS PACHECO", "TRADING"],
    ["2026-01-10", "Cliente A", "1", "Compra", "MD", 12, 1200, 130, "FIORELLA MATOS PACHECO", "TRADING"],
    ["2026-01-11", "Cliente B", "2", "Venta", "MD", 14, 1800, 170, "FIORELLA MATOS PACHECO", "FORWARD"],
]

CORP_OPS_ROWS = [
    ["2025-01-10", "Cliente A", "1", "Compra", "MD", 10, 1000, 90, "ANDREA STEPHANIE DUPEYRAT DIAZ", "TRADING"],
    ["2026-01-10", "Cliente A", "1", "Compra", "MD", 12, 1200, 100, "ANDREA STEPHANIE DUPEYRAT DIAZ", "TRADING"],
    ["2026-01-11", "Cliente B", "2", "Venta", "MD", 14, 1800, 200, "GONZALES HERNANDEZ ANGIE KATHERINE", "FORWARD"],
]

TARGETS = """AÑO,Mes,Meta,ROF,MONTO USD (formateado),Avance,nombres
2025,ENERO,,243447,5368920,,FIORELLA MATOS PACHECO
2026,ENERO,279613,290984,5433377,104 %,FIORELLA MATOS PACHECO
2026,JULIO,306966,,,,FIORELLA MATOS PACHECO
""".encode("utf-8")


def _operations_frame(rows):
    return pd.DataFrame(rows, columns=OPS_COLUMNS)


def corporate_progress_xlsx() -> bytes:
    frame = pd.DataFrame([
        ["GRUPO 1", "Total", "10,000", "4,000", "40 %"],
        ["GRUPO 1", "ANDREA STEPHANIE DUPEYRAT DIAZ", "6,000", "2,500", "42 %"],
        ["GRUPO 1", "GONZALES HERNANDEZ ANGIE KATHERINE", "4,000", "1,500", "38 %"],
        ["Total", "", "10,000", "4,000", "40 %"],
    ], columns=["Level1", "Level2", "Meta", "ROF", "Avance"])
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False)
    return output.getvalue()


class ReportsEngineTest(unittest.TestCase):
    def test_finalize_operations_normalizes_canonical_frame(self):
        frame, _ = finalize_operations(_operations_frame(OPS_ROWS))
        self.assertEqual(3, len(frame))
        self.assertEqual("Spot", frame.iloc[0]["product"])
        self.assertEqual("FIORELLA MATOS PACHECO", frame.iloc[0]["executive_key"])

    def test_finalize_operations_drops_rows_with_zero_volume(self):
        rows = OPS_ROWS + [["2026-02-01", "Cliente C", "3", "Compra", "MD", 5, 0, 0, "FIORELLA MATOS PACHECO", "TRADING"]]
        frame, warnings = finalize_operations(_operations_frame(rows))
        self.assertEqual(3, len(frame))
        self.assertEqual(1, len(warnings))

    def test_reads_target_csv_and_recalculates_progress(self):
        frame, _ = normalize_targets(TARGETS, "metas.csv")
        january = frame[(frame.year == 2026) & (frame.month == 1)].iloc[0]
        july = frame[(frame.year == 2026) & (frame.month == 7)].iloc[0]
        self.assertEqual(279613, january.target)
        self.assertEqual(290984, january.official_rof)
        self.assertTrue(pd.isna(july.official_rof))
        self.assertTrue(pd.isna(july.official_volume))

    def test_official_targets_drive_rof_and_detail_drives_breakdown(self):
        operations, _ = finalize_operations(_operations_frame(OPS_ROWS))
        result = analyze_operations(operations, "operaciones activas", TARGETS, "metas.csv", cutoff="2026-01-31")
        dashboard = result.payload["dashboard"]
        january = dashboard["charts"]["rof"]["rows"][0]
        self.assertEqual(290984, january["rof_2026"])
        self.assertEqual(2, dashboard["summary"]["current_clients"])
        self.assertAlmostEqual(13.0, dashboard["summary"]["current_spread"])
        progress = dashboard["tables"]["progress"][0]["progress"]
        self.assertAlmostEqual(290984 / 279613 * 100, progress)
        self.assertEqual(290984 - 300, result.reconciliation.iloc[1]["rof_difference"] * -1)
        self.assertEqual("operaciones activas", result.payload["files"]["operations"])

    def test_full_monthly_csv_keeps_future_2026_targets(self):
        content = (Path(__file__).parent / "fixtures" / "reports" / "metas_fiorella.csv").read_bytes()
        operations, _ = finalize_operations(_operations_frame(OPS_ROWS))
        result = analyze_operations(
            operations, "operaciones activas", content, "metas_fiorella.csv",
            cutoff="2026-06-30", target_schema="banca_negocio_mensual",
        )
        rows = result.payload["dashboard"]["charts"]["rof"]["rows"]
        self.assertEqual(12, len(rows))
        self.assertEqual(
            [
                ("Enero", 279613), ("Febrero", 260972), ("Marzo", 298254),
                ("Abril", 300329), ("Mayo", 290318), ("Junio", 320351),
                ("Julio", 306966), ("Agosto", 306966), ("Septiembre", 297064),
                ("Octubre", 308829), ("Noviembre", 319124), ("Diciembre", 319124),
            ],
            [(row["label"], row["target"]) for row in rows],
        )
        self.assertEqual(("Septiembre", 297064), (rows[8]["label"], rows[8]["target"]))
        self.assertEqual(("Octubre", 308829), (rows[9]["label"], rows[9]["target"]))
        self.assertIsNone(rows[7]["rof_2026"])
        self.assertIsNone(rows[11]["rof_2026"])

    def test_explicit_schema_rejects_the_other_layout(self):
        with self.assertRaisesRegex(ValueError, "no corresponde a Banca Empresa"):
            normalize_target_source(TARGETS, "metas.csv", schema="corporativa_grupos")

    def test_banca_empresa_alias_selects_group_layout(self):
        schema, frame, warnings = normalize_target_source(
            corporate_progress_xlsx(), "avance_grupos.xlsx", schema="banca_empresa",
        )
        self.assertEqual("corporativa_grupos", schema)
        self.assertEqual(4, len(frame))
        self.assertEqual([], warnings)

    def test_detects_corporate_group_excel_and_separates_totals(self):
        content = corporate_progress_xlsx()
        schema, frame, warnings = normalize_target_source(content, "avance_grupos.xlsx")
        self.assertEqual("corporativa_grupos", schema)
        self.assertEqual(2, len(frame[frame.row_type == "executive"]))
        self.assertEqual(1, len(frame[frame.row_type == "group_total"]))
        self.assertEqual(1, len(frame[frame.row_type == "grand_total"]))
        self.assertEqual(10000, frame[frame.row_type == "grand_total"].iloc[0].target)
        self.assertEqual([], warnings)

    def test_corporate_excel_replaces_personal_targets(self):
        operations, _ = finalize_operations(_operations_frame(CORP_OPS_ROWS))
        result = analyze_operations(
            operations, "operaciones activas", corporate_progress_xlsx(), "avance_grupos.xlsx",
            cutoff="2026-01-31",
        )
        dashboard = result.payload["dashboard"]
        self.assertEqual("corporativa_grupos", result.payload["source_schema"])
        self.assertEqual(10000, dashboard["summary"]["current_target"])
        self.assertEqual(4000, dashboard["summary"]["current_rof"])
        self.assertEqual(40, dashboard["summary"]["current_progress"])
        self.assertEqual(2, len(dashboard["group_progress"]["executives"]))
        self.assertEqual(300, dashboard["charts"]["rof"]["rows"][0]["rof_2026"])
        self.assertEqual(-2400, result.group_reconciliation.iloc[0]["rof_difference"])
        self.assertTrue(result.reconciliation.empty)

        workbook = pd.ExcelFile(io.BytesIO(export_workbook(result)))
        self.assertIn("Avance por grupo", workbook.sheet_names)
        self.assertIn("Conciliacion grupos", workbook.sheet_names)
        self.assertNotIn("Metas normalizadas", workbook.sheet_names)


if __name__ == "__main__":
    unittest.main()
