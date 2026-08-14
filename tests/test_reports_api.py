"""Cobertura HTTP del router de Reportes FX."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from kyo.bootstrap import app
from kyo.reports.application import service
from kyo.shared.application.state import DataStatus, app_state
from kyo.shared.infrastructure import database


TARGETS = ("AÑO,Mes,Meta,ROF,MONTO USD (formateado),Avance,nombres\n"
           "2026,ENERO,1000,300,20000,30 %,FIORELLA MATOS PACHECO\n").encode()


def _clean_frame():
    return pd.DataFrame([
        {"fecha_laboral": pd.Timestamp("2026-01-10"), "cu": "0000001", "nombre_cliente": "Cliente A",
         "producto": "Spot", "moneda": "USD", "tipo_ope": "Compra", "canal": "MD",
         "volumen_usd": 1200.0, "spread": 12.0, "rof": 130, "trader": "Trader A",
         "cartera": "Cartera A", "ejecutivo": "FIORELLA MATOS PACHECO"},
    ])


def _corporate_targets() -> bytes:
    frame = pd.DataFrame([
        ["GRUPO 1", "Total", 1000, 300, "30 %"],
        ["GRUPO 1", "FIORELLA MATOS PACHECO", 1000, 300, "30 %"],
    ], columns=["Level1", "Level2", "Meta", "ROF", "Avance"])
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False)
    return output.getvalue()


class ReportsApiTest(unittest.TestCase):
    def setUp(self):
        app_state.reset()
        service.SESSIONS.clear()
        self.tempdir = tempfile.TemporaryDirectory()
        database.connect(Path(self.tempdir.name) / "reports-api.db")
        self.client = TestClient(app)

    def tearDown(self):
        app_state.reset()
        service.SESSIONS.clear()
        database.close()
        self.tempdir.cleanup()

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
            data={"cutoff": "2026-01-31"},
        )
        self.assertEqual(400, response.status_code)

    def test_analyze_and_export_round_trip(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        app_state.filename = "operaciones.xlsx"
        response = self.client.post(
            "/api/reports/analyze",
            files={"targets_file": ("metas.csv", TARGETS, "text/csv")},
            data={"cutoff": "2026-01-31"},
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
        self.assertEqual("metas.csv", response.json()["target"]["filename"])
        self.assertNotIn("content", response.json()["target"])

    def test_target_template_is_derived_from_solarized_operation_rof(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        app_state.filename = "operaciones.xlsx"

        response = self.client.get("/api/reports/target-template?dimension=executive")

        self.assertEqual(200, response.status_code, response.text)
        payload = response.json()
        self.assertEqual("Ejecutivo", payload["dimensionLabel"])
        self.assertEqual("FIORELLA MATOS PACHECO", payload["entities"][0]["name"])
        self.assertEqual(130, payload["entities"][0]["rof"])
        self.assertEqual(130, payload["actuals"][0]["actualRof"])
        self.assertEqual({"executive", "trader", "portfolio"}, {row["id"] for row in payload["dimensions"]})

        trader = self.client.get("/api/reports/target-template?dimension=trader")
        self.assertEqual(200, trader.status_code, trader.text)
        self.assertEqual("Trader A", trader.json()["entities"][0]["name"])

    def test_target_template_uses_all_channel_snapshot_not_pricing_subset(self):
        mesa_only = _clean_frame()
        electronic = _clean_frame().copy()
        electronic.loc[:, "canal"] = "WEB"
        electronic.loc[:, "rof"] = 270
        electronic.loc[:, "volumen_usd"] = 2400
        app_state.clean = mesa_only
        app_state.report_clean = pd.concat([mesa_only, electronic], ignore_index=True)
        app_state.data_status = DataStatus.READY
        app_state.filename = "operaciones.xlsx"

        response = self.client.get("/api/reports/target-template?dimension=executive")

        self.assertEqual(200, response.status_code, response.text)
        payload = response.json()
        self.assertEqual(2, payload["entities"][0]["operations"])
        self.assertEqual(400, payload["entities"][0]["rof"])
        self.assertEqual(400, payload["actuals"][0]["actualRof"])

    def test_editable_target_matrix_persists_by_portfolio_and_dimension(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        app_state.filename = "detalle-agosto.xlsx"
        values = {
            "FIORELLA MATOS PACHECO|2025|1": 900,
            "FIORELLA MATOS PACHECO|2026|1": 1000,
        }

        saved = self.client.post("/api/reports/target-matrix", json={
            "cartera": "Cartera A", "dimension": "executive", "values": values,
        })
        self.assertEqual(200, saved.status_code, saved.text)

        # El nombre del nuevo Excel no forma parte de la clave persistente.
        app_state.filename = "detalle-setiembre.xlsx"
        loaded = self.client.get(
            "/api/reports/target-template?cartera=Cartera%20A&dimension=executive"
        )
        self.assertEqual(200, loaded.status_code, loaded.text)
        self.assertEqual(values, loaded.json()["savedTargets"])
        self.assertIsNotNone(loaded.json()["targetsUpdatedAt"])

        trader = self.client.get(
            "/api/reports/target-template?cartera=Cartera%20A&dimension=trader"
        )
        self.assertEqual({}, trader.json()["savedTargets"])

    def test_editable_monthly_matrix_generates_report_without_upload(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        app_state.filename = "operaciones.xlsx"
        matrix = [
            {"name": "FIORELLA MATOS PACHECO", "year": 2025, "month": 1, "target": 900},
            {"name": "FIORELLA MATOS PACHECO", "year": 2026, "month": 1, "target": 1000},
        ]

        response = self.client.post("/api/reports/analyze", data={
            "targets_json": json.dumps(matrix),
            "dimension": "executive",
            "cutoff": "2026-01-31",
        })

        self.assertEqual(200, response.status_code, response.text)
        payload = response.json()
        self.assertEqual("banca_negocio_mensual", payload["source_schema"])
        self.assertEqual("Ejecutivo", payload["dimensionLabel"])
        january = payload["dashboard"]["charts"]["rof"]["rows"][0]
        self.assertEqual(900, january["target_2025"])
        self.assertEqual(1000, january["target_2026"])
        self.assertEqual(130, january["rof_2026"])
        self.assertEqual(130, payload["dashboard"]["summary"]["current_rof"])

    def test_editable_matrix_requires_at_least_one_entered_target(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        response = self.client.post("/api/reports/analyze", data={
            "targets_json": json.dumps([
                {"name": "FIORELLA MATOS PACHECO", "year": 2026, "month": 1, "target": None},
            ]),
            "dimension": "executive",
        })
        self.assertEqual(400, response.status_code)
        self.assertIn("al menos una meta mensual", response.json()["detail"])

    def test_target_history_upload_deduplicate_list_and_delete(self):
        first = self.client.post(
            "/api/reports/targets", files={"file": ("metas.csv", TARGETS, "text/csv")}
        )
        self.assertEqual(200, first.status_code, first.text)
        self.assertFalse(first.json()["deduplicated"])
        item = first.json()["item"]

        duplicate = self.client.post(
            "/api/reports/targets", files={"file": ("metas-renombradas.csv", TARGETS, "text/csv")}
        )
        self.assertEqual(200, duplicate.status_code, duplicate.text)
        self.assertTrue(duplicate.json()["deduplicated"])
        self.assertEqual(item["id"], duplicate.json()["item"]["id"])
        listing = self.client.get("/api/reports/targets")
        self.assertEqual(1, len(listing.json()["items"]))
        self.assertNotIn("content", listing.json()["items"][0])

        deleted = self.client.delete(f"/api/reports/targets/{item['id']}")
        self.assertEqual(200, deleted.status_code)
        self.assertEqual([], self.client.get("/api/reports/targets").json()["items"])
        self.assertEqual(404, self.client.delete(f"/api/reports/targets/{item['id']}").status_code)

    def test_target_upload_rejects_invalid_content(self):
        response = self.client.post(
            "/api/reports/targets", files={"file": ("metas.csv", b"not,a,target\n1,2,3", "text/csv")}
        )
        self.assertEqual(400, response.status_code)
        self.assertEqual([], self.client.get("/api/reports/targets").json()["items"])

    def test_oversized_target_returns_413_before_validation_for_both_endpoints(self):
        small_limit = 8
        oversized_invalid_content = b"x" * (small_limit + 1)
        with patch.object(service, "MAX_REPORT_TARGET_BYTES", small_limit):
            upload = self.client.post(
                "/api/reports/targets",
                files={"file": ("oversized.csv", oversized_invalid_content, "text/csv")},
            )
            direct_analyze = self.client.post(
                "/api/reports/analyze",
                files={"targets_file": ("oversized.csv", oversized_invalid_content, "text/csv")},
            )
        self.assertEqual(413, upload.status_code, upload.text)
        self.assertEqual(413, direct_analyze.status_code, direct_analyze.text)
        self.assertEqual([], self.client.get("/api/reports/targets").json()["items"])

    def test_analyze_by_saved_target_id(self):
        uploaded = self.client.post(
            "/api/reports/targets", files={"file": ("metas.csv", TARGETS, "text/csv")}
        ).json()["item"]
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        response = self.client.post(
            "/api/reports/analyze",
            data={"target_id": uploaded["id"], "cutoff": "2026-01-31"},
        )
        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual(uploaded["id"], response.json()["target"]["id"])
        self.assertIn(response.json()["token"], service.SESSIONS)

    def test_analyze_rejects_missing_both_and_both_sources(self):
        neither = self.client.post("/api/reports/analyze", data={"cutoff": "2026-01-31"})
        self.assertEqual(400, neither.status_code)
        both = self.client.post(
            "/api/reports/analyze",
            files={"targets_file": ("metas.csv", TARGETS, "text/csv")},
            data={"target_id": "saved-id"},
        )
        self.assertEqual(400, both.status_code)

    def test_analyze_unknown_target_id_returns_404(self):
        response = self.client.post("/api/reports/analyze", data={"target_id": "missing"})
        self.assertEqual(404, response.status_code)

    def test_analyze_auto_detects_corporate_group_excel(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        app_state.filename = "operaciones.xlsx"
        response = self.client.post(
            "/api/reports/analyze",
            files={
                "targets_file": (
                    "avance_corporativa.xlsx",
                    _corporate_targets(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                ),
            },
            data={"cutoff": "2026-01-31"},
        )
        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual("corporativa_grupos", response.json()["source_schema"])
        self.assertTrue(response.json()["dashboard"]["group_progress"]["available"])

    def test_export_with_unknown_token_returns_404(self):
        response = self.client.get("/api/reports/export/no-existe")
        self.assertEqual(404, response.status_code)


if __name__ == "__main__":
    unittest.main()
