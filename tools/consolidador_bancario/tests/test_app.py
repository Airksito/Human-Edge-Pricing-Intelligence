from io import BytesIO
from pathlib import Path
import sys
import time
import unittest
from zipfile import ZipFile

import pandas as pd
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import app
from calendar_processing import EXPORT_COLUMNS


class AppIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health_and_home(self):
        self.assertEqual(self.client.get("/api/health").json()["ok"], True)
        self.assertIn("Consolidador bancario", self.client.get("/").text)

    def test_inspect_and_consolidate_sample_files(self):
        empresa = (ROOT / "samples" / "Detalle_Empresa.csv").read_bytes()
        corporativa = (ROOT / "samples" / "Detalle_Corporativa.csv").read_bytes()
        inspected = self.client.post(
            "/api/inspect",
            files={"file": ("Detalle_Empresa.csv", empresa, "text/csv")},
            data={"schema": "auto"},
        )
        self.assertEqual(inspected.status_code, 200)
        self.assertEqual(inspected.json()["validRows"], 4)

        response = self.client.post(
            "/api/consolidate",
            files=[
                ("files", ("Detalle_Empresa.csv", empresa, "text/csv")),
                ("files", ("Detalle_Corporativa.csv", corporativa, "text/csv")),
            ],
            data={
                "portfolios": '["empresa", "corporativa"]',
                "schemas": '["auto", "auto"]',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["x-files"], "2")
        self.assertEqual(response.headers["x-rows"], "6")
        self.assertEqual(response.headers["x-duplicates"], "0")
        workbook = pd.ExcelFile(BytesIO(response.content))
        self.assertEqual(workbook.sheet_names, ["Consolidado", "Resumen"])

    def test_consolidate_respects_exact_channel_filter(self):
        empresa = (ROOT / "samples" / "Detalle_Empresa.csv").read_bytes()
        response = self.client.post(
            "/api/consolidate",
            files={"files": ("Detalle_Empresa.csv", empresa, "text/csv")},
            data={
                "portfolios": '["empresa"]',
                "schemas": '["auto"]',
                "channel_filters": '[{"canal":["Web"]}]',
            },
        )
        self.assertEqual(response.status_code, 200)
        exported = pd.read_excel(BytesIO(response.content), sheet_name="Consolidado")
        self.assertEqual(1, len(exported))
        self.assertEqual("0000000999", str(exported.loc[0, "cu"]).zfill(10))
        self.assertEqual("Canal electrónico", exported.loc[0, "canal"])

    def test_calendar_exports_one_independent_file_per_detail(self):
        empresa = (ROOT / "samples" / "Detalle_Empresa.csv").read_bytes()
        corporativa = (ROOT / "samples" / "Detalle_Corporativa.csv").read_bytes()
        response = self.client.post(
            "/api/calendar",
            files=[
                ("files", ("Detalle_Empresa.csv", empresa, "text/csv")),
                ("files", ("Detalle_Corporativa.csv", corporativa, "text/csv")),
            ],
            data={
                "schemas": '["auto", "auto"]',
                "start": "2026-07-06",
                "end": "2026-07-08",
                "months": "2",
                "recent_months": "6",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/zip")
        self.assertEqual(response.headers["x-files"], "2")
        self.assertEqual(response.headers["x-calendar-columns"], "28")

        with ZipFile(BytesIO(response.content)) as archive:
            names = archive.namelist()
            self.assertEqual(len(names), 2)
            self.assertIn("Detalle_Empresa_Calendario_HE.xlsx", names)
            self.assertIn("Detalle_Corporativa_Calendario_HE.xlsx", names)
            for name in names:
                exported = pd.read_excel(BytesIO(archive.read(name)), sheet_name="Calendario")
                self.assertEqual(exported.columns.tolist(), list(EXPORT_COLUMNS))

    def test_consolidation_job_reports_progress_and_downloads(self):
        empresa = (ROOT / "samples" / "Detalle_Empresa.csv").read_bytes()
        created = self.client.post(
            "/api/consolidate/jobs",
            files={"files": ("Detalle_Empresa.csv", empresa, "text/csv")},
            data={
                "portfolios": '["empresa"]',
                "schemas": '["auto"]',
                "blank_client_names": "true",
            },
        )
        self.assertEqual(created.status_code, 200)
        job_id = created.json()["jobId"]

        status = None
        for _ in range(100):
            status = self.client.get(f"/api/consolidate/jobs/{job_id}")
            self.assertEqual(status.status_code, 200)
            if status.json()["status"] in {"completed", "failed"}:
                break
            time.sleep(0.05)

        self.assertIsNotNone(status)
        self.assertEqual("completed", status.json()["status"])
        self.assertEqual(100, status.json()["percent"])
        download = self.client.get(f"/api/consolidate/jobs/{job_id}/download")
        self.assertEqual(download.status_code, 200)
        workbook = pd.ExcelFile(BytesIO(download.content))
        self.assertEqual(["Consolidado", "Resumen"], workbook.sheet_names)
        exported = pd.read_excel(
            BytesIO(download.content), sheet_name="Consolidado"
        )
        self.assertIn("nombre_cliente", exported.columns)
        self.assertTrue(exported["nombre_cliente"].isna().all())

    def test_calendar_single_detail_returns_xlsx(self):
        empresa = (ROOT / "samples" / "Detalle_Empresa.csv").read_bytes()
        response = self.client.post(
            "/api/calendar",
            files={"files": ("Detalle_Empresa.csv", empresa, "text/csv")},
            data={
                "schemas": '["auto"]',
                "start": "2026-07-06",
                "end": "2026-07-06",
                "months": "2",
                "recent_months": "6",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            response.headers["content-type"],
        )
        exported = pd.read_excel(BytesIO(response.content), sheet_name="Calendario")
        self.assertEqual(exported.columns.tolist(), list(EXPORT_COLUMNS))

    def test_calendar_job_reports_progress_and_downloads(self):
        empresa = (ROOT / "samples" / "Detalle_Empresa.csv").read_bytes()
        created = self.client.post(
            "/api/calendar/jobs",
            files={"files": ("Detalle_Empresa.csv", empresa, "text/csv")},
            data={
                "schemas": '["auto"]',
                "channel_filters": '[{"canal":["MD","Mesa de Dinero"]}]',
                "start": "2026-07-06",
                "end": "2026-07-08",
                "months": "2",
                "recent_months": "6",
                "blank_client_names": "true",
            },
        )
        self.assertEqual(created.status_code, 200)
        job_id = created.json()["jobId"]

        status = None
        for _ in range(100):
            status = self.client.get(f"/api/calendar/jobs/{job_id}")
            self.assertEqual(status.status_code, 200)
            if status.json()["status"] in {"completed", "failed"}:
                break
            time.sleep(0.05)

        self.assertIsNotNone(status)
        self.assertEqual(status.json()["status"], "completed")
        self.assertEqual(status.json()["files"][0]["percent"], 100)
        download = self.client.get(
            f"/api/calendar/jobs/{job_id}/download"
        )
        self.assertEqual(download.status_code, 200)
        exported = pd.read_excel(
            BytesIO(download.content), sheet_name="Calendario"
        )
        self.assertEqual(exported.columns.tolist(), list(EXPORT_COLUMNS))
        self.assertGreater(len(exported), 0)
        self.assertTrue(exported["nombre_cliente"].isna().all())
        self.assertTrue(exported["canal"].notna().all())

    def test_frontend_sends_filters_in_both_processing_modes(self):
        script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
        self.assertEqual(
            2,
            script.count('form.append("channel_filters", JSON.stringify(state.files.map(entry => entry.channelFilter || {})))'),
        )


if __name__ == "__main__":
    unittest.main()
