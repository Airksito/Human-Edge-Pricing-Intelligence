"""Checklist de seguimiento diario del Calendario.

El trader marca a quién ya contactó y a quién ya cotizó ESE día. Dos reglas
sostienen la vista y se fijan aquí: marcar una casilla no puede borrar la otra,
y la decisión manual sobre "cotizado" vence a la evidencia automática de la
tabla ``quotes`` en ambos sentidos —si no, desmarcar lo que el automático marcó
sería imposible.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from kyo.bootstrap import app
from kyo.clients.infrastructure import followups_repository as followups_db
from kyo.shared.infrastructure import database


@pytest.fixture()
def client(tmp_path):
    database.connect(tmp_path / "followups.db")
    yield TestClient(app)
    database.close()


def _quote(conn, quote_id: str, cu: str, fecha: str, source: str = "simulator") -> None:
    conn.execute(
        "INSERT INTO quotes (id, fecha, cu, estado, source) VALUES (?,?,?,?,?)",
        (quote_id, fecha, cu, "Aceptada", source),
    )
    conn.commit()


def _get(client: TestClient, owner: str, day: str) -> list[dict]:
    response = client.get(
        "/api/clients/followups",
        params={"ownerId": owner, "dateFrom": day, "dateTo": day},
    )
    assert response.status_code == 200, response.text
    return response.json()["followups"]


# --- Marcas manuales ------------------------------------------------------

def test_marcar_contactado_no_borra_el_cotizado_ya_forzado(client):
    body = {"ownerId": "t-1", "cu": "0000000123", "date": "2026-08-17"}
    client.post("/api/clients/followups", json={**body, "quoted": True})
    saved = client.post("/api/clients/followups", json={**body, "contacted": True}).json()

    assert saved["followup"]["contacted"] is True
    assert saved["followup"]["quoted"] is True


def test_desmarcar_deja_la_casilla_apagada(client):
    body = {"ownerId": "t-1", "cu": "0000000123", "date": "2026-08-17"}
    client.post("/api/clients/followups", json={**body, "contacted": True})
    saved = client.post("/api/clients/followups", json={**body, "contacted": False}).json()

    assert saved["followup"]["contacted"] is False


def test_un_cuerpo_sin_casillas_es_un_error_y_no_escribe(client):
    response = client.post(
        "/api/clients/followups",
        json={"ownerId": "t-1", "cu": "0000000123", "date": "2026-08-17"},
    )

    assert response.status_code == 400
    assert _get(client, "t-1", "2026-08-17") == []


@pytest.mark.parametrize("day", ["", "17-08-2026", "no-es-fecha"])
def test_una_fecha_invalida_se_rechaza_en_vez_de_guardarse(client, day):
    response = client.post(
        "/api/clients/followups",
        json={"ownerId": "t-1", "cu": "0000000123", "date": day, "contacted": True},
    )

    assert response.status_code == 400


# --- Evidencia automática desde `quotes` ----------------------------------

def test_una_cotizacion_guardada_marca_cotizado_sin_intervencion(client):
    _quote(database.get_conn(), "q1", "0000000999", "2026-08-18T15:04:05+00:00")

    followups = _get(client, "t-1", "2026-08-18")

    assert followups == [{
        "cu": "0000000999", "date": "2026-08-18", "contacted": False,
        "quoted": True, "quotedAuto": True, "updatedAt": None,
    }]


def test_la_fecha_de_la_cotizacion_se_lee_igual_con_o_sin_hora(client):
    conn = database.get_conn()
    _quote(conn, "q-hora", "0000000111", "2026-08-18T23:59:59+00:00")
    _quote(conn, "q-dia", "0000000222", "2026-08-18")

    cus = {item["cu"] for item in _get(client, "t-1", "2026-08-18")}

    assert cus == {"0000000111", "0000000222"}


def test_las_filas_del_libro_no_cuentan_como_cotizacion_del_trader(client):
    """`source = upload` es el volcado del detalle de operaciones, no una
    cotización que el trader haya trabajado ese día."""
    _quote(database.get_conn(), "q-libro", "0000000777", "2026-08-18", source="upload")

    assert _get(client, "t-1", "2026-08-18") == []


def test_el_trader_puede_desmarcar_lo_que_el_automatico_marco(client):
    _quote(database.get_conn(), "q1", "0000000999", "2026-08-18")
    client.post("/api/clients/followups", json={
        "ownerId": "t-1", "cu": "0000000999", "date": "2026-08-18", "quoted": False,
    })

    followup = _get(client, "t-1", "2026-08-18")[0]

    assert followup["quoted"] is False
    assert followup["quotedAuto"] is True


def test_el_trader_puede_marcar_cotizado_sin_evidencia_automatica(client):
    client.post("/api/clients/followups", json={
        "ownerId": "t-1", "cu": "0000000555", "date": "2026-08-18", "quoted": True,
    })

    followup = _get(client, "t-1", "2026-08-18")[0]

    assert followup["quoted"] is True
    assert followup["quotedAuto"] is False


# --- Alcance --------------------------------------------------------------

def test_las_marcas_de_un_trader_no_se_ven_desde_otro_perfil(client):
    client.post("/api/clients/followups", json={
        "ownerId": "t-1", "cu": "0000000123", "date": "2026-08-17", "contacted": True,
    })

    assert _get(client, "t-2", "2026-08-17") == []


def test_el_checklist_es_por_dia_y_no_arrastra_al_siguiente(client):
    client.post("/api/clients/followups", json={
        "ownerId": "t-1", "cu": "0000000123", "date": "2026-08-17", "contacted": True,
    })

    assert _get(client, "t-1", "2026-08-18") == []


def test_el_rango_devuelve_los_dias_ordenados(client):
    for day in ("2026-08-19", "2026-08-17", "2026-08-18"):
        client.post("/api/clients/followups", json={
            "ownerId": "t-1", "cu": "0000000123", "date": day, "contacted": True,
        })

    response = client.get("/api/clients/followups", params={
        "ownerId": "t-1", "dateFrom": "2026-08-17", "dateTo": "2026-08-19",
    })

    assert [item["date"] for item in response.json()["followups"]] == [
        "2026-08-17", "2026-08-18", "2026-08-19",
    ]


def test_un_rango_invertido_se_rechaza(client):
    response = client.get("/api/clients/followups", params={
        "ownerId": "t-1", "dateFrom": "2026-08-19", "dateTo": "2026-08-17",
    })

    assert response.status_code == 400


# --- Repositorio ----------------------------------------------------------

def test_el_repositorio_ignora_llaves_incompletas(client):
    conn = database.get_conn()

    assert followups_db.upsert(conn, "", "0000000123", "2026-08-17", {"contacted": True}) is None
    assert followups_db.upsert(conn, "t-1", "", "2026-08-17", {"contacted": True}) is None
    assert followups_db.upsert(conn, "t-1", "0000000123", "", {"contacted": True}) is None
