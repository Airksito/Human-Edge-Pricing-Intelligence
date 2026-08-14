"""db/quotes.py — Repositorio de cotizaciones. Migrado de src/quotes_db.py."""

from __future__ import annotations
import csv, io, sqlite3, uuid
from datetime import datetime, timezone

import pandas as pd
from kyo.shared.infrastructure.database import with_connection_lock

COLUMNS = [
    "id", "fecha", "cu", "cliente", "producto", "moneda", "tipo",
    "volumen_usd", "spread", "tc", "estado", "trader", "canal",
    "motivo_rechazo", "spread_competidor", "contraoferta", "notas",
    "volumen_div", "tc_tr", "usd_pen_reference", "rof_pen", "spread_source",
    "quote_convention", "volume_basis", "quality_flags",
    "sim_meta", "source", "created_at", "updated_at",
]
# Subset returned by the list endpoint — omits detail-only fields loaded lazily.
SLIM_COLUMNS = [
    "id", "fecha", "cu", "cliente", "producto", "moneda", "tipo",
    "volumen_usd", "spread", "tc", "estado", "trader", "source",
    "volumen_div", "tc_tr", "usd_pen_reference", "rof_pen", "spread_source",
    "quote_convention", "volume_basis", "quality_flags",
]
_FILTERABLE  = {"cu", "trader", "estado", "producto", "moneda", "source"}
_NUMERIC     = {
    "volumen_usd", "spread", "tc", "spread_competidor", "contraoferta",
    "volumen_div", "tc_tr", "usd_pen_reference", "rof_pen", "spread_source",
}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _select_quote(conn: sqlite3.Connection, quote_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM quotes WHERE id = ?", (quote_id,)).fetchone()
    return dict(row) if row else None


@with_connection_lock
def insert_and_get(conn: sqlite3.Connection, data: dict) -> dict:
    now = _now()
    row = {k: data.get(k) for k in COLUMNS}
    row["id"]         = data.get("id") or uuid.uuid4().hex
    row["fecha"]      = data.get("fecha") or now
    row["created_at"] = data.get("created_at") or now
    row["updated_at"] = now
    ph = ", ".join("?" for _ in COLUMNS)
    conn.execute(f"INSERT OR REPLACE INTO quotes ({', '.join(COLUMNS)}) VALUES ({ph})", [row[c] for c in COLUMNS])
    saved = _select_quote(conn, row["id"])
    if saved is None:
        raise sqlite3.IntegrityError("No se pudo recuperar la cotización guardada.")
    conn.commit()
    return saved


def insert(conn: sqlite3.Connection, data: dict) -> str:
    return insert_and_get(conn, data)["id"]


@with_connection_lock
def get(conn: sqlite3.Connection, quote_id: str) -> dict | None:
    return _select_quote(conn, quote_id)


@with_connection_lock
def query(conn: sqlite3.Connection, filters: dict | None = None) -> list[dict]:
    filters = filters or {}
    where, params = [], []
    for k in _FILTERABLE:
        v = filters.get(k)
        if v not in (None, ""):
            where.append(f"{k} = ?"); params.append(v)
    if filters.get("fecha_desde"): where.append("fecha >= ?"); params.append(filters["fecha_desde"])
    if filters.get("fecha_hasta"): where.append("fecha <= ?"); params.append(filters["fecha_hasta"])
    sql = "SELECT * FROM quotes" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY fecha DESC"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


@with_connection_lock
def query_slim(conn: sqlite3.Connection, filters: dict | None = None) -> list[dict]:
    """List endpoint subset — excludes detail-only columns (canal, notas, motivo_rechazo, etc.)."""
    filters = filters or {}
    where, params = [], []
    for k in _FILTERABLE:
        v = filters.get(k)
        if v not in (None, ""):
            where.append(f"{k} = ?"); params.append(v)
    if filters.get("fecha_desde"): where.append("fecha >= ?"); params.append(filters["fecha_desde"])
    if filters.get("fecha_hasta"): where.append("fecha <= ?"); params.append(filters["fecha_hasta"])
    cols = ", ".join(SLIM_COLUMNS)
    sql = f"SELECT {cols} FROM quotes" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY fecha DESC"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


@with_connection_lock
def update_and_get(
    conn: sqlite3.Connection, quote_id: str, changes: dict
) -> tuple[bool, dict | None]:
    fields = [k for k in changes if k in COLUMNS and k != "id"]
    if not fields:
        return False, None
    sql = ", ".join(f"{k} = ?" for k in fields) + ", updated_at = ?"
    cur = conn.execute(f"UPDATE quotes SET {sql} WHERE id = ?", [changes[k] for k in fields] + [_now(), quote_id])
    saved = _select_quote(conn, quote_id) if cur.rowcount else None
    if cur.rowcount and saved is None:
        raise sqlite3.IntegrityError("No se pudo recuperar la cotización actualizada.")
    conn.commit()
    return cur.rowcount > 0, saved


def update(conn: sqlite3.Connection, quote_id: str, changes: dict) -> bool:
    ok, _saved = update_and_get(conn, quote_id, changes)
    return ok


@with_connection_lock
def delete(conn: sqlite3.Connection, quote_id: str) -> bool:
    cur = conn.execute("DELETE FROM quotes WHERE id = ?", (quote_id,))
    conn.commit()
    return cur.rowcount > 0


@with_connection_lock
def upsert_many(conn: sqlite3.Connection, rows: list[dict]) -> int:
    now = _now()
    ph  = ", ".join("?" for _ in COLUMNS)
    sql = f"INSERT OR REPLACE INTO quotes ({', '.join(COLUMNS)}) VALUES ({ph})"
    payload = []
    for r in rows:
        rec = {k: r.get(k) for k in COLUMNS}
        rec["id"]         = r.get("id") or uuid.uuid4().hex
        rec["fecha"]      = r.get("fecha") or now
        rec["created_at"] = r.get("created_at") or now
        rec["updated_at"] = now
        payload.append([rec[c] for c in COLUMNS])
    if payload:
        conn.executemany(sql, payload)
        conn.commit()
    return conn.execute("SELECT COUNT(*) FROM quotes").fetchone()[0]


def upsert_from_df(conn: sqlite3.Connection, df: pd.DataFrame) -> int:
    col_map = {"nombre_cliente": "cliente", "tipo_ope": "tipo", "ticket": "id", "fecha_laboral": "fecha"}
    rev = {v: k for k, v in col_map.items()}
    rows = []
    for _, r in df.iterrows():
        rec: dict = {}
        for col in COLUMNS:
            src = rev.get(col, col)
            val = r.get(src) if src in r.index else r.get(col)
            # Convert pandas Timestamp / numpy types to Python primitives for SQLite
            import pandas as _pd
            if val is _pd.NaT or val is None:
                val = None
            elif hasattr(val, "isoformat"):
                try:
                    val = val.isoformat()
                except Exception:
                    val = None
            elif hasattr(val, "item"):
                val = val.item()
            rec[col] = val
        rec["estado"] = "ejecutado"
        rec["source"] = "upload"
        rows.append(rec)
    return upsert_many(conn, rows)


@with_connection_lock
def export_csv(conn: sqlite3.Connection, include_upload: bool = True) -> bytes:
    sql = "SELECT * FROM quotes"
    if not include_upload:
        sql += " WHERE COALESCE(source, '') != 'upload'"
    sql += " ORDER BY created_at"
    rows = [dict(r) for r in conn.execute(sql).fetchall()]
    buf  = io.StringIO()
    w    = csv.DictWriter(buf, fieldnames=COLUMNS, delimiter=";")
    w.writeheader(); w.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def from_csv(data: bytes) -> list[dict]:
    text = data.decode("utf-8-sig", "replace")
    rows = []
    for raw in csv.DictReader(io.StringIO(text), delimiter=";"):
        row = {}
        for k, v in (raw or {}).items():
            if k not in COLUMNS: continue
            if v in (None, ""): row[k] = None
            elif k in _NUMERIC:
                try: row[k] = float(v)
                except ValueError: row[k] = None
            else: row[k] = v
        if row.get("id") or row.get("cu"): rows.append(row)
    return rows
