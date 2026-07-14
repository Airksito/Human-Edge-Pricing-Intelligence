"""Repositorio SQLite de archivos de metas validados para Reporte FX."""

from __future__ import annotations

import hashlib
import sqlite3
import uuid
from datetime import datetime, timezone
from kyo.shared.infrastructure.database import connection_lock


METADATA_COLUMNS = (
    "id", "content_hash", "filename", "content_type", "source_schema",
    "rows", "size_bytes", "created_at", "last_used_at",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _metadata(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    return {column: row[column] for column in METADATA_COLUMNS}


def upsert(
    conn: sqlite3.Connection,
    *,
    content: bytes,
    filename: str,
    content_type: str | None,
    source_schema: str,
    rows: int,
) -> tuple[dict, bool]:
    """Insert a target or refresh metadata for byte-identical content."""
    digest = hashlib.sha256(content).hexdigest()
    now = _now()
    candidate_id = uuid.uuid4().hex
    with connection_lock(conn):
        # The conflict decision is made atomically by SQLite. Combined
        # with the module lock, concurrent uploads sharing the singleton
        # connection produce one insert and deterministic deduplications.
        cur = conn.execute(
            """INSERT INTO report_targets
               (id, content_hash, filename, content_type, content, source_schema,
                rows, size_bytes, created_at, last_used_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(content_hash) DO NOTHING""",
            (candidate_id, digest, filename, content_type, content, source_schema,
             rows, len(content), now, now),
        )
        deduplicated = cur.rowcount == 0
        if deduplicated:
            existing = conn.execute(
                "SELECT id FROM report_targets WHERE content_hash = ?", (digest,)
            ).fetchone()
            if existing is None:  # defensive: conflict row must be visible on this connection
                raise sqlite3.IntegrityError("No se pudo recuperar la meta deduplicada.")
            row_id = existing["id"]
            conn.execute(
                """UPDATE report_targets
                   SET filename = ?, content_type = ?, source_schema = ?, rows = ?,
                       size_bytes = ?, last_used_at = ?
                   WHERE id = ?""",
                (filename, content_type, source_schema, rows, len(content), now, row_id),
            )
        else:
            row_id = candidate_id
        item = get(conn, row_id)
        conn.commit()
        return item, deduplicated


def get(conn: sqlite3.Connection, target_id: str, *, include_content: bool = False) -> dict | None:
    with connection_lock(conn):
        columns = "*" if include_content else ", ".join(METADATA_COLUMNS)
        row = conn.execute(
            f"SELECT {columns} FROM report_targets WHERE id = ?", (target_id,)
        ).fetchone()
        if row is None:
            return None
        result = dict(row) if include_content else _metadata(row)
        return result


def list_all(conn: sqlite3.Connection) -> list[dict]:
    with connection_lock(conn):
        rows = conn.execute(
            f"SELECT {', '.join(METADATA_COLUMNS)} FROM report_targets "
            "ORDER BY last_used_at DESC, created_at DESC, id ASC"
        ).fetchall()
        return [_metadata(row) for row in rows]


def touch(conn: sqlite3.Connection, target_id: str) -> dict | None:
    with connection_lock(conn):
        cur = conn.execute(
            "UPDATE report_targets SET last_used_at = ? WHERE id = ?", (_now(), target_id)
        )
        item = get(conn, target_id) if cur.rowcount else None
        conn.commit()
        return item


def delete(conn: sqlite3.Connection, target_id: str) -> bool:
    with connection_lock(conn):
        cur = conn.execute("DELETE FROM report_targets WHERE id = ?", (target_id,))
        conn.commit()
        return bool(cur.rowcount)
