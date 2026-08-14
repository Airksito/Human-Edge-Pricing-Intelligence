"""API de Agenda comercial personal."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from kyo.agenda.application.ics import build_calendar
from kyo.agenda.domain.models import (
    CONTACT_SCOPES,
    STATUSES,
    ValidationError,
    clean_cu,
    clean_date,
    clean_enum,
    clean_owner,
    normalize_contact_create,
    normalize_contact_patch,
    normalize_interaction,
    normalize_item_create,
    normalize_item_patch,
)
from kyo.agenda.infrastructure import repository
from kyo.shared.infrastructure.database import connection_scope

router = APIRouter(prefix="/api/agenda", tags=["agenda"])


def _bad_request(exc: Exception) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


async def _json_object(request: Request) -> dict:
    try:
        data = await request.json()
    except Exception as exc:
        raise HTTPException(400, "el cuerpo debe ser JSON valido") from exc
    if not isinstance(data, dict):
        raise HTTPException(400, "el cuerpo debe ser un objeto JSON")
    return data


def _bool_query(value: str | None, *, default: bool = False) -> bool:
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "si"}:
        return True
    if normalized in {"0", "false", "no"}:
        return False
    raise ValidationError("includeCompleted debe ser booleano")


@router.get("/items")
async def get_items(
    ownerId: str = Query(...),
    cu: str | None = None,
    dateFrom: str | None = None,
    dateTo: str | None = None,
    status: str | None = None,
    includeCompleted: str | None = None,
):
    try:
        owner_id = clean_owner(ownerId)
        filters = {
            "cu": clean_cu(cu),
            "date_from": clean_date(dateFrom, field="dateFrom"),
            "date_to": clean_date(dateTo, field="dateTo"),
            "status": clean_enum(status, field="status", allowed=STATUSES),
            "include_completed": _bool_query(includeCompleted),
        }
        if filters["date_from"] and filters["date_to"] and filters["date_from"] > filters["date_to"]:
            raise ValidationError("dateFrom no puede ser posterior a dateTo")
    except ValidationError as exc:
        raise _bad_request(exc) from exc
    with connection_scope() as conn:
        items = repository.list_items(conn, owner_id, filters)
    return {"ok": True, "items": items, "total": len(items)}


@router.get("/items/{item_id}")
async def get_item(item_id: str, ownerId: str = Query(...)):
    try:
        owner_id = clean_owner(ownerId)
    except ValidationError as exc:
        raise _bad_request(exc) from exc
    with connection_scope() as conn:
        item = repository.get_item(conn, item_id, owner_id)
    if not item:
        raise HTTPException(404, "agenda item no encontrado")
    return {"ok": True, "item": item}


@router.post("/items", status_code=201)
async def create_item(request: Request):
    data = await _json_object(request)
    try:
        row, participants = normalize_item_create(data)
        with connection_scope() as conn:
            item = repository.create_item(conn, row, participants)
    except ValidationError as exc:
        raise _bad_request(exc) from exc
    return {"ok": True, "item": item}


@router.patch("/items/{item_id}")
async def patch_item(item_id: str, request: Request):
    data = await _json_object(request)
    scope = data.get("scope") or "occurrence"
    # Tolerar también `{ownerId, changes:{...}}` para clientes que prefieren
    # separar metadata de mutación, manteniendo el contrato directo principal.
    if isinstance(data.get("changes"), dict):
        data = {**data["changes"], "ownerId": data.get("ownerId")}
    try:
        if scope not in {"occurrence", "series"}:
            raise ValidationError("scope invalido; use occurrence o series")
        owner_id, changes, participants = normalize_item_patch(data)
        with connection_scope() as conn:
            item = repository.update_item(
                conn, item_id, owner_id, changes, participants, scope=scope
            )
    except ValidationError as exc:
        raise _bad_request(exc) from exc
    if not item:
        raise HTTPException(404, "agenda item no encontrado")
    return {"ok": True, "item": item}


@router.delete("/items/{item_id}")
async def delete_item(
    item_id: str, ownerId: str = Query(...), scope: str = Query("occurrence")
):
    """Cancelación recuperable; no borra la trazabilidad ni el UID ICS."""
    try:
        owner_id = clean_owner(ownerId)
        if scope not in {"occurrence", "series"}:
            raise ValidationError("scope invalido; use occurrence o series")
    except ValidationError as exc:
        raise _bad_request(exc) from exc
    with connection_scope() as conn:
        item = repository.cancel_item(conn, item_id, owner_id, scope)
    if not item:
        raise HTTPException(404, "agenda item no encontrado")
    return {"ok": True, "item": item}


@router.delete("/items/{item_id}/recurrence")
async def delete_recurrence(item_id: str, ownerId: str = Query(...)):
    """Detiene una serie: conserva esta ocurrencia y cancela las futuras."""
    try:
        owner_id = clean_owner(ownerId)
    except ValidationError as exc:
        raise _bad_request(exc) from exc
    with connection_scope() as conn:
        item = repository.stop_recurrence(conn, item_id, owner_id)
    if not item:
        raise HTTPException(404, "agenda item no encontrado")
    return {"ok": True, "item": item}


@router.post("/items/{item_id}/interactions", status_code=201)
async def create_interaction(item_id: str, request: Request):
    data = await _json_object(request)
    try:
        owner_id, interaction_data, item_changes = normalize_interaction(data)
        with connection_scope() as conn:
            saved = repository.add_interaction(
                conn, item_id, owner_id, interaction_data, item_changes
            )
    except ValidationError as exc:
        raise _bad_request(exc) from exc
    if not saved:
        raise HTTPException(404, "agenda item no encontrado")
    item, interaction = saved
    return {"ok": True, "item": item, "interaction": interaction}


@router.get("/contacts")
async def get_contacts(
    ownerId: str = Query(...), scope: str | None = None, cu: str | None = None
):
    try:
        owner_id = clean_owner(ownerId)
        clean_scope = clean_enum(scope, field="scope", allowed=CONTACT_SCOPES)
        clean_client = clean_cu(cu)
    except ValidationError as exc:
        raise _bad_request(exc) from exc
    with connection_scope() as conn:
        contacts = repository.list_contacts(conn, owner_id, clean_scope, clean_client)
    return {"ok": True, "contacts": contacts, "total": len(contacts)}


@router.post("/contacts", status_code=201)
async def create_contact(request: Request):
    data = await _json_object(request)
    try:
        row = normalize_contact_create(data)
        with connection_scope() as conn:
            contact = repository.create_contact(conn, row)
    except ValidationError as exc:
        raise _bad_request(exc) from exc
    return {"ok": True, "contact": contact}


@router.patch("/contacts/{contact_id}")
async def patch_contact(contact_id: str, request: Request):
    data = await _json_object(request)
    try:
        owner_id, changes = normalize_contact_patch(data)
        with connection_scope() as conn:
            contact = repository.update_contact(conn, contact_id, owner_id, changes)
    except ValidationError as exc:
        raise _bad_request(exc) from exc
    if not contact:
        raise HTTPException(404, "contacto no encontrado")
    return {"ok": True, "contact": contact}


@router.delete("/contacts/{contact_id}")
async def delete_contact(contact_id: str, ownerId: str = Query(...)):
    try:
        owner_id = clean_owner(ownerId)
    except ValidationError as exc:
        raise _bad_request(exc) from exc
    with connection_scope() as conn:
        deleted = repository.delete_contact(conn, contact_id, owner_id)
    if not deleted:
        raise HTTPException(404, "contacto no encontrado")
    return {"ok": True, "id": contact_id}


@router.get("/counts")
async def get_counts(ownerId: str = Query(...)):
    try:
        owner_id = clean_owner(ownerId)
    except ValidationError as exc:
        raise _bad_request(exc) from exc
    with connection_scope() as conn:
        result = repository.counts(conn, owner_id)
    return {"ok": True, "counts": result}


@router.post("/export-ics")
async def export_ics(request: Request):
    data = await _json_object(request)
    try:
        owner_id = clean_owner(data.get("ownerId"))
        raw_ids = data.get("itemIds")
        if not isinstance(raw_ids, list) or not raw_ids:
            raise ValidationError("itemIds debe ser una lista no vacia")
        if len(raw_ids) > 500:
            raise ValidationError("itemIds admite como maximo 500 elementos")
        item_ids = []
        for value in raw_ids:
            if not isinstance(value, str) or not value.strip():
                raise ValidationError("cada itemId debe ser texto no vacio")
            item_ids.append(value.strip())
    except ValidationError as exc:
        raise _bad_request(exc) from exc
    unique_ids = list(dict.fromkeys(item_ids))
    with connection_scope() as conn:
        items = repository.items_by_ids(conn, owner_id, unique_ids)
    if len(items) != len(unique_ids):
        # Mensaje deliberadamente indistinguible para IDs ajenos o inexistentes.
        raise HTTPException(404, "uno o mas agenda items no fueron encontrados")
    content = build_calendar(items)
    filename = "human-edge-agenda.ics" if len(items) > 1 else "human-edge-evento.ics"
    return Response(
        content=content,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-HumanEdge-Calendar-Mode": "snapshot",
        },
    )
