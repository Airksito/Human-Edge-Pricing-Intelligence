"""Persistencia SQLite de metas de Reporte FX."""

from __future__ import annotations

import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from kyo.clients.infrastructure import unified_leads_repository
from kyo.clients.infrastructure import overrides_repository
from kyo.quotes.infrastructure import repository as quotes_repository
from kyo.reports.infrastructure import target_repository
from kyo.shared.infrastructure import database


CONTENT = b"valid target bytes"


class ReportTargetsRepositoryTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        database.connect(Path(self.tempdir.name) / "reports.db")
        self.conn = database.get_conn()

    def tearDown(self):
        database.close()
        self.tempdir.cleanup()

    def test_migration_creates_expected_columns_and_blob_storage(self):
        columns = {
            row["name"]: row["type"]
            for row in self.conn.execute("PRAGMA table_info(report_targets)").fetchall()
        }
        self.assertEqual(
            {
                "id", "content_hash", "filename", "content_type", "content",
                "source_schema", "rows", "size_bytes", "created_at", "last_used_at",
            },
            set(columns),
        )
        item, _ = target_repository.upsert(
            self.conn, content=CONTENT, filename="metas.csv", content_type="text/csv",
            source_schema="banca_negocio_mensual", rows=3,
        )
        stored = target_repository.get(self.conn, item["id"], include_content=True)
        self.assertEqual(CONTENT, stored["content"])
        self.assertEqual("BLOB", columns["content"])

    def test_connect_removes_retired_market_leads_from_prepopulated_database(self):
        database.close()
        path = Path(self.tempdir.name) / "legacy.db"
        legacy = sqlite3.connect(path)
        legacy.execute("CREATE TABLE unified_leads (id TEXT PRIMARY KEY, tag TEXT, cu TEXT)")
        legacy.executemany(
            "INSERT INTO unified_leads (id, tag, cu) VALUES (?, ?, ?)",
            [
                ("old-1", "Market Pulse", "CU1"),
                ("old-2", "marketpulse", "CU2"),
                ("keep", "TradeSense", "CU3"),
            ],
        )
        legacy.commit()
        legacy.close()

        database.connect(path)
        self.conn = database.get_conn()
        rows = self.conn.execute("SELECT id FROM unified_leads ORDER BY id").fetchall()
        self.assertEqual(["keep"], [row["id"] for row in rows])

    def test_deduplicates_by_sha256_and_preserves_identity_and_creation(self):
        with patch.object(target_repository, "_now", return_value="2026-01-01T00:00:00+00:00"):
            first, first_deduplicated = target_repository.upsert(
                self.conn, content=CONTENT, filename="primera.csv", content_type="text/csv",
                source_schema="banca_negocio_mensual", rows=1,
            )
        with patch.object(target_repository, "_now", return_value="2026-01-02T00:00:00+00:00"):
            second, second_deduplicated = target_repository.upsert(
                self.conn, content=CONTENT, filename="renombrada.csv", content_type="text/plain",
                source_schema="banca_negocio_mensual", rows=1,
            )
        self.assertFalse(first_deduplicated)
        self.assertTrue(second_deduplicated)
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(first["created_at"], second["created_at"])
        self.assertEqual("renombrada.csv", second["filename"])
        self.assertEqual("2026-01-02T00:00:00+00:00", second["last_used_at"])
        self.assertEqual(1, self.conn.execute("SELECT COUNT(*) FROM report_targets").fetchone()[0])

    def test_list_is_newest_used_touch_reorders_and_delete_removes(self):
        with patch.object(target_repository, "_now", return_value="2026-01-01T00:00:00+00:00"):
            older, _ = target_repository.upsert(
                self.conn, content=b"older", filename="older.csv", content_type="text/csv",
                source_schema="banca_negocio_mensual", rows=1,
            )
        with patch.object(target_repository, "_now", return_value="2026-01-02T00:00:00+00:00"):
            newer, _ = target_repository.upsert(
                self.conn, content=b"newer", filename="newer.csv", content_type="text/csv",
                source_schema="banca_negocio_mensual", rows=1,
            )
        self.assertEqual([newer["id"], older["id"]], [item["id"] for item in target_repository.list_all(self.conn)])

        with patch.object(target_repository, "_now", return_value="2026-01-03T00:00:00+00:00"):
            target_repository.touch(self.conn, older["id"])
        self.assertEqual([older["id"], newer["id"]], [item["id"] for item in target_repository.list_all(self.conn)])
        self.assertTrue(target_repository.delete(self.conn, older["id"]))
        self.assertFalse(target_repository.delete(self.conn, older["id"]))
        self.assertIsNone(target_repository.get(self.conn, older["id"]))

    def test_concurrent_identical_upserts_create_one_stable_row(self):
        def save(index: int):
            return target_repository.upsert(
                self.conn,
                content=CONTENT,
                filename=f"metas-{index}.csv",
                content_type="text/csv",
                source_schema="banca_negocio_mensual",
                rows=3,
            )

        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(save, range(48)))

        ids = {item["id"] for item, _deduplicated in results}
        flags = [deduplicated for _item, deduplicated in results]
        self.assertEqual(1, len(ids))
        self.assertEqual(1, flags.count(False))
        self.assertEqual(47, flags.count(True))
        self.assertEqual(1, self.conn.execute("SELECT COUNT(*) FROM report_targets").fetchone()[0])

    def test_failing_target_transaction_cannot_be_committed_by_quote_writer(self):
        target_insert_entered = threading.Event()
        release_target_insert = threading.Event()

        def fail_after_target_insert():
            target_insert_entered.set()
            if not release_target_insert.wait(timeout=2):
                raise RuntimeError("test timed out")
            raise RuntimeError("force target rollback")

        self.conn.create_function("fail_target_insert", 0, fail_after_target_insert)
        self.conn.execute(
            """CREATE TRIGGER fail_report_target AFTER INSERT ON report_targets
               BEGIN SELECT fail_target_insert(); END"""
        )
        self.conn.commit()

        with ThreadPoolExecutor(max_workers=2) as pool:
            target_future = pool.submit(
                target_repository.upsert,
                self.conn,
                content=CONTENT,
                filename="metas.csv",
                content_type="text/csv",
                source_schema="banca_negocio_mensual",
                rows=3,
            )
            self.assertTrue(target_insert_entered.wait(timeout=1))
            quote_future = pool.submit(
                quotes_repository.insert,
                self.conn,
                {"id": "quote-after-failure", "cu": "CU1", "cliente": "Cliente"},
            )
            with self.assertRaises(TimeoutError):
                quote_future.result(timeout=0.05)
            release_target_insert.set()
            with self.assertRaises(sqlite3.OperationalError):
                target_future.result(timeout=1)
            self.assertEqual("quote-after-failure", quote_future.result(timeout=1))

        self.assertEqual(0, self.conn.execute("SELECT COUNT(*) FROM report_targets").fetchone()[0])
        self.assertEqual(1, self.conn.execute("SELECT COUNT(*) FROM quotes").fetchone()[0])

    def test_failed_quote_batch_rolls_back_partial_rows_before_next_writer(self):
        with self.assertRaises(sqlite3.ProgrammingError):
            quotes_repository.upsert_many(self.conn, [
                {"id": "partial-valid", "cu": "CU1", "cliente": "Cliente válido"},
                {"id": "invalid-binding", "cu": "CU2", "cliente": object()},
            ])
        self.assertEqual(0, self.conn.execute("SELECT COUNT(*) FROM quotes").fetchone()[0])

        quotes_repository.insert(
            self.conn, {"id": "subsequent", "cu": "CU3", "cliente": "Posterior"}
        )
        ids = [row["id"] for row in self.conn.execute("SELECT id FROM quotes").fetchall()]
        self.assertEqual(["subsequent"], ids)

    def test_quote_insert_post_write_read_failure_rolls_back(self):
        with patch.object(
            quotes_repository, "_select_quote", side_effect=RuntimeError("select failed")
        ):
            with self.assertRaisesRegex(RuntimeError, "select failed"):
                quotes_repository.insert_and_get(
                    self.conn, {"id": "not-committed", "cu": "CU1", "cliente": "Cliente"}
                )
        self.assertEqual(0, self.conn.execute("SELECT COUNT(*) FROM quotes").fetchone()[0])

    def test_quote_update_post_write_read_failure_rolls_back(self):
        quotes_repository.insert(
            self.conn, {"id": "existing", "cu": "CU1", "cliente": "Original"}
        )
        with patch.object(
            quotes_repository, "_select_quote", side_effect=RuntimeError("select failed")
        ):
            with self.assertRaisesRegex(RuntimeError, "select failed"):
                quotes_repository.update_and_get(
                    self.conn, "existing", {"cliente": "Changed"}
                )
        stored = self.conn.execute(
            "SELECT cliente FROM quotes WHERE id = 'existing'"
        ).fetchone()
        self.assertEqual("Original", stored["cliente"])

    def test_failed_unified_lead_batch_rolls_back_partial_rows(self):
        unified_leads_repository.init_schema(self.conn)
        with self.assertRaises(TypeError):
            unified_leads_repository.upsert_leads(self.conn, [
                {"tag": "TradeSense", "cu": "CU1", "confidence": 0.8},
                {"tag": "TradeSense", "cu": "CU2", "confidence": object()},
            ])
        self.assertEqual(
            0, self.conn.execute("SELECT COUNT(*) FROM unified_leads").fetchone()[0]
        )

        unified_leads_repository.upsert_leads(
            self.conn, [{"tag": "TradeSense", "cu": "CU3", "confidence": 0.7}]
        )
        rows = self.conn.execute("SELECT cu FROM unified_leads").fetchall()
        self.assertEqual(["CU3"], [row["cu"] for row in rows])

    def test_target_nested_get_failure_rolls_back_metadata_update(self):
        original, _ = target_repository.upsert(
            self.conn, content=CONTENT, filename="original.csv", content_type="text/csv",
            source_schema="banca_negocio_mensual", rows=3,
        )
        with patch.object(target_repository, "get", side_effect=RuntimeError("get failed")):
            with self.assertRaisesRegex(RuntimeError, "get failed"):
                target_repository.upsert(
                    self.conn, content=CONTENT, filename="changed.csv", content_type="text/plain",
                    source_schema="banca_negocio_mensual", rows=4,
                )
        stored = self.conn.execute(
            "SELECT filename, content_type, rows FROM report_targets WHERE id = ?", (original["id"],)
        ).fetchone()
        self.assertEqual(("original.csv", "text/csv", 3), tuple(stored))

    def test_override_nested_get_failure_rolls_back_update(self):
        overrides_repository.upsert(self.conn, "CU1", {"name": "Original"})
        real_get = overrides_repository.get
        calls = 0

        def fail_second_get(conn, cu):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("post-write get failed")
            return real_get(conn, cu)

        with patch.object(overrides_repository, "get", side_effect=fail_second_get):
            with self.assertRaisesRegex(RuntimeError, "post-write get failed"):
                overrides_repository.upsert(self.conn, "CU1", {"name": "Changed"})
        stored = self.conn.execute(
            "SELECT name FROM client_overrides WHERE cu = 'CU1'"
        ).fetchone()
        self.assertEqual("Original", stored["name"])

    def test_failed_connection_migration_is_not_published_and_is_closed(self):
        prior = self.conn
        opened = []
        real_connect = sqlite3.connect

        def tracked_connect(*args, **kwargs):
            conn = real_connect(*args, **kwargs)
            opened.append(conn)
            return conn

        with patch.object(database.sqlite3, "connect", side_effect=tracked_connect), \
             patch.object(database, "_run_migrations", side_effect=RuntimeError("migration failed")):
            with self.assertRaisesRegex(RuntimeError, "migration failed"):
                database.connect(Path(self.tempdir.name) / "broken.db")

        with database.connection_scope() as current:
            self.assertIs(prior, current)
            self.assertEqual(1, current.execute("SELECT 1").fetchone()[0])
        self.assertEqual(1, len(opened))
        with self.assertRaises(sqlite3.ProgrammingError):
            opened[0].execute("SELECT 1")

    def test_connection_scope_blocks_reconnect_and_close_without_stale_use(self):
        entered = threading.Event()
        release = threading.Event()
        observations = []

        def scoped_read():
            with database.connection_scope() as conn:
                observations.append(conn)
                entered.set()
                release.wait(timeout=2)
                observations.append(conn.execute("SELECT 1").fetchone()[0])

        with ThreadPoolExecutor(max_workers=2) as pool:
            read_future = pool.submit(scoped_read)
            self.assertTrue(entered.wait(timeout=1))
            reconnect_future = pool.submit(
                database.connect, Path(self.tempdir.name) / "replacement.db"
            )
            with self.assertRaises(TimeoutError):
                reconnect_future.result(timeout=0.05)
            release.set()
            read_future.result(timeout=1)
            reconnect_future.result(timeout=1)
        self.assertIs(self.conn, observations[0])
        self.assertEqual(1, observations[1])
        with self.assertRaises(sqlite3.ProgrammingError):
            self.conn.execute("SELECT 1")

        entered.clear()
        release.clear()
        with ThreadPoolExecutor(max_workers=2) as pool:
            read_future = pool.submit(scoped_read)
            self.assertTrue(entered.wait(timeout=1))
            close_future = pool.submit(database.close)
            with self.assertRaises(TimeoutError):
                close_future.result(timeout=0.05)
            release.set()
            read_future.result(timeout=1)
            close_future.result(timeout=1)
        self.assertEqual(1, observations[-1])
        with self.assertRaises(RuntimeError):
            with database.connection_scope():
                pass


if __name__ == "__main__":
    unittest.main()
