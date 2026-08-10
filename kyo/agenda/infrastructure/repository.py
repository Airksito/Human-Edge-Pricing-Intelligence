"""Repositorio SQLite de Agenda, aislado por ``owner_id``."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone

from kyo.agenda.domain.models import ValidationError, lima_today
from kyo.shared.infrastructure.database import with_connection_lock


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _json_dump(value: dict) -> str:
    return json.dumps(value or {}, ensure_ascii=False, separators=(",", ":"))


def _json_load(value) -> dict:
    if not value:
        return {}
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, dict) else {}
    except (TypeError, ValueError):
        return {}


ITEM_COLUMNS = [
    "id", "owner_id", "owner_name", "cu", "client_name", "title", "kind",
    "scheduled_date", "scheduled_time", "all_day", "status", "contact_state",
    "channel", "product", "direction", "currency", "volume_usd", "notes",
    "location", "intelligence_snapshot", "organizer_name",
    "organizer_email", "reminder_minutes", "ics_uid", "sequence",
    "graph_provider", "graph_event_id", "graph_transaction_id", "sync_status",
    "completed_at", "cancelled_at", "created_at", "updated_at",
]

_ITEM_PUBLIC = {
    "owner_id": "ownerId", "owner_name": "ownerName", "client_name": "clientName",
    "scheduled_date": "scheduledDate", "scheduled_time": "scheduledTime",
    "all_day": "allDay", "contact_state": "contactState", "volume_usd": "volumeUSD",
    "intelligence_snapshot": "intelligenceSnapshot",
    "organizer_name": "organizerName", "organizer_email": "organizerEmail",
    "reminder_minutes": "reminderMinutes", "ics_uid": "icsUid",
    "graph_provider": "graphProvider", "graph_event_id": "graphEventId",
    "graph_transaction_id": "graphTransactionId", "sync_status": "syncStatus",
    "completed_at": "completedAt", "cancelled_at": "cancelledAt",
    "created_at": "createdAt", "updated_at": "updatedAt",
}


# Columnas del motor generativo retirado: siguen existiendo en bases creadas
# antes de su eliminación, pero no forman parte del contrato público.
_RETIRED_ITEM_COLUMNS = {
    "recommendation_text", "recommendation_rationale", "recommendation_confirmed",
}


def _public_item(row: sqlite3.Row | dict) -> dict:
    raw = dict(row)
    result = {}
    for key, value in raw.items():
        if key in _RETIRED_ITEM_COLUMNS:
            continue
        public = _ITEM_PUBLIC.get(key, key)
        if key == "intelligence_snapshot":
            value = _json_load(value)
        elif key == "all_day":
            value = bool(value)
        result[public] = value
    return result


def _public_participant(row: sqlite3.Row | dict) -> dict:
    raw = dict(row)
    return {
        "id": raw.get("id"),
        "contactId": raw.get("contact_id"),
        "scope": raw.get("scope"),
        "name": raw.get("name"),
        "email": raw.get("email"),
        "role": raw.get("role"),
        "team": raw.get("team"),
    }


def _public_interaction(row: sqlite3.Row | dict) -> dict:
    raw = dict(row)
    return {
        "id": raw.get("id"),
        "itemId": raw.get("item_id"),
        "ownerId": raw.get("owner_id"),
        "outcome": raw.get("outcome"),
        "channel": raw.get("channel"),
        "notes": raw.get("notes"),
        "contactId": raw.get("contact_id"),
        "contactName": raw.get("contact_name"),
        "actorName": raw.get("actor_name"),
        "occurredAt": raw.get("occurred_at"),
        "createdAt": raw.get("created_at"),
    }


def _public_contact(row: sqlite3.Row | dict) -> dict:
    raw = dict(row)
    return {
        "id": raw.get("id"), "ownerId": raw.get("owner_id"),
        "scope": raw.get("scope"), "cu": raw.get("cu"),
        "name": raw.get("name"), "email": raw.get("email"),
        "phone": raw.get("phone"),
        "role": raw.get("role"), "team": raw.get("team"),
        "createdAt": raw.get("created_at"), "updatedAt": raw.get("updated_at"),
    }


def _replace_participants(
    conn: sqlite3.Connection, item_id: str, owner_id: str, participants: list[dict]
) -> None:
    conn.execute("DELETE FROM agenda_participants WHERE item_id = ?", (item_id,))
    now = _now()
    for participant in participants:
        contact_id = participant.get("contact_id")
        contact = None
        if contact_id:
            contact = conn.execute(
                "SELECT * FROM agenda_contacts WHERE id = ? AND owner_id = ?",
                (contact_id, owner_id),
            ).fetchone()
            if not contact:
                raise ValidationError("contactId no pertenece al propietario de la agenda")
        def snapshot(key):
            return participant.get(key) or (contact[key] if contact is not None else None)
        conn.execute(
            """INSERT INTO agenda_participants
               (id, item_id, contact_id, scope, name, email, role, team, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                uuid.uuid4().hex, item_id, contact_id,
                snapshot("scope") or "client", snapshot("name"),
                snapshot("email"), snapshot("role"), snapshot("team"), now,
            ),
        )


def _enrich_items(conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> list[dict]:
    if not rows:
        return []
    items = [_public_item(row) for row in rows]
    by_id = {item["id"]: item for item in items}
    placeholders = ",".join("?" for _ in items)
    ids = list(by_id)
    for item in items:
        item["participants"] = []
        item["latestContact"] = None
    participant_rows = conn.execute(
        f"SELECT * FROM agenda_participants WHERE item_id IN ({placeholders}) ORDER BY created_at, id",
        ids,
    ).fetchall()
    for row in participant_rows:
        by_id[row["item_id"]]["participants"].append(_public_participant(row))
    interaction_rows = conn.execute(
        f"""SELECT * FROM agenda_interactions
            WHERE item_id IN ({placeholders})
            ORDER BY occurred_at DESC, created_at DESC, id DESC""",
        ids,
    ).fetchall()
    for row in interaction_rows:
        item = by_id[row["item_id"]]
        if item["latestContact"] is None:
            item["latestContact"] = _public_interaction(row)
    return items


@with_connection_lock
def create_item(
    conn: sqlite3.Connection, row: dict, participants: list[dict]
) -> dict:
    now = _now()
    stored = {key: row.get(key) for key in ITEM_COLUMNS}
    stored["id"] = uuid.uuid4().hex
    stored["ics_uid"] = f"agenda-{uuid.uuid4().hex}@humanedge.local"
    stored["sequence"] = 0
    stored["intelligence_snapshot"] = _json_dump(row.get("intelligence_snapshot"))
    stored["created_at"] = now
    stored["updated_at"] = now
    if stored.get("status") == "completed":
        stored["completed_at"] = now
    if stored.get("status") == "cancelled":
        stored["cancelled_at"] = now
    placeholders = ", ".join("?" for _ in ITEM_COLUMNS)
    try:
        conn.execute(
            f"INSERT INTO agenda_items ({', '.join(ITEM_COLUMNS)}) VALUES ({placeholders})",
            [stored[column] for column in ITEM_COLUMNS],
        )
        _replace_participants(conn, stored["id"], stored["owner_id"], participants)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return get_item(conn, stored["id"], stored["owner_id"])


@with_connection_lock
def get_item(conn: sqlite3.Connection, item_id: str, owner_id: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM agenda_items WHERE id = ? AND owner_id = ?", (item_id, owner_id)
    ).fetchone()
    if not row:
        return None
    item = _enrich_items(conn, [row])[0]
    interactions = conn.execute(
        """SELECT * FROM agenda_interactions
           WHERE item_id = ? AND owner_id = ?
           ORDER BY occurred_at DESC, created_at DESC, id DESC""",
        (item_id, owner_id),
    ).fetchall()
    item["interactions"] = [_public_interaction(entry) for entry in interactions]
    return item


@with_connection_lock
def list_items(conn: sqlite3.Connection, owner_id: str, filters: dict) -> list[dict]:
    where = ["owner_id = ?"]
    params: list = [owner_id]
    if filters.get("cu"):
        where.append("cu = ?")
        params.append(filters["cu"])
    if filters.get("date_from"):
        where.append("scheduled_date >= ?")
        params.append(filters["date_from"])
    if filters.get("date_to"):
        where.append("scheduled_date <= ?")
        params.append(filters["date_to"])
    if filters.get("status"):
        where.append("status = ?")
        params.append(filters["status"])
    elif not filters.get("include_completed"):
        where.append("status = 'pending'")
    today = lima_today()
    params.extend([today, today])
    rows = conn.execute(
        f"""SELECT * FROM agenda_items WHERE {' AND '.join(where)}
            ORDER BY
              CASE
                WHEN status != 'pending' THEN 3
                WHEN scheduled_date < ? THEN 0
                WHEN scheduled_date = ? THEN 1
                ELSE 2
              END,
              scheduled_date ASC,
              CASE WHEN scheduled_time IS NULL THEN 0 ELSE 1 END,
              scheduled_time ASC,
              created_at ASC""",
        params,
    ).fetchall()
    return _enrich_items(conn, rows)


@with_connection_lock
def update_item(
    conn: sqlite3.Connection,
    item_id: str,
    owner_id: str,
    changes: dict,
    participants: list[dict] | None,
) -> dict | None:
    current = conn.execute(
        "SELECT * FROM agenda_items WHERE id = ? AND owner_id = ?", (item_id, owner_id)
    ).fetchone()
    if not current:
        return None
    changes = dict(changes)
    if "scheduled_time" in changes and "all_day" not in changes:
        changes["all_day"] = int(changes["scheduled_time"] is None)
    effective_all_day = bool(changes.get("all_day", current["all_day"]))
    effective_time = changes.get("scheduled_time", current["scheduled_time"])
    if effective_all_day:
        changes["scheduled_time"] = None
    elif not effective_time:
        raise ValidationError("scheduledTime es requerido cuando allDay es false")
    if "intelligence_snapshot" in changes:
        changes["intelligence_snapshot"] = _json_dump(changes["intelligence_snapshot"])
    now = _now()
    if changes.get("status") == "completed" and current["status"] != "completed":
        changes["completed_at"] = now
        changes["cancelled_at"] = None
    elif changes.get("status") == "cancelled" and current["status"] != "cancelled":
        changes["cancelled_at"] = now
        changes["completed_at"] = None
    elif changes.get("status") == "pending":
        changes["completed_at"] = None
        changes["cancelled_at"] = None
    changes["updated_at"] = now
    changes["sequence"] = int(current["sequence"] or 0) + 1
    try:
        if changes:
            fields = list(changes)
            conn.execute(
                f"UPDATE agenda_items SET {', '.join(f'{key} = ?' for key in fields)} "
                "WHERE id = ? AND owner_id = ?",
                [changes[key] for key in fields] + [item_id, owner_id],
            )
        if participants is not None:
            _replace_participants(conn, item_id, owner_id, participants)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return get_item(conn, item_id, owner_id)


@with_connection_lock
def cancel_item(conn: sqlite3.Connection, item_id: str, owner_id: str) -> dict | None:
    return update_item(conn, item_id, owner_id, {"status": "cancelled"}, None)


@with_connection_lock
def add_interaction(
    conn: sqlite3.Connection,
    item_id: str,
    owner_id: str,
    interaction: dict,
    item_changes: dict,
) -> tuple[dict, dict] | None:
    current = conn.execute(
        "SELECT * FROM agenda_items WHERE id = ? AND owner_id = ?", (item_id, owner_id)
    ).fetchone()
    if not current:
        return None
    now = _now()
    interaction_id = uuid.uuid4().hex
    occurred_at = interaction.get("occurred_at") or now
    contact_id = interaction.get("contact_id")
    contact = None
    if contact_id:
        contact = conn.execute(
            "SELECT * FROM agenda_contacts WHERE id = ? AND owner_id = ?",
            (contact_id, owner_id),
        ).fetchone()
        if not contact:
            raise ValidationError("contactId no pertenece al propietario de la agenda")
    contact_name = interaction.get("contact_name") or (
        contact["name"] if contact is not None else None
    )
    actor_name = interaction.get("actor_name") or current["owner_name"]
    try:
        conn.execute(
            """INSERT INTO agenda_interactions
               (id, item_id, owner_id, outcome, channel, notes, occurred_at, created_at,
                contact_id, contact_name, actor_name)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                interaction_id, item_id, owner_id, interaction["outcome"],
                interaction.get("channel"), interaction.get("notes"), occurred_at, now,
                contact_id, contact_name, actor_name,
            ),
        )
        changes = dict(item_changes)
        changes["updated_at"] = now
        changes["sequence"] = int(current["sequence"] or 0) + 1
        if changes.get("status") == "completed":
            changes["completed_at"] = now
            changes["cancelled_at"] = None
        else:
            changes["completed_at"] = None
            changes["cancelled_at"] = None
        fields = list(changes)
        conn.execute(
            f"UPDATE agenda_items SET {', '.join(f'{key} = ?' for key in fields)} "
            "WHERE id = ? AND owner_id = ?",
            [changes[key] for key in fields] + [item_id, owner_id],
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    saved_interaction = conn.execute(
        "SELECT * FROM agenda_interactions WHERE id = ?", (interaction_id,)
    ).fetchone()
    return get_item(conn, item_id, owner_id), _public_interaction(saved_interaction)


@with_connection_lock
def counts(conn: sqlite3.Connection, owner_id: str) -> dict:
    today = lima_today()
    rows = conn.execute(
        "SELECT status, scheduled_date, COUNT(*) n FROM agenda_items WHERE owner_id = ? "
        "GROUP BY status, scheduled_date",
        (owner_id,),
    ).fetchall()
    result = {
        "overdue": 0, "today": 0, "upcoming": 0, "pending": 0,
        "completed": 0, "cancelled": 0, "total": 0,
    }
    for row in rows:
        n = int(row["n"])
        status = row["status"]
        result[status] = result.get(status, 0) + n
        result["total"] += n
        if status == "pending":
            if row["scheduled_date"] < today:
                result["overdue"] += n
            elif row["scheduled_date"] == today:
                result["today"] += n
            else:
                result["upcoming"] += n
    return result


@with_connection_lock
def create_contact(conn: sqlite3.Connection, row: dict) -> dict:
    now = _now()
    contact_id = uuid.uuid4().hex
    conn.execute(
        """INSERT INTO agenda_contacts
           (id, owner_id, scope, cu, name, email, phone, role, team, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            contact_id, row["owner_id"], row["scope"], row.get("cu"), row.get("name"),
            row.get("email"), row.get("phone"), row.get("role"), row.get("team"), now, now,
        ),
    )
    conn.commit()
    return _public_contact(conn.execute(
        "SELECT * FROM agenda_contacts WHERE id = ?", (contact_id,)
    ).fetchone())


@with_connection_lock
def list_contacts(conn: sqlite3.Connection, owner_id: str, scope=None, cu=None) -> list[dict]:
    where = ["owner_id = ?"]
    params = [owner_id]
    if scope:
        where.append("scope = ?")
        params.append(scope)
    if cu:
        # Contactos de banca son globales y utiles junto con los del cliente.
        where.append("(cu = ? OR (scope = 'bank' AND cu IS NULL))")
        params.append(cu)
    rows = conn.execute(
        f"SELECT * FROM agenda_contacts WHERE {' AND '.join(where)} "
        "ORDER BY scope, COALESCE(name, email, phone, role, team, cu), created_at",
        params,
    ).fetchall()
    return [_public_contact(row) for row in rows]


@with_connection_lock
def update_contact(
    conn: sqlite3.Connection, contact_id: str, owner_id: str, changes: dict
) -> dict | None:
    current = conn.execute(
        "SELECT * FROM agenda_contacts WHERE id = ? AND owner_id = ?",
        (contact_id, owner_id),
    ).fetchone()
    if not current:
        return None
    merged = dict(current)
    merged.update(changes)
    if not any(merged.get(key) for key in ("cu", "name", "email", "phone", "role", "team")):
        raise ValidationError("el contacto no puede estar completamente vacio")
    changes = dict(changes)
    changes["updated_at"] = _now()
    fields = list(changes)
    conn.execute(
        f"UPDATE agenda_contacts SET {', '.join(f'{key} = ?' for key in fields)} "
        "WHERE id = ? AND owner_id = ?",
        [changes[key] for key in fields] + [contact_id, owner_id],
    )
    conn.commit()
    return _public_contact(conn.execute(
        "SELECT * FROM agenda_contacts WHERE id = ? AND owner_id = ?",
        (contact_id, owner_id),
    ).fetchone())


@with_connection_lock
def delete_contact(conn: sqlite3.Connection, contact_id: str, owner_id: str) -> bool:
    cursor = conn.execute(
        "DELETE FROM agenda_contacts WHERE id = ? AND owner_id = ?", (contact_id, owner_id)
    )
    conn.commit()
    return cursor.rowcount > 0


@with_connection_lock
def items_by_ids(
    conn: sqlite3.Connection, owner_id: str, item_ids: list[str]
) -> list[dict]:
    if not item_ids:
        return []
    unique_ids = list(dict.fromkeys(item_ids))
    placeholders = ",".join("?" for _ in unique_ids)
    rows = conn.execute(
        f"SELECT * FROM agenda_items WHERE owner_id = ? AND id IN ({placeholders})",
        [owner_id, *unique_ids],
    ).fetchall()
    by_id = {row["id"]: row for row in rows}
    ordered = [by_id[item_id] for item_id in unique_ids if item_id in by_id]
    return _enrich_items(conn, ordered)
