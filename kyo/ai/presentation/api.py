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
    stats       = data.get("stats", {})

    if not notes:
        return {"summary": None, "autofill": None}

    from kyo.ai.application.notes import derive_quote_autofill, rule_based_summary

    # Sugerencias estructuradas para pre-cargar el cotizador (deterministas, sin red).
    autofill = derive_quote_autofill(notes, scores, stats)
    summary = rule_based_summary(client_name, notes, scores, autofill)
    used_ai = False

    # La IA local, si está lista, sólo afina el texto del resumen.
    try:
        from kyo.ai.infrastructure.local_provider import chat_once, status as ai_status
        st = ai_status()
        if st.get("ready"):
            notes_text = "\n".join(f"- [{n.get('date','')}] {n.get('text','')}" for n in notes[:10])
            fields = autofill.get("fields", {})
            hint = ", ".join(f"{k}={v}" for k, v in fields.items()) or "sin campos claros"
            system = (
                "Eres un asistente de mesa FX. Resume en 2-3 líneas, en español, las notas "
                "de un cliente para un trader, enfatizando qué conviene pre-cargar al cotizar."
            )
            user_msg = (
                f"Cliente: {client_name}\nNotas:\n{notes_text}\n"
                f"Campos sugeridos por reglas: {hint}\nResumen ejecutivo:"
            )
            reply = chat_once(system, user_msg, num_predict=220)
            if reply:
                summary = reply.strip()
                used_ai = True
    except Exception:
        pass

    return {"summary": summary, "autofill": autofill, "usedAI": used_ai}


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



