from io import BytesIO
from pathlib import Path
import unittest

import pandas as pd
from fastapi.testclient import TestClient

from app import app


ROOT = Path(__file__).resolve().parents[1]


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
        self.assertEqual(inspected.json()["validRows"], 3)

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


if __name__ == "__main__":
    unittest.main()
