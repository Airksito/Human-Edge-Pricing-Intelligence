"""api/ai.py — /api/scenario-chat, /api/ai/*, /api/chats/*, /api/local-ai/*"""

from __future__ import annotations
from fastapi import APIRouter, HTTPException, Request
from kyo.shared.application.state import app_state

router = APIRouter()


@router.post("/api/scenario-chat")
async def scenario_chat(request: Request):
    data = await request.json()
    try:
        from kyo.ai.application.scenario_chat import build_scenario_response
        from kyo.pricing.domain.service import generate_spread_scenarios

        clients     = (app_state.payload or {}).get("clients", [])
        mp_insights = (app_state.marketpulse_cache or {}).get("insights", [])

        def simulate_fn(offer: dict) -> dict | None:
            try:
                cu = offer.get("cu")
                client = next((c for c in clients if c["cu"] == cu), None)
                if not client:
                    return None
                from kyo.pricing.application.model import predict_spread
                bench = predict_spread(app_state.model_results or {}, offer) if app_state.model_results else None
                return generate_spread_scenarios(client, offer, bench)
            except Exception:
                return None

        result = build_scenario_response(
            message     = data.get("message", ""),
            clients     = clients,
            simulate_fn = simulate_fn,
            marketpulse = mp_insights,
            selected_cu = data.get("selectedCu", data.get("selected_cu", "")),
            user        = data.get("user"),
            use_ai      = data.get("useAi", data.get("use_ai", True)),
        )
        return result
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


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


@router.get("/api/chats")
async def get_chats(request: Request):
    cu = request.query_params.get("cu")
    try:
        from kyo.clients.infrastructure.chat_repository import chats_for_client, chat_stats
        from kyo.shared.infrastructure.database import get_conn
        conn = get_conn()
        chats = chats_for_client(conn, cu) if cu else []
        stats = chat_stats(conn, cu) if cu else {}
        return {"chats": chats, "stats": stats}
    except Exception:
        return {"chats": [], "stats": {}}


@router.post("/api/chats/upload")
async def upload_chats(request: Request):
    body = await request.body()
    try:
        from kyo.clients.infrastructure.chat_repository import parse_chat_rows, upsert_chats, init_schema
        from kyo.shared.infrastructure.database import get_conn
        import pandas as pd, io
        conn = get_conn()
        init_schema(conn)
        df   = pd.read_csv(io.BytesIO(body), sep=None, engine="python")
        rows = parse_chat_rows(df)
        count = upsert_chats(conn, rows)
        return {"ok": True, "inserted": count}
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc

