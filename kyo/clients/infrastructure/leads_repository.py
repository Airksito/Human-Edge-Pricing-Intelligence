"""SQLite persistence for the leads system (same kyo_data.db as quotes).

Three tables:
  lead_ops      — operations history from the SharePoint leads Excel
                  (content-hash id → re-uploading the same file never duplicates)
  lead_tracking — the trader's manual follow-up per client (one row per CU):
                  state override, notes, next action + date.
  lead_events   — append-only timeline per client: every nota / seguimiento /
                  cambio de estado queda registrado con fecha y trader. Es la
                  memoria del perfil del lead (lead_tracking solo guarda el
                  último estado).
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from kyo.shared.infrastructure.database import with_connection_lock

OP_COLUMNS = [
    "id", "fecha", "cu", "cliente", "moneda", "producto", "tipo_op",
    "monto_usd", "trader", "segmento", "subsegmento", "rof",
]

TRACK_COLUMNS = ["cu", "estado", "notas", "proxima_accion", "fecha_accion", "trader", "updated_at"]

EVENT_COLUMNS = ["id", "cu", "fecha", "tipo", "detalle", "estado", "proxima_accion", "fecha_accion", "trader", "created_at"]


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@with_connection_lock
def init_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS lead_ops (
          id TEXT PRIMARY KEY,
          fecha TEXT, cu TEXT, cliente TEXT, moneda TEXT, producto TEXT,
          tipo_op TEXT, monto_usd REAL, trader TEXT, segmento TEXT,
          subsegmento TEXT, rof TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS lead_tracking (
          cu TEXT PRIMARY KEY,
          estado TEXT, notas TEXT, proxima_accion TEXT, fecha_accion TEXT,
          trader TEXT, updated_at TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS lead_events (
          id TEXT PRIMARY KEY,
          cu TEXT, fecha TEXT, tipo TEXT, detalle TEXT,
          estado TEXT, proxima_accion TEXT, fecha_accion TEXT,
          trader TEXT, created_at TEXT
        )
        """
    )
    conn.commit()


@with_connection_lock
def upsert_ops(conn: sqlite3.Connection, rows: list[dict]) -> int:
    placeholders = ", ".join("?" for _ in OP_COLUMNS)
    for r in rows:
        conn.execute(
            f"INSERT OR REPLACE INTO lead_ops ({', '.join(OP_COLUMNS)}) VALUES ({placeholders})",
            [r.get(c) for c in OP_COLUMNS],
        )
    conn.commit()
    return conn.execute("SELECT COUNT(*) FROM lead_ops").fetchone()[0]


@with_connection_lock
def all_ops(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM lead_ops ORDER BY fecha").fetchall()]


@with_connection_lock
def clear_ops(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM lead_ops")
    conn.commit()


@with_connection_lock
def upsert_tracking(conn: sqlite3.Connection, data: dict) -> dict:
    cu = str(data.get("cu") or "").strip()
    if not cu:
        raise ValueError("cu requerido para el tracking del lead")
    row = {c: data.get(c) for c in TRACK_COLUMNS}
    row["cu"] = cu
    row["updated_at"] = _now()
    placeholders = ", ".join("?" for _ in TRACK_COLUMNS)
    conn.execute(
        f"INSERT OR REPLACE INTO lead_tracking ({', '.join(TRACK_COLUMNS)}) VALUES ({placeholders})",
        [row[c] for c in TRACK_COLUMNS],
    )
    conn.commit()
    return row


@with_connection_lock
def all_tracking(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM lead_tracking").fetchall()]


@with_connection_lock
def add_event(conn: sqlite3.Connection, data: dict) -> dict:
    """Append one timeline event for a lead. `fecha` is automatic but editable
    (same contract as quotes). Returns the stored row."""
    cu = str(data.get("cu") or "").strip()
    if not cu:
        raise ValueError("cu requerido para el evento del lead")
    now = _now()
    row = {c: data.get(c) for c in EVENT_COLUMNS}
    row["id"] = data.get("id") or uuid.uuid4().hex
    row["cu"] = cu
    row["fecha"] = data.get("fecha") or now
    row["tipo"] = data.get("tipo") or "nota"
    row["created_at"] = now
    placeholders = ", ".join("?" for _ in EVENT_COLUMNS)
    conn.execute(
        f"INSERT OR REPLACE INTO lead_events ({', '.join(EVENT_COLUMNS)}) VALUES ({placeholders})",
        [row[c] for c in EVENT_COLUMNS],
    )
    conn.commit()
    return row


@with_connection_lock
def events_for(conn: sqlite3.Connection, cu: str) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM lead_events WHERE cu = ? ORDER BY fecha DESC, created_at DESC",
        (str(cu),),
    ).fetchall()]


@with_connection_lock
def all_events(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM lead_events ORDER BY fecha DESC, created_at DESC"
    ).fetchall()]
