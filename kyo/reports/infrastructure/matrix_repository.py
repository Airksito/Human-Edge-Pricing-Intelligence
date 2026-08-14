"""Persistencia SQLite de las metas mensuales editables de Reporte FX."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

from kyo.shared.infrastructure.database import connection_lock


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get(conn: sqlite3.Connection, portfolio_key: str, dimension: str) -> dict:
    with connection_lock(conn):
        row = conn.execute(
            """SELECT targets_json, updated_at FROM report_target_matrices
               WHERE portfolio_key = ? AND dimension = ?""",
            (portfolio_key, dimension),
        ).fetchone()
        if row is None:
            return {"values": {}, "updatedAt": None}
        try:
            values = json.loads(row["targets_json"] or "{}")
        except (TypeError, json.JSONDecodeError):
            values = {}
        return {
            "values": values if isinstance(values, dict) else {},
            "updatedAt": row["updated_at"],
        }


def upsert(
    conn: sqlite3.Connection,
    portfolio_key: str,
    dimension: str,
    values: dict,
) -> dict:
    now = _now()
    encoded = json.dumps(values, ensure_ascii=False, separators=(",", ":"))
    with connection_lock(conn):
        conn.execute(
            """INSERT INTO report_target_matrices
               (portfolio_key, dimension, targets_json, updated_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(portfolio_key, dimension) DO UPDATE SET
                 targets_json = excluded.targets_json,
                 updated_at = excluded.updated_at""",
            (portfolio_key, dimension, encoded, now),
        )
        conn.commit()
    return {"values": values, "updatedAt": now}
