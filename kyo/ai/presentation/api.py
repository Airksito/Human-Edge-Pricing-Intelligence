"""api/ai.py — /api/ai/*, /api/local-ai/*"""

from __future__ import annotations
from fastapi import APIRouter, HTTPException, Request
from kyo.shared.application.state import app_state

router = APIRouter()


@router.post("/api/ai/notes-summary")
async def notes_summary(request: Request):
    data = await request.json()
    client_name = data.get("clientName", "")
    notes       = data.get("notes", [])
    scores      = data.get("scores", {})

    if not notes:
        return {"summary": None}

    # Intentar con IA local
    try:
        from kyo.ai.infrastructure.local_provider import chat_once, status as ai_status
        st = ai_status()
        if st.get("available"):
            notes_text = "\n".join(f"- [{n.get('date','')}] {n.get('text','')}" for n in notes[:10])
            system = "Eres un asistente de mesa FX. Resume en 2-3 líneas las notas de un cliente para un trader."
            user_msg = f"Cliente: {client_name}\nNotas:\n{notes_text}\nResumen ejecutivo:"
            reply = chat_once(system, user_msg, num_predict=200)
            if reply:
                return {"summary": reply.strip()}
    except Exception:
        pass

    # Fallback rule-based
    if notes:
        last = notes[-1]
        summary = f"{len(notes)} nota(s) registradas. Última: {last.get('text', '')[:120]}"
        return {"summary": summary}
    return {"summary": None}


@router.get("/api/local-ai/status")
async def local_ai_status():
    try:
        from kyo.ai.infrastructure.local_provider import status
        return status()
    except Exception:
        return {"available": False, "model": None, "error": "local_ai module unavailable"}


@router.post("/api/local-ai/bootstrap")
async def local_ai_bootstrap(request: Request):
    try:
        from kyo.ai.infrastructure.local_provider import bootstrap
        return bootstrap()
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc



