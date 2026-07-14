"""Unified actionable-leads store (página Leads).

Every TradeSense recommendation lands here using its origin tag.

One row per (tag, cu, leadType): regenerating refreshes content but keeps the
trader's estado (nuevo → visto → gestionado → descartado). Lives in the same
kyo_data.db connection as quotes/leads/tasks.
"""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from kyo.shared.infrastructure.database import with_connection_lock

COLUMNS = [
    "id", "tag", "cu", "cliente", "producto", "moneda", "insight",
    "urgencia", "confianza", "fuente", "explicacion", "accion",
    "lead_type", "trader", "cartera", "ejecutivo", "estado",
    "created_at", "updated_at",
]

URGENCIAS = ["Alta", "Media", "Baja"]
ESTADOS = ["nuevo", "visto", "gestionado", "descartado"]


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def lead_id(tag: str, cu: str, lead_type: str) -> str:
    key = f"{tag}|{cu}|{lead_type}".lower()
    return "UL-" + hashlib.md5(key.encode("utf-8")).hexdigest()[:16]


@with_connection_lock
def init_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS unified_leads (
          id TEXT PRIMARY KEY,
          tag TEXT, cu TEXT, cliente TEXT, producto TEXT, moneda TEXT,
          insight TEXT, urgencia TEXT, confianza REAL, fuente TEXT,
          explicacion TEXT, accion TEXT, lead_type TEXT,
          trader TEXT, cartera TEXT, ejecutivo TEXT,
          estado TEXT, created_at TEXT, updated_at TEXT
        )
        """
    )
    # One-time-compatible cleanup kept intentionally after retiring the old
    # market signal engine. It is safe on fresh and previously populated DBs.
    conn.execute(
        "DELETE FROM unified_leads WHERE lower(trim(tag)) IN ('market pulse', 'marketpulse')"
    )
    conn.commit()


@with_connection_lock
def upsert_leads(conn: sqlite3.Connection, rows: list[dict]) -> int:
    """Insert/refresh generated leads. Content is replaced, the trader-managed
    estado (and created_at) of an existing row is preserved."""
    now = _now()
    saved = 0
    for r in rows or []:
        tag = str(r.get("tag") or "").strip()
        cu = str(r.get("cu") or "").strip()
        if not tag or not cu:
            continue
        lead_type = str(r.get("lead_type") or r.get("leadType") or "general")
        rid = r.get("id") or lead_id(tag, cu, lead_type)
        existing = conn.execute(
            "SELECT estado, created_at FROM unified_leads WHERE id = ?", (rid,)
        ).fetchone()
        row = {
            "id": rid,
            "tag": tag,
            "cu": cu,
            "cliente": r.get("cliente") or r.get("clientName") or cu,
            "producto": r.get("producto") or r.get("product") or "",
            "moneda": r.get("moneda") or r.get("pair") or "USD/PEN",
            "insight": r.get("insight") or r.get("summary") or "",
            "urgencia": r.get("urgencia") if r.get("urgencia") in URGENCIAS else "Media",
            "confianza": float(r.get("confianza") or r.get("confidence") or 0.5),
            "fuente": r.get("fuente") or r.get("source") or tag,
            "explicacion": r.get("explicacion") or r.get("rationale") or r.get("evidence") or "",
            "accion": r.get("accion") or r.get("recommendedAction") or r.get("action") or "",
            "lead_type": lead_type,
            "trader": r.get("trader") or "",
            "cartera": r.get("cartera") or "",
            "ejecutivo": r.get("ejecutivo") or "",
            "estado": (existing["estado"] if existing and existing["estado"] else "nuevo"),
            "created_at": (existing["created_at"] if existing and existing["created_at"] else now),
            "updated_at": now,
        }
        placeholders = ", ".join("?" for _ in COLUMNS)
        conn.execute(
            f"INSERT OR REPLACE INTO unified_leads ({', '.join(COLUMNS)}) VALUES ({placeholders})",
            [row[c] for c in COLUMNS],
        )
        saved += 1
    conn.commit()
    return saved


@with_connection_lock
def query_leads(conn: sqlite3.Connection, filters: dict | None = None) -> list[dict]:
    filters = filters or {}
    sql = "SELECT * FROM unified_leads WHERE 1=1"
    params: list = []
    if filters.get("tag"):
        sql += " AND lower(tag) = ?"
        params.append(str(filters["tag"]).lower())
    if filters.get("urgencia"):
        sql += " AND urgencia = ?"
        params.append(filters["urgencia"])
    if filters.get("cu"):
        sql += " AND cu = ?"
        params.append(str(filters["cu"]))
    if filters.get("cliente"):
        sql += " AND (lower(cliente) LIKE ? OR lower(cu) LIKE ?)"
        like = f"%{str(filters['cliente']).lower()}%"
        params.extend([like, like])
    if filters.get("cartera"):
        sql += " AND (cartera = ? OR cartera = '' OR cartera IS NULL)"
        params.append(filters["cartera"])
    if filters.get("ejecutivo"):
        sql += " AND (ejecutivo = ? OR ejecutivo = '' OR ejecutivo IS NULL)"
        params.append(filters["ejecutivo"])
    if filters.get("minConfianza") not in (None, ""):
        sql += " AND confianza >= ?"
        params.append(float(filters["minConfianza"]))
    if not filters.get("includeDescartados"):
        sql += " AND estado != 'descartado'"
    sql += (" ORDER BY CASE urgencia WHEN 'Alta' THEN 0 WHEN 'Media' THEN 1 ELSE 2 END,"
            " confianza DESC, updated_at DESC")
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


@with_connection_lock
def update_lead(conn: sqlite3.Connection, lead_id_: str, changes: dict) -> bool:
    fields = [k for k in (changes or {}) if k in COLUMNS and k not in ("id", "created_at")]
    if not fields or not lead_id_:
        return False
    sql = ", ".join(f"{k} = ?" for k in fields) + ", updated_at = ?"
    params = [changes[k] for k in fields] + [_now(), lead_id_]
    cur = conn.execute(f"UPDATE unified_leads SET {sql} WHERE id = ?", params)
    conn.commit()
    return cur.rowcount > 0


@with_connection_lock
def counts(conn: sqlite3.Connection) -> dict:
    rows = conn.execute(
        "SELECT tag, urgencia, COUNT(*) AS n FROM unified_leads"
        " WHERE estado != 'descartado' GROUP BY tag, urgencia"
    ).fetchall()
    out: dict = {"total": 0, "byTag": {}, "byUrgencia": {}}
    for r in rows:
        out["total"] += r["n"]
        out["byTag"][r["tag"]] = out["byTag"].get(r["tag"], 0) + r["n"]
        out["byUrgencia"][r["urgencia"]] = out["byUrgencia"].get(r["urgencia"], 0) + r["n"]
    return out
