"""Generador RFC 5545 para exportar snapshots de Agenda.

No sincroniza con Microsoft Graph: el archivo resultante es una instantanea
importable en Outlook/Teams. Los campos ``graph*`` quedan reservados para una
integracion posterior y no se anuncian como enlace de Teams.
"""

from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

LIMA = ZoneInfo("America/Lima")
VALID_EMAIL = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)


def _strip_controls(value) -> str:
    text = str(value or "")
    return "".join(char for char in text if char in "\n\t" or ord(char) >= 32)


def _escape_text(value) -> str:
    text = _strip_controls(value).replace("\r\n", "\n").replace("\r", "\n")
    return (
        text.replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace(";", "\\;")
        .replace(",", "\\,")
    )


def _param(value) -> str:
    # RFC 5545 does not define backslash escaping for DQUOTE inside parameter
    # values. Replace syntax delimiters with full-width visual equivalents so
    # user text cannot close the quoted parameter or inject a new one/property.
    text = _strip_controls(value).replace("\n", " ").replace("\t", " ").strip()
    return (
        text.replace("\\", "/")
        .replace('"', "'")
        .replace(";", "；")
        .replace(":", "：")
        .replace(",", "，")
    )


def _fold(line: str) -> list[str]:
    """Fold one content line at 75 UTF-8 octets without splitting a codepoint."""
    output: list[str] = []
    remaining = line
    first = True
    while remaining:
        limit = 75 if first else 74  # continuation's leading space is one octet
        used = 0
        cut = 0
        for index, char in enumerate(remaining):
            size = len(char.encode("utf-8"))
            if used + size > limit:
                break
            used += size
            cut = index + 1
        if cut == 0:  # UTF-8 max codepoint is four bytes; defensive only.
            cut = 1
        chunk, remaining = remaining[:cut], remaining[cut:]
        output.append(chunk if first else " " + chunk)
        first = False
    return output or [""]


def _add(lines: list[str], name: str, value) -> None:
    if value is None or value == "":
        return
    lines.extend(_fold(f"{name}:{value}"))


def _number(value):
    if isinstance(value, dict):
        for key in ("spread", "bps", "value"):
            if key in value:
                return _number(value[key])
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _bps(value) -> str:
    number = _number(value)
    return "No disponible" if number is None else f"{number:.1f} bps"


def _first(mapping: dict, *paths):
    for path in paths:
        value = mapping
        for key in path.split("."):
            if not isinstance(value, dict) or key not in value:
                value = None
                break
            value = value[key]
        if value not in (None, ""):
            return value
    return None


def _format_probability(value) -> str:
    number = _number(value)
    if number is None:
        return "No disponible"
    if 0 <= number <= 1:
        number *= 100
    return f"{number:.0f}%"


def _history_line(snapshot: dict) -> str:
    activity = _first(snapshot, "historicalSpread", "spreadHistory", "activity") or {}
    if not isinstance(activity, dict):
        activity = {}
    values = {
        "min": _first(activity, "min", "spreadMin", "historical.min", "historical.minimum"),
        "avg": _first(activity, "avg", "average", "spreadAvg", "historical.avg", "historical.average"),
        "max": _first(activity, "max", "spreadMax", "historical.max", "historical.maximum"),
        "min3": _first(activity, "min3m", "spreadMin3m", "threeMonth.min", "last3m.min"),
        "avg3": _first(activity, "avg3m", "spreadAvg3m", "threeMonth.avg", "threeMonth.average", "last3m.avg"),
        "max3": _first(activity, "max3m", "spreadMax3m", "threeMonth.max", "last3m.max"),
    }
    historical = f"min {_bps(values['min'])} / prom {_bps(values['avg'])} / max {_bps(values['max'])}"
    recent = f"min {_bps(values['min3'])} / prom {_bps(values['avg3'])} / max {_bps(values['max3'])}"
    return f"Historico: {historical}; 3M: {recent}"


def _description(item: dict) -> str:
    snapshot = item.get("intelligenceSnapshot") or {}
    pricing = _first(snapshot, "pricing", "pricingResult", "cotizador") or {}
    if not isinstance(pricing, dict):
        pricing = {}
    recommended = _first(
        pricing, "recommended", "recommendedSpread", "scenarios.recommended"
    )
    if recommended is None:
        recommended = _first(snapshot, "recommendedSpread", "spreadRecommended")
    operation_probability = _first(
        snapshot, "operationProbability", "probability", "calendarProbability"
    )
    acceptance_probability = _first(
        pricing, "recommendedProbability", "acceptanceProbability", "probability"
    )
    lines = [
        "Human Edge - Agenda comercial (snapshot importable)",
        f"Cliente: {item.get('clientName') or 'No disponible'}",
        f"CU: {item.get('cu') or 'No disponible'}",
        f"Tipo: {item.get('kind') or 'No disponible'}",
        f"Producto: {item.get('product') or 'No disponible'}",
        f"Direccion: {item.get('direction') or 'No disponible'}",
        f"Moneda: {item.get('currency') or 'No disponible'}",
        f"Volumen USD: {item.get('volumeUSD') if item.get('volumeUSD') is not None else 'No disponible'}",
        f"Probabilidad de operacion: {_format_probability(operation_probability)}",
        f"Probabilidad de aceptacion: {_format_probability(acceptance_probability)}",
        f"Spread minimo cobrable (Piso): {_bps(_first(pricing, 'minimumChargeable', 'conservative', 'scenarios.conservative'))}",
        f"Spread recomendado: {_bps(recommended)}",
        f"Spread maximo cobrable (Techo): {_bps(_first(pricing, 'maximumChargeable', 'aggressive', 'scenarios.aggressive'))}",
        f"Spread historico / 3M: {_history_line(snapshot)}",
        f"Canal: {item.get('channel') or 'No disponible'}",
        f"Estado de contacto: {item.get('contactState') or 'required'}",
        f"Notas: {item.get('notes') or 'Sin notas'}",
        "Exportacion: snapshot; los cambios posteriores en Human Edge no actualizan este evento automaticamente.",
    ]
    return "\n".join(lines)


def _valid_attendees(item: dict) -> list[dict]:
    attendees = []
    seen = set()
    for participant in item.get("participants") or []:
        email = str(participant.get("email") or "").strip()
        if not VALID_EMAIL.fullmatch(email) or email.casefold() in seen:
            continue
        seen.add(email.casefold())
        attendees.append(participant)
    return attendees


def _event_lines(item: dict, stamp: str) -> list[str]:
    lines = ["BEGIN:VEVENT"]
    _add(lines, "UID", _escape_text(item["icsUid"]))
    _add(lines, "DTSTAMP", stamp)
    scheduled_date = date.fromisoformat(item["scheduledDate"])
    if item.get("allDay") or not item.get("scheduledTime"):
        _add(lines, "DTSTART;VALUE=DATE", scheduled_date.strftime("%Y%m%d"))
        _add(lines, "DTEND;VALUE=DATE", (scheduled_date + timedelta(days=1)).strftime("%Y%m%d"))
    else:
        time_parts = [int(part) for part in str(item["scheduledTime"]).split(":")[:2]]
        local = datetime(
            scheduled_date.year, scheduled_date.month, scheduled_date.day,
            time_parts[0], time_parts[1], tzinfo=LIMA,
        )
        start = local.astimezone(timezone.utc)
        end = start + timedelta(minutes=30)
        _add(lines, "DTSTART", start.strftime("%Y%m%dT%H%M%SZ"))
        _add(lines, "DTEND", end.strftime("%Y%m%dT%H%M%SZ"))
    recurrence = item.get("recurrence") or {}
    frequency = str(recurrence.get("frequency") or "").upper()
    if frequency in {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}:
        parts = [f"FREQ={frequency}", f"INTERVAL={max(1, int(recurrence.get('interval') or 1))}"]
        if frequency == "WEEKLY" and recurrence.get("weekdays"):
            day_names = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
            parts.append("BYDAY=" + ",".join(day_names[int(day)] for day in recurrence["weekdays"]))
        if recurrence.get("end") == "date" and recurrence.get("until"):
            until = date.fromisoformat(recurrence["until"])
            if item.get("allDay") or not item.get("scheduledTime"):
                parts.append("UNTIL=" + until.strftime("%Y%m%d"))
            else:
                end_local = datetime(until.year, until.month, until.day, 23, 59, 59, tzinfo=LIMA)
                parts.append("UNTIL=" + end_local.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
        _add(lines, "RRULE", ";".join(parts))
    _add(lines, "SUMMARY", _escape_text(item.get("title") or item.get("clientName") or "Agenda comercial"))
    _add(lines, "DESCRIPTION", _escape_text(_description(item)))
    _add(lines, "LOCATION", _escape_text(item.get("location") or item.get("channel") or ""))
    categories = [item.get("kind"), item.get("contactState"), item.get("product")]
    _add(lines, "CATEGORIES", ",".join(_escape_text(value) for value in categories if value))
    _add(lines, "CLASS", "PRIVATE")
    _add(lines, "TRANSP", "OPAQUE")
    status = "CANCELLED" if item.get("status") == "cancelled" else (
        "CONFIRMED" if item.get("status") == "completed" else "TENTATIVE"
    )
    _add(lines, "STATUS", status)
    _add(lines, "SEQUENCE", int(item.get("sequence") or 0))
    _add(lines, "X-HUMANEDGE-EXPORT-MODE", "SNAPSHOT")
    organizer_email = str(item.get("organizerEmail") or "").strip()
    if VALID_EMAIL.fullmatch(organizer_email):
        organizer_name = _param(item.get("organizerName") or item.get("ownerName") or organizer_email)
        _add(lines, f'ORGANIZER;CN="{organizer_name}"', f"mailto:{organizer_email}")
    for participant in _valid_attendees(item):
        name = _param(participant.get("name") or participant["email"])
        _add(
            lines,
            f'ATTENDEE;CN="{name}";ROLE=REQ-PARTICIPANT;PARTSTAT=NEEDS-ACTION;RSVP=TRUE',
            f"mailto:{participant['email']}",
        )
    raw_reminder = item.get("reminderMinutes")
    reminder = max(0, int(15 if raw_reminder is None else raw_reminder))
    lines.append("BEGIN:VALARM")
    _add(lines, "ACTION", "DISPLAY")
    _add(lines, "DESCRIPTION", _escape_text(f"Recordatorio: {item.get('title') or 'Agenda comercial'}"))
    _add(lines, "TRIGGER", "-P1D" if item.get("allDay") else ("PT0M" if reminder == 0 else f"-PT{reminder}M"))
    lines.append("END:VALARM")
    lines.append("END:VEVENT")
    return lines


def build_calendar(items: list[dict]) -> bytes:
    """Return one RFC 5545 VCALENDAR containing one or more VEVENTs."""
    has_attendees = any(_valid_attendees(item) for item in items)
    method = "REQUEST" if has_attendees else "PUBLISH"
    lines = [
        "BEGIN:VCALENDAR",
        "PRODID:-//Human Edge//Agenda Comercial//ES",
        "VERSION:2.0",
        "CALSCALE:GREGORIAN",
        f"METHOD:{method}",
        "X-WR-CALNAME:Human Edge - Agenda comercial",
        "X-HUMANEDGE-EXPORT-MODE:SNAPSHOT",
    ]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for item in items:
        lines.extend(_event_lines(item, stamp))
    lines.append("END:VCALENDAR")
    # RFC 5545 requires CRLF and a final line break.
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")
