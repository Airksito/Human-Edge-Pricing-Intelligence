"""db/upload_history.py — Bitácora de archivos cargados en Fuentes de Datos.

Solo historial (nombre, fecha, filas, estado): no guarda el archivo en sí ni
permite restaurar una versión anterior como dataset activo.
"""

from __future__ import annotations
import sqlite3
import uuid
from datetime import datetime, timezone
from kyo.shared.infrastructure.database import with_connection_lock


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@with_connection_lock
def insert(conn: sqlite3.Connection, dataset: str, filename: str, rows: int,
           status: str = "processed", message: str | None = None) -> str:
    row_id = uuid.uuid4().hex
    conn.execute(
        "INSERT INTO upload_history (id, dataset, filename, rows, status, message, uploaded_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (row_id, dataset, filename, rows, status, message, _now()),
    )
    conn.commit()
    return row_id


@with_connection_lock
def list_for(conn: sqlite3.Connection, dataset: str, limit: int = 50) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM upload_history WHERE dataset = ? ORDER BY uploaded_at DESC LIMIT ?",
        (dataset, limit),
    ).fetchall()
    return [dict(r) for r in rows]


@with_connection_lock
def delete(conn: sqlite3.Connection, row_id: str) -> int:
    cur = conn.execute("DELETE FROM upload_history WHERE id = ?", (row_id,))
    conn.commit()
    return int(cur.rowcount or 0)
