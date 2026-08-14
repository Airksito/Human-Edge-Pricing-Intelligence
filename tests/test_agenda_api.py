"""Contrato, persistencia e interoperabilidad ICS de Agenda."""

from __future__ import annotations

import re
import tempfile
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kyo.agenda.domain.models import lima_today
from kyo.bootstrap import app
from kyo.shared.infrastructure import database


@pytest.fixture()
def agenda(tmp_path):
    path = tmp_path / "agenda.db"
    database.connect(path)
    yield TestClient(app), path
    database.close()


def _payload(**changes):
    body = {
        "ownerId": "trader-001",
        "ownerName": "Ana Pérez",
        "cu": "0000000123",
        "clientName": "Compañía Ñandú",
        "title": "Contactar a Compañía Ñandú",
        "kind": "promised_operation",
        "scheduledDate": "2026-08-18",
        "scheduledTime": "09:30",
        "channel": "Teams",
        "product": "Spot",
        "direction": "Compra",
        "currency": "USD/PEN",
        "volumeUSD": 250000,
        "notes": "Confirmar monto, documentos; y precio.",
        "location": "Microsoft Teams",
        "intelligenceSnapshot": {
            "operationProbability": 0.72,
            "pricing": {
                "conservative": 12.2,
                "recommended": 14.4,
                "aggressive": 17.1,
                "recommendedProbability": 0.81,
            },
            "activity": {
                "spreadMin": {"bps": 9.1},
                "spreadAvg": {"bps": 13.4},
                "spreadMax": {"bps": 21.5},
                "spreadMin3m": {"bps": 10.2},
                "spreadAvg3m": {"bps": 14.1},
                "spreadMax3m": {"bps": 18.7},
            },
        },
        "organizerName": "Ana Pérez",
        "organizerEmail": "ana@banco.example",
        "participants": [
            {"scope": "client", "name": "José Cliente", "email": "jose@cliente.example", "role": "Tesorero"},
            {"scope": "bank", "name": "María Banco", "email": "maria@banco.example", "team": "Mesa FX"},
            {"scope": "client", "name": "Sin correo", "role": "Gerente"},
        ],
    }
    body.update(changes)
    return body


def _create(client, **changes):
    response = client.post("/api/agenda/items", json=_payload(**changes))
    assert response.status_code == 201, response.text
    return response.json()["item"]


def _unfold_ics(content: bytes) -> str:
    return content.decode("utf-8").replace("\r\n ", "")


def test_create_defaults_multiple_per_cu_and_owner_scoping(agenda):
    client, _ = agenda
    first = _create(client)
    second = _create(
        client,
        title=None,
        kind="follow_up",
        scheduledDate=None,
        scheduledTime=None,
        participants=[],
    )

    assert first["cu"] == "0000000123"
    assert first["allDay"] is False
    assert second["allDay"] is True
    assert second["scheduledTime"] is None
    assert second["scheduledDate"] == lima_today()
    assert second["contactState"] == "required"
    assert second["status"] == "pending"
    assert second["title"] == "Contactar: Compañía Ñandú"
    assert first["id"] != second["id"]
    own = client.get("/api/agenda/items", params={"ownerId": "trader-001"})
    assert own.status_code == 200
    assert {item["id"] for item in own.json()["items"]} == {first["id"], second["id"]}
    assert client.get(
        f"/api/agenda/items/{first['id']}", params={"ownerId": "otro"}
    ).status_code == 404
    assert client.patch(
        f"/api/agenda/items/{first['id']}", json={"ownerId": "otro", "notes": "hack"}
    ).status_code == 404
    assert client.delete(
        f"/api/agenda/items/{first['id']}", params={"ownerId": "otro"}
    ).status_code == 404


def test_list_filters_order_and_counts(agenda):
    client, _ = agenda
    today = date.fromisoformat(lima_today())
    old = _create(client, scheduledDate=(today - timedelta(days=2)).isoformat(), scheduledTime=None)
    current = _create(client, scheduledDate=today.isoformat(), scheduledTime=None)
    future = _create(client, scheduledDate=(today + timedelta(days=2)).isoformat(), scheduledTime=None)
    completed = _create(
        client, scheduledDate=(today - timedelta(days=5)).isoformat(), scheduledTime=None,
        status="completed",
    )

    listing = client.get("/api/agenda/items", params={"ownerId": "trader-001"}).json()
    assert [item["id"] for item in listing["items"]] == [old["id"], current["id"], future["id"]]
    including = client.get(
        "/api/agenda/items", params={"ownerId": "trader-001", "includeCompleted": "true"}
    ).json()["items"]
    assert [item["id"] for item in including][-1] == completed["id"]
    filtered = client.get(
        "/api/agenda/items",
        params={
            "ownerId": "trader-001", "dateFrom": today.isoformat(),
            "dateTo": (today + timedelta(days=3)).isoformat(), "status": "pending",
        },
    ).json()["items"]
    assert [item["id"] for item in filtered] == [current["id"], future["id"]]
    counts = client.get("/api/agenda/counts", params={"ownerId": "trader-001"}).json()["counts"]
    assert counts == {
        "overdue": 1, "today": 1, "upcoming": 1, "pending": 3,
        "completed": 1, "cancelled": 0, "total": 4,
    }


def test_patch_cancel_and_interaction_timeline_are_atomic(agenda):
    client, _ = agenda
    item = _create(client)
    rescheduled = client.post(
        f"/api/agenda/items/{item['id']}/interactions",
        json={
            "ownerId": "trader-001", "outcome": "rescheduled", "notes": "Pidió moverlo",
            "scheduledDate": "2026-08-20", "scheduledTime": "11:15",
        },
    )
    assert rescheduled.status_code == 201, rescheduled.text
    body = rescheduled.json()
    assert body["item"]["scheduledDate"] == "2026-08-20"
    assert body["item"]["scheduledTime"] == "11:15"
    assert body["item"]["contactState"] == "rescheduled"
    assert body["item"]["status"] == "pending"
    assert body["item"]["latestContact"]["id"] == body["interaction"]["id"]

    # La validación ocurre antes del INSERT; no puede quedar media operación.
    invalid = client.post(
        f"/api/agenda/items/{item['id']}/interactions",
        json={"ownerId": "trader-001", "outcome": "rescheduled"},
    )
    assert invalid.status_code == 400
    detail = client.get(
        f"/api/agenda/items/{item['id']}", params={"ownerId": "trader-001"}
    ).json()["item"]
    assert len(detail["interactions"]) == 1

    contacted = client.post(
        f"/api/agenda/items/{item['id']}/interactions",
        json={"ownerId": "trader-001", "outcome": "contacted", "channel": "phone"},
    ).json()["item"]
    assert contacted["status"] == "completed"
    assert contacted["contactState"] == "contacted"
    cancelled = client.delete(
        f"/api/agenda/items/{item['id']}", params={"ownerId": "trader-001"}
    ).json()["item"]
    assert cancelled["status"] == "cancelled"
    assert cancelled["interactions"]  # cancelación no borra el historial


def test_weekly_recurrence_specific_days_and_stop_series(agenda):
    client, _ = agenda
    created = _create(
        client,
        scheduledDate="2026-08-17",  # lunes
        scheduledTime=None,
        recurrence={
            "frequency": "weekly", "interval": 1, "weekdays": [0, 2],
            "end": "date", "until": "2026-08-26",
        },
    )
    assert created["seriesId"]
    assert created["recurrence"] == {
        "frequency": "weekly", "interval": 1, "weekdays": [0, 2],
        "end": "date", "until": "2026-08-26",
    }
    rows = client.get(
        "/api/agenda/items",
        params={
            "ownerId": "trader-001", "dateFrom": "2026-08-17",
            "dateTo": "2026-08-26",
        },
    ).json()["items"]
    series = [row for row in rows if row["seriesId"] == created["seriesId"]]
    assert [row["scheduledDate"] for row in series] == [
        "2026-08-17", "2026-08-19", "2026-08-24", "2026-08-26",
    ]

    stopped = client.delete(
        f"/api/agenda/items/{created['id']}/recurrence",
        params={"ownerId": "trader-001"},
    )
    assert stopped.status_code == 200, stopped.text
    assert stopped.json()["item"]["recurrence"] is None
    after = client.get(
        "/api/agenda/items",
        params={
            "ownerId": "trader-001", "dateFrom": "2026-08-17",
            "dateTo": "2026-08-26", "includeCompleted": "true",
        },
    ).json()["items"]
    by_date = {row["scheduledDate"]: row for row in after if row["seriesId"] == created["seriesId"]}
    assert by_date["2026-08-17"]["status"] == "pending"
    assert all(by_date[day]["status"] == "cancelled" for day in ["2026-08-19", "2026-08-24", "2026-08-26"])


def test_recurring_items_can_edit_one_occurrence_or_the_whole_series(agenda):
    client, _ = agenda
    created = _create(
        client,
        scheduledDate="2026-08-17",
        scheduledTime="09:30",
        recurrence={
            "frequency": "weekly", "interval": 1, "weekdays": [0, 2],
            "end": "date", "until": "2026-08-26",
        },
    )
    rows = client.get(
        "/api/agenda/items",
        params={"ownerId": "trader-001", "dateFrom": "2026-08-17", "dateTo": "2026-08-26"},
    ).json()["items"]
    series = [row for row in rows if row["seriesId"] == created["seriesId"]]

    one = client.patch(
        f"/api/agenda/items/{series[1]['id']}",
        json={"ownerId": "trader-001", "scope": "occurrence", "title": "Solo miércoles"},
    )
    assert one.status_code == 200, one.text
    unchanged = client.get(
        f"/api/agenda/items/{series[0]['id']}", params={"ownerId": "trader-001"}
    ).json()["item"]
    assert unchanged["title"] != "Solo miércoles"

    all_rows = client.patch(
        f"/api/agenda/items/{series[0]['id']}",
        json={
            "ownerId": "trader-001", "scope": "series",
            "title": "Seguimiento de serie", "scheduledDate": "2026-08-18",
            "scheduledTime": "10:15", "allDay": False,
        },
    )
    assert all_rows.status_code == 200, all_rows.text
    shifted = client.get(
        "/api/agenda/items",
        params={"ownerId": "trader-001", "dateFrom": "2026-08-18", "dateTo": "2026-08-27"},
    ).json()["items"]
    shifted = [row for row in shifted if row["seriesId"] == created["seriesId"]]
    assert [row["scheduledDate"] for row in shifted] == [
        "2026-08-18", "2026-08-20", "2026-08-25", "2026-08-27",
    ]
    assert all(row["title"] == "Seguimiento de serie" for row in shifted)
    assert all(row["scheduledTime"] == "10:15" for row in shifted)
    assert all(row["recurrence"]["weekdays"] == [1, 3] for row in shifted)
    assert all(row["recurrence"]["until"] == "2026-08-27" for row in shifted)

    invalid = client.patch(
        f"/api/agenda/items/{created['id']}",
        json={"ownerId": "trader-001", "scope": "future", "title": "No válido"},
    )
    assert invalid.status_code == 400


def test_monthly_recurrence_clamps_month_end_and_series_cancel(agenda):
    client, _ = agenda
    created = _create(
        client,
        scheduledDate="2026-01-31",
        scheduledTime=None,
        recurrence={
            "frequency": "monthly", "interval": 1,
            "end": "date", "until": "2026-04-30",
        },
    )
    rows = client.get(
        "/api/agenda/items",
        params={"ownerId": "trader-001", "dateFrom": "2026-01-01", "dateTo": "2026-04-30"},
    ).json()["items"]
    series = [row for row in rows if row["seriesId"] == created["seriesId"]]
    assert [row["scheduledDate"] for row in series] == [
        "2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30",
    ]
    cancelled = client.delete(
        f"/api/agenda/items/{created['id']}",
        params={"ownerId": "trader-001", "scope": "series"},
    )
    assert cancelled.status_code == 200
    assert client.get(
        "/api/agenda/items",
        params={"ownerId": "trader-001", "dateFrom": "2026-01-01", "dateTo": "2026-04-30"},
    ).json()["items"] == []


def test_recurrence_validation(agenda):
    client, _ = agenda
    invalid_rules = [
        {"frequency": "weekly", "weekdays": [], "end": "date", "until": "2026-08-01"},
        {"frequency": "hourly", "end": "never"},
        {"frequency": "monthly", "interval": 0, "end": "never"},
        {"frequency": "weekly", "weekdays": [7], "end": "never"},
    ]
    for rule in invalid_rules:
        response = client.post("/api/agenda/items", json=_payload(recurrence=rule))
        assert response.status_code == 400, (rule, response.text)


def test_contacts_crud_scope_and_snapshots_survive_delete(agenda):
    client, _ = agenda
    empty = client.post("/api/agenda/contacts", json={"ownerId": "trader-001", "scope": "client"})
    assert empty.status_code == 400
    created = client.post("/api/agenda/contacts", json={
        "ownerId": "trader-001", "scope": "client", "cu": "0000000123",
        "name": "José", "email": "jose@example.com", "role": "Tesorero",
    })
    assert created.status_code == 201, created.text
    contact = created.json()["contact"]
    bank = client.post("/api/agenda/contacts", json={
        "ownerId": "trader-001", "scope": "bank", "name": "Mesa FX", "team": "FX",
    }).json()["contact"]
    client.post("/api/agenda/contacts", json={
        "ownerId": "otro", "scope": "client", "cu": "0000000123", "name": "Ajeno",
    })
    scoped = client.get(
        "/api/agenda/contacts", params={"ownerId": "trader-001", "cu": "0000000123"}
    ).json()["contacts"]
    assert {entry["id"] for entry in scoped} == {contact["id"], bank["id"]}
    patched = client.patch(f"/api/agenda/contacts/{contact['id']}", json={
        "ownerId": "trader-001", "role": "CFO",
    }).json()["contact"]
    assert patched["role"] == "CFO"
    assert client.delete(
        f"/api/agenda/contacts/{contact['id']}", params={"ownerId": "otro"}
    ).status_code == 404

    # Enviar solo contactId es suficiente: el backend materializa el snapshot.
    item = _create(client, participants=[{"contactId": contact["id"]}])
    assert item["participants"][0]["role"] == "CFO"
    interaction = client.post(
        f"/api/agenda/items/{item['id']}/interactions",
        json={
            "ownerId": "trader-001", "outcome": "no_answer",
            "contactId": contact["id"], "notes": "Buzón de voz",
        },
    ).json()["interaction"]
    assert interaction["contactName"] == "José"
    assert interaction["actorName"] == "Ana Pérez"
    assert client.delete(
        f"/api/agenda/contacts/{contact['id']}", params={"ownerId": "trader-001"}
    ).status_code == 200
    saved = client.get(
        f"/api/agenda/items/{item['id']}", params={"ownerId": "trader-001"}
    ).json()["item"]
    assert saved["participants"][0]["name"] == "José"
    assert saved["participants"][0]["contactId"] is None
    assert saved["interactions"][0]["contactName"] == "José"


def test_validation_preserves_cu_as_text_and_rejects_invalid_values(agenda):
    client, _ = agenda
    cases = [
        ({**_payload(), "ownerId": ""}, "ownerId"),
        ({**_payload(), "cu": 123}, "cu"),
        ({**_payload(), "scheduledDate": "18/08/2026"}, "scheduledDate"),
        ({**_payload(), "scheduledTime": "25:10"}, "scheduledTime"),
        ({**_payload(), "status": "active"}, "status"),
        ({**_payload(), "volumeUSD": "Infinity"}, "volumeUSD"),
        ({**_payload(), "participants": [{}]}, "participant"),
    ]
    for payload, expected in cases:
        response = client.post("/api/agenda/items", json=payload)
        assert response.status_code == 400, response.text
        assert expected.lower() in response.text.lower()
    assert client.get("/api/agenda/items").status_code == 422
    assert client.get(
        "/api/agenda/items",
        params={"ownerId": "trader-001", "dateFrom": "2026-09-01", "dateTo": "2026-08-01"},
    ).status_code == 400


@pytest.mark.parametrize(
    ("raw_direction", "expected"),
    [
        ("COMPRA", "Compra"),
        (" Compra ", "Compra"),
        ("BUY", "Compra"),
        ("C", "Compra"),
        ("VENTA", "Venta"),
        ("SELL", "Venta"),
        ("V", "Venta"),
    ],
)
def test_agenda_normalizes_historical_direction_variants(
    agenda, raw_direction, expected
):
    client, _ = agenda
    created = _create(client, direction=raw_direction)
    assert created["direction"] == expected
    patched = client.patch(
        f"/api/agenda/items/{created['id']}",
        json={"ownerId": "trader-001", "direction": raw_direction},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["item"]["direction"] == expected


def test_ics_individual_rfc5545_timezone_attendees_spreads_and_stable_uid(agenda):
    client, _ = agenda
    item = _create(client)
    response = client.post("/api/agenda/export-ics", json={
        "ownerId": "trader-001", "itemIds": [item["id"]],
    })
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/calendar")
    assert response.headers["x-humanedge-calendar-mode"] == "snapshot"
    assert response.content.endswith(b"\r\n")
    assert not re.search(rb"(?<!\r)\n", response.content)
    assert all(len(line) <= 75 for line in response.content.split(b"\r\n"))
    text = _unfold_ics(response.content)
    assert "METHOD:REQUEST\r\n" in text
    assert "DTSTART:20260818T143000Z" in text  # 09:30 America/Lima => 14:30 UTC
    assert f"UID:{item['icsUid']}" in text
    assert text.count("ATTENDEE;") == 2
    assert "mailto:jose@cliente.example" in text
    assert "mailto:maria@banco.example" in text
    assert "Spread recomendado: 14.4 bps" in text
    assert "Spread historico / 3M:" in text
    assert "13.4 bps" in text and "14.1 bps" in text
    assert "Probabilidad de operacion: 72%" in text
    assert "Probabilidad de aceptacion: 81%" in text
    assert "X-HUMANEDGE-EXPORT-MODE:SNAPSHOT" in text
    assert "BEGIN:VALARM" in text
    again = client.post("/api/agenda/export-ics", json={
        "ownerId": "trader-001", "itemIds": [item["id"]],
    })
    assert f"UID:{item['icsUid']}" in _unfold_ics(again.content)


def test_ics_all_day_publish_multiple_unicode_folding_and_injection_safety(agenda):
    client, _ = agenda
    long_title = "Reunión estratégica Ñandú " + "áéíóú planificación " * 8 + "\r\nX-EVIL:1, dos; tres\\"
    first = _create(
        client, title=long_title, scheduledDate="2026-08-21", scheduledTime=None,
        participants=[], organizerEmail=None,
    )
    second = _create(
        client, title="Segundo evento", scheduledDate="2026-08-22", scheduledTime=None,
        participants=[], organizerEmail=None,
    )
    response = client.post("/api/agenda/export-ics", json={
        "ownerId": "trader-001", "itemIds": [first["id"], second["id"]],
    })
    assert response.status_code == 200
    assert all(len(line) <= 75 for line in response.content.split(b"\r\n"))
    text = _unfold_ics(response.content)
    assert "METHOD:PUBLISH\r\n" in text
    assert text.count("BEGIN:VEVENT") == 2
    assert "DTSTART;VALUE=DATE:20260821" in text
    assert "DTEND;VALUE=DATE:20260822" in text
    assert "Reunión estratégica Ñandú" in text
    assert "\\nX-EVIL:1\\, dos\\; tres\\\\" in text
    assert "\r\nX-EVIL:1" not in text


def test_ics_parameter_injection_is_sanitized_and_zero_minute_alarm_is_preserved(agenda):
    client, _ = agenda
    item = _create(
        client,
        reminderMinutes=0,
        organizerName='Ana";ROLE=CHAIR;X-ORG="yes\r\nX-EVIL:1',
        participants=[{
            "scope": "client",
            "name": 'Jose";ROLE=CHAIR;X-ATTENDEE="yes:evil',
            "email": "jose@cliente.example",
        }],
    )
    response = client.post("/api/agenda/export-ics", json={
        "ownerId": "trader-001", "itemIds": [item["id"]],
    })
    assert response.status_code == 200
    text = _unfold_ics(response.content)
    organizer = next(line for line in text.split("\r\n") if line.startswith("ORGANIZER;"))
    attendee = next(line for line in text.split("\r\n") if line.startswith("ATTENDEE;"))
    assert ';ROLE=CHAIR' not in organizer
    assert ';X-ORG=' not in organizer
    assert "\r\nX-EVIL" not in organizer
    assert organizer.endswith(":mailto:ana@banco.example")
    assert ';ROLE=CHAIR' not in attendee
    assert ';X-ATTENDEE=' not in attendee
    assert attendee.endswith(":mailto:jose@cliente.example")
    assert "TRIGGER:PT0M\r\n" in text


def test_agenda_rejects_email_syntax_delimiters(agenda):
    client, _ = agenda
    for value in ('ana";ROLE=CHAIR@example.com', "ana:evil@example.com"):
        response = client.post(
            "/api/agenda/items", json=_payload(organizerEmail=value)
        )
        assert response.status_code == 400
    response = client.post("/api/agenda/items", json=_payload(participants=[{
        "name": "Jose", "email": "jose;ROLE=CHAIR@example.com",
    }]))
    assert response.status_code == 400


def test_ics_rejects_missing_or_foreign_ids(agenda):
    client, _ = agenda
    item = _create(client)
    assert client.post("/api/agenda/export-ics", json={
        "ownerId": "trader-001", "itemIds": [],
    }).status_code == 400
    assert client.post("/api/agenda/export-ics", json={
        "ownerId": "otro", "itemIds": [item["id"]],
    }).status_code == 404
    assert client.post("/api/agenda/export-ics", json={
        "ownerId": "trader-001", "itemIds": [item["id"], "missing"],
    }).status_code == 404


def test_persistence_survives_reconnect(agenda):
    client, path = agenda
    item = _create(client)
    uid = item["icsUid"]
    database.close()
    database.connect(path)
    restored = TestClient(app).get(
        f"/api/agenda/items/{item['id']}", params={"ownerId": "trader-001"}
    )
    assert restored.status_code == 200
    assert restored.json()["item"]["icsUid"] == uid
