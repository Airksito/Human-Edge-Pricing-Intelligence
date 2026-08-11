"""db/client_overrides.py — Correcciones manuales de cliente por CU.

Guarda nombre/sector/segmento/telefono editados desde el frontend para que
sobrevivan a recargas y se apliquen sobre el libro (Excel/demo) para todos los
usuarios.
"""

from __future__ import annotations
import sqlite3
from datetime import datetime, timezone
from kyo.shared.infrastructure.database import with_connection_lock

FIELDS = ("name", "sector", "segment", "phone")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@with_connection_lock
def upsert(conn: sqlite3.Connection, cu: str, changes: dict) -> dict | None:
    cu = str(cu or "").strip()
    if not cu:
        return None
    # Solo campos conocidos y no vacíos se sobrescriben; el resto conserva valor.
    existing = get(conn, cu) or {"cu": cu, **{f: None for f in FIELDS}}
    row = {f: (changes[f] if f in changes and str(changes.get(f) or "").strip() != "" else existing.get(f)) for f in FIELDS}
    conn.execute(
        "INSERT OR REPLACE INTO client_overrides (cu, name, sector, segment, phone, updated_at)"
        " VALUES (?,?,?,?,?,?)",
        (cu, row["name"], row["sector"], row["segment"], row["phone"], _now()),
    )
    saved = get(conn, cu)
    conn.commit()
    return saved


@with_connection_lock
def get(conn: sqlite3.Connection, cu: str) -> dict | None:
    r = conn.execute("SELECT cu, name, sector, segment, phone, updated_at FROM client_overrides WHERE cu = ?", (str(cu),)).fetchone()
    return dict(r) if r else None


@with_connection_lock
def get_all(conn: sqlite3.Connection) -> dict[str, dict]:
    rows = conn.execute("SELECT cu, name, sector, segment, phone FROM client_overrides").fetchall()
    return {str(r["cu"]): dict(r) for r in rows}


@with_connection_lock
def apply_to_clients(conn: sqlite3.Connection, clients: list[dict]) -> int:
    """Muta in-place la lista de clientes con los overrides guardados.
    Devuelve cuántos clientes fueron modificados."""
    overrides = get_all(conn)
    if not overrides:
        return 0
    n = 0
    for c in clients:
        ov = overrides.get(str(c.get("cu")))
        if not ov:
            continue
        applied = False
        for f in FIELDS:
            val = ov.get(f)
            if val not in (None, ""):
                c[f] = val
                applied = True
        if applied:
            n += 1
    return n
