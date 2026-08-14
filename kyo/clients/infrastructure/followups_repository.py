"""db/client_followups.py — Checklist de seguimiento diario del Calendario.

Registra a quién ya contactó y a quién ya cotizó el trader **ese día**. La llave
es ``(owner_id, cu, followup_date)``, la misma identidad ``fecha:cu`` que la UI
del calendario ya usa para deduplicar y para cruzar la agenda: las filas del
pronóstico se derivan en cada request y no tienen id propio.

``quoted`` es tri-estado a propósito:

* ``None``  → sin decisión del trader; manda la evidencia de la tabla ``quotes``.
* ``1``/``0`` → decisión explícita, que vence a esa evidencia en ambos sentidos
  (si no, desmarcar algo que el automático marcó sería imposible).
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta, timezone

from kyo.shared.infrastructure.database import with_connection_lock

FIELDS = ("contacted", "quoted")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def clean_day(value: object) -> str:
    """Normaliza a ``YYYY-MM-DD``. Devuelve "" si no es una fecha utilizable."""
    text = str(value or "").strip()[:10]
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return ""


def _flag(value: object) -> int | None:
    """None conserva el tri-estado; el resto colapsa a 0/1."""
    if value is None or value == "":
        return None
    if isinstance(value, str):
        return 0 if value.strip().lower() in ("0", "false", "no", "") else 1
    return 1 if value else 0


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "cu": str(row["cu"]),
        "date": str(row["followup_date"]),
        "contacted": None if row["contacted"] is None else bool(row["contacted"]),
        "quoted": None if row["quoted"] is None else bool(row["quoted"]),
        "updatedAt": row["updated_at"],
    }


@with_connection_lock
def upsert(
    conn: sqlite3.Connection, owner_id: str, cu: str, day: str, changes: dict
) -> dict | None:
    """Escribe sólo las marcas presentes en ``changes``.

    Marcar "contactado" no puede borrar un "cotizado" que el trader ya forzó,
    así que las claves ausentes conservan su valor previo.
    """
    owner_id = str(owner_id or "").strip()
    cu = str(cu or "").strip()
    day = clean_day(day)
    if not owner_id or not cu or not day:
        return None

    current = get(conn, owner_id, cu, day) or {field: None for field in FIELDS}
    row = {
        field: (_flag(changes[field]) if field in changes else current.get(field))
        for field in FIELDS
    }
    conn.execute(
        "INSERT INTO client_followups (owner_id, cu, followup_date, contacted, quoted, updated_at)"
        " VALUES (?,?,?,?,?,?)"
        " ON CONFLICT(owner_id, cu, followup_date) DO UPDATE SET"
        " contacted = excluded.contacted, quoted = excluded.quoted,"
        " updated_at = excluded.updated_at",
        (owner_id, cu, day, row["contacted"], row["quoted"], _now()),
    )
    saved = get(conn, owner_id, cu, day)
    conn.commit()
    return saved


@with_connection_lock
def get(conn: sqlite3.Connection, owner_id: str, cu: str, day: str) -> dict | None:
    row = conn.execute(
        "SELECT cu, followup_date, contacted, quoted, updated_at FROM client_followups"
        " WHERE owner_id = ? AND cu = ? AND followup_date = ?",
        (str(owner_id), str(cu), clean_day(day)),
    ).fetchone()
    return _row_to_dict(row) if row else None


@with_connection_lock
def list_range(
    conn: sqlite3.Connection, owner_id: str, date_from: str, date_to: str
) -> list[dict]:
    """Marcas manuales del trader en el rango (ambos extremos incluidos)."""
    start, end = clean_day(date_from), clean_day(date_to)
    if not owner_id or not start or not end:
        return []
    rows = conn.execute(
        "SELECT cu, followup_date, contacted, quoted, updated_at FROM client_followups"
        " WHERE owner_id = ? AND followup_date >= ? AND followup_date <= ?"
        " ORDER BY followup_date, cu",
        (str(owner_id), start, end),
    ).fetchall()
    return [_row_to_dict(row) for row in rows]


@with_connection_lock
def auto_quoted(
    conn: sqlite3.Connection, date_from: str, date_to: str
) -> set[tuple[str, str]]:
    """Pares ``(cu, día)`` con una cotización guardada en ese día.

    ``quotes.fecha`` mezcla fecha sola y timestamp ISO según el origen, así que
    el corte superior es el día siguiente y el día se recorta en Python; la
    comparación lexicográfica sigue siendo correcta y usa ``idx_quotes_fecha``.
    Se excluye ``source = 'upload'`` — esas filas son el volcado del libro de
    operaciones, no cotizaciones que el trader capturó, y es el mismo criterio
    que ya aplica ``/api/quotes``.
    """
    start, end = clean_day(date_from), clean_day(date_to)
    if not start or not end:
        return set()
    upper = (date.fromisoformat(end) + timedelta(days=1)).isoformat()
    rows = conn.execute(
        "SELECT cu, fecha FROM quotes"
        " WHERE fecha >= ? AND fecha < ? AND COALESCE(source, '') != 'upload'"
        " AND cu IS NOT NULL AND cu != ''",
        (start, upper),
    ).fetchall()
    return {(str(row["cu"]), str(row["fecha"])[:10]) for row in rows}


def range_state(
    conn: sqlite3.Connection, owner_id: str, date_from: str, date_to: str
) -> list[dict]:
    """Vista efectiva que consume el Calendario: marcas manuales + automáticas.

    ``quoted`` es el valor que debe pintar la UI; ``quotedAuto`` se conserva
    aparte para poder explicar de dónde salió la marca.
    """
    manual = {(item["cu"], item["date"]): item for item in list_range(conn, owner_id, date_from, date_to)}
    automatic = auto_quoted(conn, date_from, date_to)

    out: dict[tuple[str, str], dict] = {}
    for key, item in manual.items():
        auto = key in automatic
        out[key] = {
            **item,
            "contacted": bool(item["contacted"]),
            "quoted": auto if item["quoted"] is None else bool(item["quoted"]),
            "quotedAuto": auto,
        }
    for key in automatic - set(manual):
        cu, day = key
        out[key] = {
            "cu": cu, "date": day, "contacted": False,
            "quoted": True, "quotedAuto": True, "updatedAt": None,
        }
    return [out[key] for key in sorted(out, key=lambda key: (key[1], key[0]))]
