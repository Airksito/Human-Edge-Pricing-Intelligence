"""SQLite repository for KYO quotes (executed + rejected), the local
"general database" that feeds the pricing engine and Random Forest.

Single module that touches SQLite. One table `quotes`, one UUID per row,
so any merge across traders deduplicates cleanly (UPSERT by id).
"""

from __future__ import annotations

import csv
import io
import os
import sqlite3
import sys
import uuid
from datetime import datetime, timezone

ROOT = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DB_PATH = os.path.join(ROOT, "data", "kyo_data.db")

COLUMNS = [
    "id", "fecha", "cu", "cliente", "producto", "moneda", "tipo",
    "volumen_usd", "spread", "tc", "estado", "trader", "canal",
    "motivo_rechazo", "spread_competidor", "contraoferta", "notas",
    "sim_meta", "source", "created_at", "updated_at",
]

_FILTERABLE = {"cu", "trader", "estado", "producto", "source"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect(path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    if path != ":memory:":
        os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS quotes (
          id TEXT PRIMARY KEY,
          fecha TEXT, cu TEXT, cliente TEXT, producto TEXT, moneda TEXT, tipo TEXT,
          volumen_usd REAL, spread REAL, tc REAL, estado TEXT, trader TEXT, canal TEXT,
          motivo_rechazo TEXT, spread_competidor REAL, contraoferta REAL, notas TEXT,
          sim_meta TEXT, source TEXT, created_at TEXT, updated_at TEXT
        )
        """
    )
    # In-place migration for databases created before tc/sim_meta existed
    # (ALTER TABLE ADD COLUMN is idempotent thanks to the existence check).
    existing = {row[1] for row in conn.execute("PRAGMA table_info(quotes)").fetchall()}
    for col, decl in (("tc", "REAL"), ("sim_meta", "TEXT")):
        if col not in existing:
            conn.execute(f"ALTER TABLE quotes ADD COLUMN {col} {decl}")
    conn.commit()


def insert_quote(conn: sqlite3.Connection, data: dict) -> str:
    now = _now()
    row = {k: data.get(k) for k in COLUMNS}
    row["id"] = data.get("id") or uuid.uuid4().hex
    row["fecha"] = data.get("fecha") or now
    row["created_at"] = data.get("created_at") or now
    row["updated_at"] = now
    placeholders = ", ".join("?" for _ in COLUMNS)
    conn.execute(
        f"INSERT OR REPLACE INTO quotes ({', '.join(COLUMNS)}) VALUES ({placeholders})",
        [row[c] for c in COLUMNS],
    )
    conn.commit()
    return row["id"]


def get_quote(conn: sqlite3.Connection, quote_id: str) -> dict | None:
    cur = conn.execute("SELECT * FROM quotes WHERE id = ?", (quote_id,))
    found = cur.fetchone()
    return dict(found) if found else None


def query_quotes(conn: sqlite3.Connection, filters: dict | None = None) -> list[dict]:
    filters = filters or {}
    where, params = [], []
    for key in _FILTERABLE:
        val = filters.get(key)
        if val not in (None, ""):
            where.append(f"{key} = ?")
            params.append(val)
    if filters.get("fecha_desde"):
        where.append("fecha >= ?")
        params.append(filters["fecha_desde"])
    if filters.get("fecha_hasta"):
        where.append("fecha <= ?")
        params.append(filters["fecha_hasta"])
    sql = "SELECT * FROM quotes"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY fecha DESC"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def update_quote(conn: sqlite3.Connection, quote_id: str, changes: dict) -> bool:
    fields = [k for k in changes if k in COLUMNS and k != "id"]
    if not fields:
        return False
    fields_sql = ", ".join(f"{k} = ?" for k in fields) + ", updated_at = ?"
    params = [changes[k] for k in fields] + [_now(), quote_id]
    cur = conn.execute(f"UPDATE quotes SET {fields_sql} WHERE id = ?", params)
    conn.commit()
    return cur.rowcount > 0


def upsert_many(conn: sqlite3.Connection, rows: list[dict]) -> int:
    """Bulk UPSERT in a single transaction. The old per-row insert_quote()
    committed once per row — thousands of fsyncs made an Excel upload crawl;
    executemany + one commit is orders of magnitude faster on large books."""
    now = _now()
    placeholders = ", ".join("?" for _ in COLUMNS)
    sql = f"INSERT OR REPLACE INTO quotes ({', '.join(COLUMNS)}) VALUES ({placeholders})"
    payload = []
    for r in rows:
        rec = {k: r.get(k) for k in COLUMNS}
        rec["id"] = r.get("id") or uuid.uuid4().hex
        rec["fecha"] = r.get("fecha") or now
        rec["created_at"] = r.get("created_at") or now
        rec["updated_at"] = now
        payload.append([rec[c] for c in COLUMNS])
    if payload:
        conn.executemany(sql, payload)
        conn.commit()
    return conn.execute("SELECT COUNT(*) FROM quotes").fetchone()[0]


def export_rows(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM quotes ORDER BY created_at").fetchall()]


_NUMERIC_FIELDS = {"volumen_usd", "spread", "tc", "spread_competidor", "contraoferta"}


def rows_from_csv_bytes(data: bytes) -> list[dict]:
    """Parse a CSV produced by the /api/quotes/export endpoint (semicolon
    separated, utf-8-sig) back into quote rows, coercing numeric fields.
    This is the admin-side half of the trader-export → master-merge flow."""
    text = data.decode("utf-8-sig", "replace")
    reader = csv.DictReader(io.StringIO(text), delimiter=";")
    rows: list[dict] = []
    for raw in reader:
        row: dict = {}
        for key, val in (raw or {}).items():
            if key not in COLUMNS:
                continue
            if val in (None, ""):
                row[key] = None
            elif key in _NUMERIC_FIELDS:
                try:
                    row[key] = float(val)
                except ValueError:
                    row[key] = None
            else:
                row[key] = val
        if row.get("id") or row.get("cu"):
            rows.append(row)
    return rows
