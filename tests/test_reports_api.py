"""Cobertura HTTP del router de Reportes FX."""

from __future__ import annotations

import io
import unittest

import pandas as pd
from fastapi.testclient import TestClient

from kyo.bootstrap import app
from kyo.shared.application.state import DataStatus, app_state


TARGETS = ("AÑO,Mes,Meta,ROF,MONTO USD (formateado),Avance,nombres\n"
           "2026,ENERO,1000,300,20000,30 %,FIORELLA MATOS PACHECO\n").encode()


def _clean_frame():
    return pd.DataFrame([
        {"fecha_laboral": pd.Timestamp("2026-01-10"), "cu": "0000001", "nombre_cliente": "Cliente A",
         "producto": "Spot", "moneda": "USD", "tipo_ope": "Compra", "canal": "MD",
         "volumen_usd": 1200.0, "spread": 12.0, "rof": 130, "trader": "Trader A",
         "cartera": "Cartera A", "ejecutivo": "FIORELLA MATOS PACHECO"},
    ])


class ReportsApiTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        app_state.reset()

    def test_context_reports_not_ready_without_active_dataset(self):
        app_state.reset()
        response = self.client.get("/api/reports/context")
        self.assertEqual(200, response.status_code)
        self.assertFalse(response.json()["ready"])

    def test_analyze_without_active_dataset_returns_400(self):
        app_state.reset()
        response = self.client.post(
            "/api/reports/analyze",
            files={"targets_file": ("metas.csv", TARGETS, "text/csv")},
            data={"cutoff": "2026-01-31", "target_schema": "banca_negocio_mensual"},
        )
        self.assertEqual(400, response.status_code)

    def test_analyze_and_export_round_trip(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        app_state.filename = "operaciones.xlsx"
        response = self.client.post(
            "/api/reports/analyze",
            files={"targets_file": ("metas.csv", TARGETS, "text/csv")},
            data={"cutoff": "2026-01-31", "target_schema": "banca_negocio_mensual"},
        )
        self.assertEqual(200, response.status_code, response.text)
        token = response.json()["token"]

        export_response = self.client.get(f"/api/reports/export/{token}")
        self.assertEqual(200, export_response.status_code)
        self.assertEqual(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            export_response.headers["content-type"],
        )
        workbook = pd.ExcelFile(io.BytesIO(export_response.content))
        self.assertIn("Resumen mensual", workbook.sheet_names)

    def test_export_with_unknown_token_returns_404(self):
        response = self.client.get("/api/reports/export/no-existe")
        self.assertEqual(404, response.status_code)


if __name__ == "__main__":
    unittest.main()
