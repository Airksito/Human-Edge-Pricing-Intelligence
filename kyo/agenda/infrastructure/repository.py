"""Repositorio SQLite de Agenda, aislado por ``owner_id``."""

from __future__ import annotations

import json
import sqlite3
import uuid
import calendar
from datetime import date, datetime, timedelta, timezone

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
    "recurrence_series_id", "recurrence_rule", "recurrence_index",
    "recurrence_generated_until",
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
    "recurrence_series_id": "seriesId", "recurrence_rule": "recurrence",
    "recurrence_index": "recurrenceIndex",
    "recurrence_generated_until": "recurrenceGeneratedUntil",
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
        elif key == "recurrence_rule":
            value = _json_load(value) if value else None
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


def _add_months(value: date, months: int) -> date:
    total = value.year * 12 + value.month - 1 + months
    year, month_index = divmod(total, 12)
    month = month_index + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _add_years(value: date, years: int) -> date:
    day = min(value.day, calendar.monthrange(value.year + years, value.month)[1])
    return date(value.year + years, value.month, day)


def _recurrence_dates(start: date, rule: dict, horizon: date) -> list[date]:
    """Expande una regla hasta ``horizon`` de forma determinista e inclusiva."""
    frequency = rule.get("frequency")
    interval = max(1, int(rule.get("interval") or 1))
    until = date.fromisoformat(rule["until"]) if rule.get("until") else horizon
    limit = min(until, horizon)
    if limit < start:
        return []
    output: list[date] = []
    if frequency == "daily":
        current = start
        while current <= limit:
            output.append(current)
            current += timedelta(days=interval)
    elif frequency == "weekly":
        weekdays = set(rule.get("weekdays") or [start.weekday()])
        anchor_week = start - timedelta(days=start.weekday())
        current = start
        while current <= limit:
            week = (current - anchor_week).days // 7
            if week % interval == 0 and current.weekday() in weekdays:
                output.append(current)
            current += timedelta(days=1)
    elif frequency == "monthly":
        index = 0
        while True:
            current = _add_months(start, index * interval)
            if current > limit:
                break
            output.append(current)
            index += 1
    elif frequency == "yearly":
        index = 0
        while True:
            current = _add_years(start, index * interval)
            if current > limit:
                break
            output.append(current)
            index += 1
    if len(output) > 5000:
        raise ValidationError("la recurrencia genera demasiadas ocurrencias")
    return output


def _participant_snapshots(conn: sqlite3.Connection, item_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT contact_id, scope, name, email, role, team "
        "FROM agenda_participants WHERE item_id = ? ORDER BY created_at, id",
        (item_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def _insert_item_record(
    conn: sqlite3.Connection,
    row: dict,
    participants: list[dict],
    *,
    series_id: str | None = None,
    recurrence_rule: dict | None = None,
    recurrence_index: int | None = None,
    generated_until: str | None = None,
) -> str:
    now = _now()
    stored = {key: row.get(key) for key in ITEM_COLUMNS}
    stored["id"] = uuid.uuid4().hex
    stored["ics_uid"] = f"agenda-{uuid.uuid4().hex}@humanedge.local"
    stored["sequence"] = int(row.get("sequence") or 0)
    stored["intelligence_snapshot"] = _json_dump(row.get("intelligence_snapshot"))
    stored["recurrence_series_id"] = series_id
    stored["recurrence_rule"] = _json_dump(recurrence_rule) if recurrence_rule else None
    stored["recurrence_index"] = recurrence_index
    stored["recurrence_generated_until"] = generated_until
    stored["created_at"] = now
    stored["updated_at"] = now
    if stored.get("status") == "completed":
        stored["completed_at"] = now
    if stored.get("status") == "cancelled":
        stored["cancelled_at"] = now
    placeholders = ", ".join("?" for _ in ITEM_COLUMNS)
    conn.execute(
        f"INSERT INTO agenda_items ({', '.join(ITEM_COLUMNS)}) VALUES ({placeholders})",
        [stored[column] for column in ITEM_COLUMNS],
    )
    _replace_participants(conn, stored["id"], stored["owner_id"], participants)
    return stored["id"]


def _expand_open_series(
    conn: sqlite3.Connection, owner_id: str, requested_horizon: date | None = None
) -> None:
    """Mantiene dos años móviles para reglas sin fecha límite.

    La regla persiste como ``end=never``; materializar una ventana evita crear
    infinitas filas y la amplía automáticamente al consultar Agenda.
    """
    rows = conn.execute(
        """SELECT * FROM agenda_items
           WHERE owner_id = ? AND recurrence_series_id IS NOT NULL
             AND recurrence_rule IS NOT NULL
             AND status = 'pending'
           ORDER BY recurrence_series_id, recurrence_index, scheduled_date""",
        (owner_id,),
    ).fetchall()
    groups: dict[str, list[sqlite3.Row]] = {}
    for row in rows:
        groups.setdefault(row["recurrence_series_id"], []).append(row)
    today = date.fromisoformat(lima_today())
    default_horizon = _add_years(today, 2)
    horizon = max(default_horizon, requested_horizon or default_horizon)
    changed = False
    for series_id, members in groups.items():
        root = members[0]
        rule = _json_load(root["recurrence_rule"])
        if rule.get("end") != "never" or not rule.get("frequency"):
            continue
        start = date.fromisoformat(root["scheduled_date"])
        wanted = _recurrence_dates(start, rule, horizon)
        existing = {row["scheduled_date"] for row in members}
        participants = _participant_snapshots(conn, root["id"])
        template = dict(root)
        template.update({
            "status": "pending", "contact_state": "required",
            "completed_at": None, "cancelled_at": None,
        })
        for index, occurrence in enumerate(wanted):
            iso = occurrence.isoformat()
            if iso in existing:
                continue
            template["scheduled_date"] = iso
            _insert_item_record(
                conn, template, participants, series_id=series_id,
                recurrence_rule=rule, recurrence_index=index,
                generated_until=horizon.isoformat(),
            )
            changed = True
        conn.execute(
            "UPDATE agenda_items SET recurrence_generated_until = ? "
            "WHERE owner_id = ? AND recurrence_series_id = ?",
            (horizon.isoformat(), owner_id, series_id),
        )
    if changed:
        conn.commit()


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
    rule = row.get("recurrence_rule") or None
    series_id = uuid.uuid4().hex if rule else None
    start = date.fromisoformat(row["scheduled_date"])
    if rule and rule.get("end") == "date":
        horizon = date.fromisoformat(rule["until"])
    elif rule:
        horizon = _add_years(max(start, date.fromisoformat(lima_today())), 2)
    else:
        horizon = start
    dates = _recurrence_dates(start, rule, horizon) if rule else [start]
    if not dates:
        raise ValidationError("la recurrencia no produce ninguna ocurrencia")
    try:
        first_id = None
        for index, occurrence in enumerate(dates):
            occurrence_row = dict(row)
            occurrence_row["scheduled_date"] = occurrence.isoformat()
            item_id = _insert_item_record(
                conn, occurrence_row, participants, series_id=series_id,
                recurrence_rule=rule, recurrence_index=index if rule else None,
                generated_until=horizon.isoformat() if rule else None,
            )
            if first_id is None:
                first_id = item_id
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return get_item(conn, first_id, row["owner_id"])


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
    horizon = date.fromisoformat(filters["date_to"]) if filters.get("date_to") else None
    _expand_open_series(conn, owner_id, horizon)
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
    scope: str = "occurrence",
) -> dict | None:
    current = conn.execute(
        "SELECT * FROM agenda_items WHERE id = ? AND owner_id = ?", (item_id, owner_id)
    ).fetchone()
    if not current:
        return None
    if scope not in {"occurrence", "series"}:
        raise ValidationError("scope invalido; use occurrence o series")

    targets = [current]
    date_delta = timedelta(0)
    series_rule = None
    shifted_generated_until = None
    if scope == "series" and current["recurrence_series_id"]:
        targets = conn.execute(
            """SELECT * FROM agenda_items
               WHERE owner_id = ? AND recurrence_series_id = ? AND status = 'pending'
               ORDER BY recurrence_index, scheduled_date, created_at""",
            (owner_id, current["recurrence_series_id"]),
        ).fetchall()
        if "scheduled_date" in changes:
            date_delta = (
                date.fromisoformat(changes["scheduled_date"])
                - date.fromisoformat(current["scheduled_date"])
            )
            series_rule = _json_load(current["recurrence_rule"])
            if series_rule.get("until"):
                series_rule["until"] = (
                    date.fromisoformat(series_rule["until"]) + date_delta
                ).isoformat()
            if series_rule.get("frequency") == "weekly" and series_rule.get("weekdays"):
                series_rule["weekdays"] = sorted({
                    (int(day) + date_delta.days) % 7
                    for day in series_rule["weekdays"]
                })
            if current["recurrence_generated_until"]:
                shifted_generated_until = (
                    date.fromisoformat(current["recurrence_generated_until"]) + date_delta
                ).isoformat()

    now = _now()
    try:
        for target in targets:
            target_changes = dict(changes)
            if scope == "series" and "scheduled_date" in target_changes:
                target_changes["scheduled_date"] = (
                    date.fromisoformat(target["scheduled_date"]) + date_delta
                ).isoformat()
                if series_rule:
                    target_changes["recurrence_rule"] = _json_dump(series_rule)
                if shifted_generated_until:
                    target_changes["recurrence_generated_until"] = shifted_generated_until
            if "scheduled_time" in target_changes and "all_day" not in target_changes:
                target_changes["all_day"] = int(target_changes["scheduled_time"] is None)
            effective_all_day = bool(
                target_changes.get("all_day", target["all_day"])
            )
            effective_time = target_changes.get(
                "scheduled_time", target["scheduled_time"]
            )
            if effective_all_day:
                target_changes["scheduled_time"] = None
            elif not effective_time:
                raise ValidationError(
                    "scheduledTime es requerido cuando allDay es false"
                )
            if "intelligence_snapshot" in target_changes:
                target_changes["intelligence_snapshot"] = _json_dump(
                    target_changes["intelligence_snapshot"]
                )
            if (
                target_changes.get("status") == "completed"
                and target["status"] != "completed"
            ):
                target_changes["completed_at"] = now
                target_changes["cancelled_at"] = None
            elif (
                target_changes.get("status") == "cancelled"
                and target["status"] != "cancelled"
            ):
                target_changes["cancelled_at"] = now
                target_changes["completed_at"] = None
            elif target_changes.get("status") == "pending":
                target_changes["completed_at"] = None
                target_changes["cancelled_at"] = None
            target_changes["updated_at"] = now
            target_changes["sequence"] = int(target["sequence"] or 0) + 1
            fields = list(target_changes)
            conn.execute(
                f"UPDATE agenda_items SET {', '.join(f'{key} = ?' for key in fields)} "
                "WHERE id = ? AND owner_id = ?",
                [target_changes[key] for key in fields] + [target["id"], owner_id],
            )
            if participants is not None:
                _replace_participants(conn, target["id"], owner_id, participants)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return get_item(conn, item_id, owner_id)


@with_connection_lock
def cancel_item(
    conn: sqlite3.Connection, item_id: str, owner_id: str, scope: str = "occurrence"
) -> dict | None:
    current = conn.execute(
        "SELECT * FROM agenda_items WHERE id = ? AND owner_id = ?",
        (item_id, owner_id),
    ).fetchone()
    if not current:
        return None
    if scope == "series" and current["recurrence_series_id"]:
        now = _now()
        conn.execute(
            """UPDATE agenda_items SET status = 'cancelled', cancelled_at = ?,
                      completed_at = NULL, updated_at = ?, sequence = sequence + 1
               WHERE owner_id = ? AND recurrence_series_id = ? AND status = 'pending'""",
            (now, now, owner_id, current["recurrence_series_id"]),
        )
        conn.commit()
        return get_item(conn, item_id, owner_id)
    return update_item(conn, item_id, owner_id, {"status": "cancelled"}, None)


@with_connection_lock
def stop_recurrence(
    conn: sqlite3.Connection, item_id: str, owner_id: str
) -> dict | None:
    current = conn.execute(
        "SELECT * FROM agenda_items WHERE id = ? AND owner_id = ?",
        (item_id, owner_id),
    ).fetchone()
    if not current:
        return None
    series_id = current["recurrence_series_id"]
    if not series_id:
        return _public_item(current)
    now = _now()
    conn.execute(
        """UPDATE agenda_items SET status = 'cancelled', cancelled_at = ?,
                  recurrence_rule = NULL, updated_at = ?, sequence = sequence + 1
           WHERE owner_id = ? AND recurrence_series_id = ?
             AND scheduled_date > ? AND status = 'pending'""",
        (now, now, owner_id, series_id, current["scheduled_date"]),
    )
    conn.execute(
        """UPDATE agenda_items SET recurrence_rule = NULL,
                  recurrence_generated_until = NULL, updated_at = ?
           WHERE owner_id = ? AND recurrence_series_id = ?""",
        (now, owner_id, series_id),
    )
    conn.commit()
    return get_item(conn, item_id, owner_id)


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
