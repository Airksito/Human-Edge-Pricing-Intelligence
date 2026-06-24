"""Client conversation imports (prep) — chat-format quotes from exports.

The trader will export chat logs where each row is a conversation: whether the
operation closed, talk time, date, amounts, and the raw text. The exact export
format is not final yet, so the parser maps columns tolerantly and keeps the
raw text; the behavioral "personality" layer will be built on top once real
data lands (see follow-ups).
"""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone

import pandas as pd

from kyo.shared.domain.text import strip_accents

COLUMNS = [
    "id", "cu", "cliente", "fecha", "duracion_min", "cerro",
    "producto", "monto_usd", "spread", "resumen", "raw_text",
    "source", "created_at",
]

_CLOSED_TOKENS = {"1", "si", "sí", "yes", "true", "cerro", "cerró", "cerrada", "closed", "ganada", "aceptada"}


def init_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS client_chats (
          id TEXT PRIMARY KEY,
          cu TEXT, cliente TEXT, fecha TEXT, duracion_min REAL, cerro INTEGER,
          producto TEXT, monto_usd REAL, spread REAL,
          resumen TEXT, raw_text TEXT, source TEXT, created_at TEXT
        )
        """
    )
    conn.commit()


def _canon(header: str) -> str | None:
    h = " ".join(strip_accents(str(header or "")).lower().replace("_", " ").split())
    if h.startswith(("fecha", "feclaboral", "fec ", "date")):
        return "fecha"
    if h in ("cu",) or h.startswith(("codunico", "cod unico", "codigo unico")):
        return "cu"
    if h.startswith(("cliente", "nombre", "nomcclie")):
        return "cliente"
    if h.startswith(("duracion", "tiempo", "duration", "minutos")):
        return "duracion_min"
    if h.startswith(("cerro", "cerrada", "closed", "resultado", "estado", "outcome")):
        return "cerro"
    if h.startswith("producto"):
        return "producto"
    if h.startswith(("monto", "volumen", "amount")):
        return "monto_usd"
    if h.startswith("spread"):
        return "spread"
    if h.startswith(("resumen", "summary")):
        return "resumen"
    if h.startswith(("chat", "conversacion", "texto", "mensaje", "transcript", "raw")):
        return "raw_text"
    return None


def parse_chat_rows(df: pd.DataFrame) -> list[dict]:
    """Tolerant mapping of a chat-export sheet into chat rows. Rows need at
    least a client code; everything else is optional and kept as-is."""
    mapping: dict[str, str] = {}
    for col in df.columns:
        canon = _canon(col)
        if canon and canon not in mapping.values():
            mapping[col] = canon
    if "cu" not in mapping.values():
        return []
    sub = df[list(mapping.keys())].rename(columns=mapping)

    rows: list[dict] = []
    for _, raw in sub.iterrows():
        cu = str(raw.get("cu") or "").strip()
        if not cu:
            continue
        fecha = pd.to_datetime(raw.get("fecha"), errors="coerce")
        cerro_raw = str(raw.get("cerro") or "").strip().lower()
        try:
            dur = float(raw.get("duracion_min"))
        except (TypeError, ValueError):
            dur = None
        try:
            monto = float(raw.get("monto_usd"))
        except (TypeError, ValueError):
            monto = None
        try:
            spread = float(raw.get("spread"))
        except (TypeError, ValueError):
            spread = None
        row = {
            "cu": cu,
            "cliente": str(raw.get("cliente") or "").strip() or cu,
            "fecha": fecha.strftime("%Y-%m-%d %H:%M") if not pd.isna(fecha) else None,
            "duracion_min": dur,
            "cerro": 1 if cerro_raw in _CLOSED_TOKENS else 0,
            "producto": str(raw.get("producto") or "").strip(),
            "monto_usd": monto,
            "spread": spread,
            "resumen": str(raw.get("resumen") or "").strip(),
            "raw_text": str(raw.get("raw_text") or "").strip(),
            "source": "chat-export",
        }
        key = "|".join([row["cu"], row["fecha"] or "", f"{monto or 0:.2f}", (row["raw_text"] or row["resumen"])[:120]])
        row["id"] = hashlib.md5(key.encode("utf-8")).hexdigest()
        rows.append(row)
    return rows


def upsert_chats(conn: sqlite3.Connection, rows: list[dict]) -> int:
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    placeholders = ", ".join("?" for _ in COLUMNS)
    for r in rows:
        row = {c: r.get(c) for c in COLUMNS}
        row["created_at"] = r.get("created_at") or now
        conn.execute(
            f"INSERT OR REPLACE INTO client_chats ({', '.join(COLUMNS)}) VALUES ({placeholders})",
            [row[c] for c in COLUMNS],
        )
    conn.commit()
    return conn.execute("SELECT COUNT(*) FROM client_chats").fetchone()[0]


def chats_for_client(conn: sqlite3.Connection, cu: str) -> list[dict]:
    cur = conn.execute("SELECT * FROM client_chats WHERE cu = ? ORDER BY fecha DESC", (str(cu),))
    return [dict(r) for r in cur.fetchall()]


def chat_stats(conn: sqlite3.Connection, cu: str) -> dict:
    rows = chats_for_client(conn, cu)
    if not rows:
        return {"total": 0}
    closed = sum(1 for r in rows if r.get("cerro"))
    durations = [r["duracion_min"] for r in rows if r.get("duracion_min")]
    return {
        "total": len(rows),
        "cerradas": closed,
        "tasaCierre": round(closed / len(rows) * 100, 1),
        "duracionMediaMin": round(sum(durations) / len(durations), 1) if durations else None,
    }

