"""api/ai.py — /api/scenario-chat, /api/ai/*, /api/chats/*, /api/local-ai/*"""

from __future__ import annotations
from fastapi import APIRouter, HTTPException, Request
from state import app_state

router = APIRouter()


@router.post("/api/scenario-chat")
async def scenario_chat(request: Request):
    data = await request.json()
    try:
        from src.scenario_chat import handle_scenario_chat
        result = handle_scenario_chat(data, app_state.payload, app_state.model_results)
        return result
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@router.post("/api/ai/notes-summary")
async def notes_summary(request: Request):
    data = await request.json()
    try:
        from src.scenario_chat import generate_notes_summary
        result = generate_notes_summary(data)
        return result
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@router.get("/api/local-ai/status")
async def local_ai_status():
    try:
        from src.local_ai import get_status
        return get_status()
    except Exception:
        return {"available": False, "model": None, "error": "local_ai module unavailable"}


@router.post("/api/local-ai/bootstrap")
async def local_ai_bootstrap(request: Request):
    data = await request.json()
    try:
        from src.local_ai import bootstrap
        return bootstrap(data.get("model"))
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@router.get("/api/chats")
async def get_chats(request: Request):
    cu = request.query_params.get("cu")
    try:
        from src.chats_db import get_chats
        from db.connection import get_conn
        return get_chats(get_conn(), cu=cu)
    except Exception:
        return {"chats": []}


@router.post("/api/chats/upload")
async def upload_chats(request: Request):
    body = await request.body()
    try:
        from src.chats_db import import_chats
        from db.connection import get_conn
        result = import_chats(get_conn(), body)
        return result
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
