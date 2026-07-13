"""Cobertura del adaptador app_state.clean -> Reportes FX."""

from __future__ import annotations

import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pandas as pd

from kyo.reports.application import service
from kyo.shared.application.state import DataStatus, app_state


TARGETS = ("AÑO,Mes,Meta,ROF,MONTO USD (formateado),Avance,nombres\n"
           "2026,ENERO,1000,300,20000,30 %,FIORELLA MATOS PACHECO\n").encode()


def _clean_frame():
    return pd.DataFrame([
        {"fecha_laboral": pd.Timestamp("2026-01-10"), "cu": "0000001", "nombre_cliente": "Cliente A",
         "producto": "Spot", "moneda": "USD", "tipo_ope": "Compra", "canal": "MD",
         "volumen_usd": 1200.0, "spread": 12.0, "rof": 130, "trader": "Trader A",
         "cartera": "Cartera A", "ejecutivo": "FIORELLA MATOS PACHECO"},
        {"fecha_laboral": pd.Timestamp("2026-01-11"), "cu": "0000002", "nombre_cliente": "Cliente B",
         "producto": "Forward", "moneda": "USD", "tipo_ope": "Venta", "canal": "MD",
         "volumen_usd": 1800.0, "spread": 14.0, "rof": 170, "trader": "Trader A",
         "cartera": "Cartera A", "ejecutivo": "FIORELLA MATOS PACHECO"},
    ])


class ReportsServiceTest(unittest.TestCase):
    def tearDown(self):
        app_state.reset()
        service.SESSIONS.clear()

    def test_get_context_reports_not_ready_without_clean_data(self):
        app_state.reset()
        context = service.get_context()
        self.assertFalse(context["ready"])
        self.assertIsNone(context["filename"])

    def test_get_context_reports_active_dataset(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        app_state.filename = "operaciones.xlsx"
        context = service.get_context()
        self.assertTrue(context["ready"])
        self.assertEqual("operaciones.xlsx", context["filename"])
        self.assertEqual(2, context["rows"])
        self.assertEqual("2026-01-11", context["latest_date"])

    def test_get_context_filters_by_cartera(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        app_state.filename = "operaciones.xlsx"
        context = service.get_context(cartera="Otra cartera")
        self.assertFalse(context["ready"])
        self.assertEqual(0, context["rows"])

    def test_get_context_rejects_stale_clean_data_while_not_ready(self):
        for status in (DataStatus.PROCESSING, DataStatus.ERROR):
            with self.subTest(status=status):
                app_state.clean = _clean_frame()
                app_state.data_status = status
                app_state.filename = "operaciones-anteriores.xlsx"
                context = service.get_context()
                self.assertFalse(context["ready"])
                self.assertEqual(0, context["rows"])
                self.assertIsNone(context["latest_date"])

    def test_run_analysis_without_active_dataset_raises(self):
        app_state.reset()
        with self.assertRaisesRegex(ValueError, "Carga primero"):
            service.run_analysis(
                cartera="", executive="", cutoff="2026-01-31", target_schema="banca_negocio_mensual",
                targets_content=TARGETS, targets_filename="metas.csv",
            )

    def test_run_analysis_rejects_stale_clean_data_while_not_ready(self):
        for status in (DataStatus.PROCESSING, DataStatus.ERROR):
            with self.subTest(status=status):
                app_state.clean = _clean_frame()
                app_state.data_status = status
                with self.assertRaisesRegex(ValueError, "Carga primero"):
                    service.run_analysis(
                        cartera="", executive="", cutoff="2026-01-31",
                        target_schema="banca_negocio_mensual",
                        targets_content=TARGETS, targets_filename="metas.csv",
                    )

    def test_run_analysis_uses_active_dataset(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        app_state.filename = "operaciones.xlsx"
        payload = service.run_analysis(
            cartera="", executive="", cutoff="2026-01-31", target_schema="banca_negocio_mensual",
            targets_content=TARGETS, targets_filename="metas.csv",
        )
        self.assertIn("token", payload)
        self.assertEqual(2, payload["dashboard"]["summary"]["current_clients"])
        self.assertIn(payload["token"], service.SESSIONS)

    def test_run_analysis_cartera_filter_excludes_other_books(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        with self.assertRaises(ValueError):
            service.run_analysis(
                cartera="Otra cartera", executive="", cutoff="2026-01-31", target_schema="banca_negocio_mensual",
                targets_content=TARGETS, targets_filename="metas.csv",
            )

    def test_get_export_returns_none_for_unknown_token(self):
        self.assertIsNone(service.get_export("no-existe"))

    def test_get_export_returns_workbook_bytes_for_known_token(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        payload = service.run_analysis(
            cartera="", executive="", cutoff="2026-01-31", target_schema="banca_negocio_mensual",
            targets_content=TARGETS, targets_filename="metas.csv",
        )
        content = service.get_export(payload["token"])
        self.assertIsNotNone(content)
        self.assertGreater(len(content), 0)

    def test_session_store_evicts_oldest_entry(self):
        with patch.object(service, "MAX_SESSIONS", 2):
            service._store_session("oldest", object())
            service._store_session("middle", object())
            service._store_session("newest", object())
        self.assertEqual(["middle", "newest"], list(service.SESSIONS))

    def test_session_store_remains_bounded_during_concurrent_writes(self):
        with patch.object(service, "MAX_SESSIONS", 8):
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(lambda index: service._store_session(f"token-{index}", object()), range(100)))
        self.assertEqual(8, len(service.SESSIONS))
        self.assertEqual(8, len(set(service.SESSIONS)))


if __name__ == "__main__":
    unittest.main()
