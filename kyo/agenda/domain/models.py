"""Validacion y normalizacion del contrato publico de Agenda.

El API habla camelCase; SQLite usa snake_case. Estas funciones mantienen esa
frontera explicita y evitan que valores no reconocidos terminen persistidos.
"""

from __future__ import annotations

import math
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

LIMA = ZoneInfo("America/Lima")

KINDS = {"promised_operation", "follow_up", "meeting"}
STATUSES = {"pending", "completed", "cancelled"}
CONTACT_STATES = {
    "required", "contacted", "no_answer", "rescheduled",
    "promise_confirmed", "will_not_operate",
}
OUTCOMES = {
    "contacted", "no_answer", "rescheduled",
    "promise_confirmed", "will_not_operate",
}
CONTACT_SCOPES = {"client", "bank"}
DIRECTIONS = {"Compra", "Venta", "compra", "venta", "buy", "sell"}

EMAIL_RE = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)
TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?$")


class ValidationError(ValueError):
    """Error de entrada apto para convertirse en HTTP 400."""


def lima_today() -> str:
    return datetime.now(LIMA).date().isoformat()


def clean_text(value, *, field: str, required: bool = False, max_length: int = 4000):
    if value is None:
        if required:
            raise ValidationError(f"{field} es requerido")
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{field} debe ser texto")
    value = value.strip()
    if not value:
        if required:
            raise ValidationError(f"{field} es requerido")
        return None
    if len(value) > max_length:
        raise ValidationError(f"{field} excede {max_length} caracteres")
    return value


def clean_owner(value) -> str:
    return clean_text(value, field="ownerId", required=True, max_length=200)


def clean_cu(value, *, required: bool = False):
    # Exigir texto evita convertir 000123 a 123 accidentalmente en el backend.
    return clean_text(value, field="cu", required=required, max_length=100)


def clean_date(value, *, field: str, required: bool = False):
    text = clean_text(value, field=field, required=required, max_length=10)
    if text is None:
        return None
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError as exc:
        raise ValidationError(f"{field} debe tener formato YYYY-MM-DD") from exc


def clean_datetime(value, *, field: str):
    text = clean_text(value, field=field, max_length=40)
    if text is None:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(f"{field} debe ser una fecha-hora ISO 8601") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=LIMA)
    return parsed.astimezone(ZoneInfo("UTC")).replace(microsecond=0).isoformat()


def clean_time(value, *, field: str = "scheduledTime"):
    text = clean_text(value, field=field, max_length=8)
    if text is None:
        return None
    if not TIME_RE.fullmatch(text):
        raise ValidationError(f"{field} debe tener formato HH:MM")
    return text[:5]


def clean_enum(value, *, field: str, allowed: set[str], required: bool = False):
    text = clean_text(value, field=field, required=required, max_length=80)
    if text is None:
        return None
    if text not in allowed:
        raise ValidationError(f"{field} invalido; use: {', '.join(sorted(allowed))}")
    return text


def clean_bool(value, *, field: str, default=None):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    raise ValidationError(f"{field} debe ser booleano")


def clean_number(value, *, field: str, minimum: float = 0):
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        raise ValidationError(f"{field} debe ser numerico")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} debe ser numerico") from exc
    if not math.isfinite(number) or number < minimum:
        raise ValidationError(f"{field} debe ser finito y mayor o igual a {minimum:g}")
    return number


def clean_email(value, *, field: str = "email"):
    text = clean_text(value, field=field, max_length=320)
    if text is None:
        return None
    if not EMAIL_RE.fullmatch(text):
        raise ValidationError(f"{field} no es un correo valido")
    return text


def _json_object(value, *, field: str):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValidationError(f"{field} debe ser un objeto")
    return value


def normalize_participant(data: dict) -> dict:
    if not isinstance(data, dict):
        raise ValidationError("cada participant debe ser un objeto")
    result = {
        "contact_id": clean_text(data.get("contactId"), field="contactId", max_length=64),
        "scope": clean_enum(data.get("scope"), field="scope", allowed=CONTACT_SCOPES),
        "name": clean_text(data.get("name"), field="participant.name", max_length=240),
        "email": clean_email(data.get("email"), field="participant.email"),
        "role": clean_text(data.get("role"), field="participant.role", max_length=160),
        "team": clean_text(data.get("team"), field="participant.team", max_length=160),
    }
    if not any(result.get(key) for key in ("contact_id", "name", "email", "role", "team")):
        raise ValidationError("participant no puede estar vacio")
    if not result["contact_id"] and not result["scope"]:
        result["scope"] = "client"
    return result


def normalize_item_create(data: dict) -> tuple[dict, list[dict]]:
    if not isinstance(data, dict):
        raise ValidationError("el cuerpo debe ser un objeto JSON")
    owner_id = clean_owner(data.get("ownerId"))
    cu = clean_cu(data.get("cu"), required=True)
    client_name = clean_text(
        data.get("clientName"), field="clientName", required=True, max_length=240
    )
    kind = clean_enum(
        data.get("kind") or "follow_up", field="kind", allowed=KINDS, required=True
    )
    scheduled_date = clean_date(
        data.get("scheduledDate") or lima_today(), field="scheduledDate", required=True
    )
    scheduled_time = clean_time(data.get("scheduledTime"))
    supplied_all_day = clean_bool(data.get("allDay"), field="allDay")
    all_day = supplied_all_day if supplied_all_day is not None else scheduled_time is None
    if all_day:
        scheduled_time = None
    elif scheduled_time is None:
        raise ValidationError("scheduledTime es requerido cuando allDay es false")
    title = clean_text(data.get("title"), field="title", max_length=300)
    if not title:
        verb = "Operacion prometida" if kind == "promised_operation" else "Contactar"
        title = f"{verb}: {client_name}"

    direction = clean_text(data.get("direction"), field="direction", max_length=40)
    if direction and direction not in DIRECTIONS:
        raise ValidationError("direction invalido; use Compra o Venta")

    row = {
        "owner_id": owner_id,
        "owner_name": clean_text(data.get("ownerName"), field="ownerName", max_length=240) or owner_id,
        "cu": cu,
        "client_name": client_name,
        "title": title,
        "kind": kind,
        "scheduled_date": scheduled_date,
        "scheduled_time": scheduled_time,
        "all_day": int(all_day),
        "status": clean_enum(
            data.get("status") or "pending", field="status", allowed=STATUSES, required=True
        ),
        "contact_state": clean_enum(
            data.get("contactState") or "required",
            field="contactState", allowed=CONTACT_STATES, required=True,
        ),
        "channel": clean_text(data.get("channel"), field="channel", max_length=100),
        "product": clean_text(data.get("product"), field="product", max_length=120),
        "direction": direction,
        "currency": clean_text(data.get("currency"), field="currency", max_length=40),
        "volume_usd": clean_number(data.get("volumeUSD"), field="volumeUSD"),
        "notes": clean_text(data.get("notes"), field="notes", max_length=8000),
        "location": clean_text(data.get("location"), field="location", max_length=500),
        "intelligence_snapshot": _json_object(
            data.get("intelligenceSnapshot"), field="intelligenceSnapshot"
        ),
        "recommendation_text": clean_text(
            data.get("recommendationText"), field="recommendationText", max_length=4000
        ),
        "recommendation_rationale": clean_text(
            data.get("recommendationRationale"), field="recommendationRationale", max_length=8000
        ),
        "recommendation_confirmed": int(bool(clean_bool(
            data.get("recommendationConfirmed"), field="recommendationConfirmed", default=False
        ))),
        "organizer_name": clean_text(
            data.get("organizerName"), field="organizerName", max_length=240
        ),
        "organizer_email": clean_email(data.get("organizerEmail"), field="organizerEmail"),
        "reminder_minutes": (
            15 if data.get("reminderMinutes") in (None, "")
            else int(clean_number(data.get("reminderMinutes"), field="reminderMinutes", minimum=0))
        ),
        "graph_provider": clean_text(data.get("graphProvider"), field="graphProvider", max_length=80),
        "graph_event_id": clean_text(data.get("graphEventId"), field="graphEventId", max_length=500),
        "graph_transaction_id": clean_text(
            data.get("graphTransactionId"), field="graphTransactionId", max_length=500
        ),
        "sync_status": clean_text(data.get("syncStatus"), field="syncStatus", max_length=80),
    }
    participants = data.get("participants") or []
    if not isinstance(participants, list):
        raise ValidationError("participants debe ser una lista")
    if len(participants) > 100:
        raise ValidationError("participants admite como maximo 100 registros")
    return row, [normalize_participant(item) for item in participants]


_PATCH_MAP = {
    "ownerName": ("owner_name", lambda v: clean_text(v, field="ownerName", max_length=240)),
    "cu": ("cu", lambda v: clean_cu(v, required=True)),
    "clientName": ("client_name", lambda v: clean_text(v, field="clientName", required=True, max_length=240)),
    "title": ("title", lambda v: clean_text(v, field="title", required=True, max_length=300)),
    "kind": ("kind", lambda v: clean_enum(v, field="kind", allowed=KINDS, required=True)),
    "scheduledDate": ("scheduled_date", lambda v: clean_date(v, field="scheduledDate", required=True)),
    "scheduledTime": ("scheduled_time", lambda v: clean_time(v)),
    "allDay": ("all_day", lambda v: int(clean_bool(v, field="allDay"))),
    "status": ("status", lambda v: clean_enum(v, field="status", allowed=STATUSES, required=True)),
    "contactState": ("contact_state", lambda v: clean_enum(v, field="contactState", allowed=CONTACT_STATES, required=True)),
    "channel": ("channel", lambda v: clean_text(v, field="channel", max_length=100)),
    "product": ("product", lambda v: clean_text(v, field="product", max_length=120)),
    "currency": ("currency", lambda v: clean_text(v, field="currency", max_length=40)),
    "volumeUSD": ("volume_usd", lambda v: clean_number(v, field="volumeUSD")),
    "notes": ("notes", lambda v: clean_text(v, field="notes", max_length=8000)),
    "location": ("location", lambda v: clean_text(v, field="location", max_length=500)),
    "intelligenceSnapshot": ("intelligence_snapshot", lambda v: _json_object(v, field="intelligenceSnapshot")),
    "recommendationText": ("recommendation_text", lambda v: clean_text(v, field="recommendationText", max_length=4000)),
    "recommendationRationale": ("recommendation_rationale", lambda v: clean_text(v, field="recommendationRationale", max_length=8000)),
    "recommendationConfirmed": ("recommendation_confirmed", lambda v: int(clean_bool(v, field="recommendationConfirmed"))),
    "organizerName": ("organizer_name", lambda v: clean_text(v, field="organizerName", max_length=240)),
    "organizerEmail": ("organizer_email", lambda v: clean_email(v, field="organizerEmail")),
    "reminderMinutes": ("reminder_minutes", lambda v: int(clean_number(v, field="reminderMinutes", minimum=0))),
    "graphProvider": ("graph_provider", lambda v: clean_text(v, field="graphProvider", max_length=80)),
    "graphEventId": ("graph_event_id", lambda v: clean_text(v, field="graphEventId", max_length=500)),
    "graphTransactionId": ("graph_transaction_id", lambda v: clean_text(v, field="graphTransactionId", max_length=500)),
    "syncStatus": ("sync_status", lambda v: clean_text(v, field="syncStatus", max_length=80)),
}


def normalize_item_patch(data: dict) -> tuple[str, dict, list[dict] | None]:
    if not isinstance(data, dict):
        raise ValidationError("el cuerpo debe ser un objeto JSON")
    owner_id = clean_owner(data.get("ownerId"))
    changes = {}
    for public, (stored, cleaner) in _PATCH_MAP.items():
        if public in data:
            changes[stored] = cleaner(data[public])
    if "direction" in data:
        direction = clean_text(data.get("direction"), field="direction", max_length=40)
        if direction and direction not in DIRECTIONS:
            raise ValidationError("direction invalido; use Compra o Venta")
        changes["direction"] = direction
    participants = None
    if "participants" in data:
        raw = data.get("participants")
        if not isinstance(raw, list):
            raise ValidationError("participants debe ser una lista")
        if len(raw) > 100:
            raise ValidationError("participants admite como maximo 100 registros")
        participants = [normalize_participant(item) for item in raw]
    # Mantener consistencia all-day/hora aun en parches parciales. El servicio
    # completa la validacion que depende del estado actualmente persistido.
    return owner_id, changes, participants


def normalize_interaction(data: dict) -> tuple[str, dict, dict]:
    if not isinstance(data, dict):
        raise ValidationError("el cuerpo debe ser un objeto JSON")
    owner_id = clean_owner(data.get("ownerId"))
    outcome = clean_enum(data.get("outcome"), field="outcome", allowed=OUTCOMES, required=True)
    interaction = {
        "outcome": outcome,
        "channel": clean_text(data.get("channel"), field="channel", max_length=100),
        "notes": clean_text(data.get("notes"), field="notes", max_length=8000),
        "occurred_at": clean_datetime(data.get("occurredAt"), field="occurredAt"),
        "contact_id": clean_text(data.get("contactId"), field="contactId", max_length=64),
        "contact_name": clean_text(data.get("contactName"), field="contactName", max_length=240),
        "actor_name": clean_text(data.get("actorName"), field="actorName", max_length=240),
    }
    item_changes = {
        "contact_state": outcome,
        "status": "completed" if outcome in {
            "contacted", "promise_confirmed", "will_not_operate"
        } else "pending",
    }
    if outcome == "rescheduled":
        item_changes["scheduled_date"] = clean_date(
            data.get("scheduledDate"), field="scheduledDate", required=True
        )
        scheduled_time = clean_time(data.get("scheduledTime"))
        item_changes["scheduled_time"] = scheduled_time
        item_changes["all_day"] = int(scheduled_time is None)
    return owner_id, interaction, item_changes


def normalize_contact_create(data: dict) -> dict:
    if not isinstance(data, dict):
        raise ValidationError("el cuerpo debe ser un objeto JSON")
    row = {
        "owner_id": clean_owner(data.get("ownerId")),
        "scope": clean_enum(data.get("scope"), field="scope", allowed=CONTACT_SCOPES, required=True),
        "cu": clean_cu(data.get("cu")),
        "name": clean_text(data.get("name"), field="name", max_length=240),
        "email": clean_email(data.get("email")),
        "role": clean_text(data.get("role"), field="role", max_length=160),
        "team": clean_text(data.get("team"), field="team", max_length=160),
    }
    if not any(row.get(key) for key in ("cu", "name", "email", "role", "team")):
        raise ValidationError("el contacto no puede estar completamente vacio")
    return row


def normalize_contact_patch(data: dict) -> tuple[str, dict]:
    if not isinstance(data, dict):
        raise ValidationError("el cuerpo debe ser un objeto JSON")
    owner_id = clean_owner(data.get("ownerId"))
    cleaners = {
        "scope": lambda v: clean_enum(v, field="scope", allowed=CONTACT_SCOPES, required=True),
        "cu": lambda v: clean_cu(v),
        "name": lambda v: clean_text(v, field="name", max_length=240),
        "email": lambda v: clean_email(v),
        "role": lambda v: clean_text(v, field="role", max_length=160),
        "team": lambda v: clean_text(v, field="team", max_length=160),
    }
    changes = {key: cleaner(data[key]) for key, cleaner in cleaners.items() if key in data}
    return owner_id, changes
