"""Scenario chat orchestration for KYO.

The chat is intentionally tool-backed: it first resolves the client and runs a
pricing simulation, then adds MarketPulse context, and only then asks the local
model to write the commercial explanation.
"""

from __future__ import annotations

import json
import math
import os
import re
import urllib.request
from typing import Any, Callable

from kyo.ai.infrastructure.local_provider import chat_endpoint, model_name, provider_name


AI_TIMEOUT = 50


def build_scenario_response(
    message: str,
    clients: list[dict] | None,
    simulate_fn: Callable[[dict], dict | None] | None = None,
    marketpulse: list[dict] | None = None,
    selected_cu: str = "",
    user: dict | None = None,
    use_ai: bool = True,
) -> dict:
    clients = clients or []
    marketpulse = marketpulse or []
    portfolio_intent = _portfolio_intent(message)
    if portfolio_intent:
        return _portfolio_action_response(message, clients, marketpulse, portfolio_intent, user or {}, use_ai)

    client = _resolve_client(message, clients, selected_cu)
    if not client:
        return {
            "ok": True,
            "client": None,
            "result": None,
            "parts": [{"type": "text", "content": "No encontre un cliente visible para simular. Selecciona un cliente o menciona su nombre/CU."}],
            "toolCalls": [],
            "aiMode": "rules",
        }

    offer = _extract_offer(message, client)
    result = None
    if simulate_fn:
        try:
            result = simulate_fn({"cu": client.get("cu"), **offer})
        except Exception:
            result = None
    if not result:
        result = _fallback_simulation(client, offer)

    mp = _for_client(marketpulse, client.get("cu"))[:4]
    intent = _intent(message)
    ai_text = _local_ai_explanation(message, client, offer, result, mp, intent, user or {}) if use_ai else None
    ai_generated = bool(ai_text)
    if not ai_text:
        ai_text = _rule_explanation(client, offer, result, mp, intent)

    parts = _parts(client, offer, result, ai_text, mp, intent)
    return {
        "ok": True,
        "client": _client_summary(client),
        "result": result,
        "parts": parts,
        "toolCalls": ["resolve_client", "simulate_quote", "marketpulse_context"],
        "aiMode": provider_name() if ai_generated else "rules",
    }


def _portfolio_action_response(
    message: str,
    clients: list[dict],
    marketpulse: list[dict],
    intent: str,
    user: dict,
    use_ai: bool = True,
) -> dict:
    rows = _rank_portfolio_actions(clients, marketpulse, intent)[:7]
    ai_summary = _local_ai_portfolio_summary(message, rows, intent, user) if use_ai else None
    summary = ai_summary or _rule_portfolio_summary(rows, intent)
    title_map = {
        "lead": "Clientes para leadear",
        "spread": "Clientes donde conviene mejorar spread",
        "retention": "Clientes para retener",
        "activation": "Clientes para activar o reactivar",
        "commercial": "Prioridades comerciales de la cartera",
    }
    subtitle_map = {
        "lead": "Priorizo oportunidad comercial, señales externas y apetito de producto.",
        "spread": "Priorizo riesgo de rechazo, sensibilidad a precio y defensa de flujo.",
        "retention": "Priorizo clientes valiosos con riesgo de fuga o deterioro relacional.",
        "activation": "Priorizo clientes con baja actividad, potencial de retorno y acción simple.",
        "commercial": "Agrupo la cartera por acción recomendada para que puedas ejecutar rápido.",
    }
    parts = [
        {
            "type": "portfolio_summary",
            "title": title_map.get(intent, title_map["commercial"]),
            "subtitle": subtitle_map.get(intent, subtitle_map["commercial"]),
            "total": len(rows),
            "intent": intent,
        },
        {"type": "text", "content": summary},
        {"type": "client_action_list", "items": rows},
        {
            "type": "playbook",
            "steps": _playbook_steps(intent),
        },
    ]
    return {
        "ok": True,
        "client": None,
        "result": None,
        "parts": parts,
        "toolCalls": ["portfolio_scan", "marketpulse_context"],
        "aiMode": provider_name() if ai_summary else "rules",
    }


def _resolve_client(message: str, clients: list[dict], selected_cu: str = "") -> dict | None:
    if selected_cu:
        for client in clients:
            if str(client.get("cu") or "").lower() == selected_cu.lower():
                return client
    hay = _norm(message)
    best = None
    best_score = 0
    for client in clients:
        name = _norm(client.get("name") or client.get("clientName") or "")
        cu = _norm(client.get("cu") or "")
        score = 0
        if cu and cu in hay:
            score = 100
        elif name and name in hay:
            score = 90
        else:
            tokens = [t for t in name.split() if len(t) > 3]
            score = sum(12 for t in tokens if t in hay)
        if score > best_score:
            best, best_score = client, score
    return best if best_score else (clients[0] if clients else None)


def _portfolio_intent(message: str) -> str:
    text = _norm(message)
    asks_clients = bool(re.search(r"\b(clientes|cartera|quienes|qu[eé] empresas|a quien|a quienes)\b", text))
    if not asks_clients:
        return ""
    if re.search(r"\b(leadear|leads?|prospectar|oportunidad|cross sell|cross-sell|vender|accionar)\b", text):
        return "lead"
    if re.search(r"\b(mejorar.*spread|spread.*mejor|defender.*precio|precio competitivo|rebajar|bajar spread|ajustar spread)\b", text):
        return "spread"
    if re.search(r"\b(retener|retencion|retención|fuga|riesgo relacional|perder cliente|conservar)\b", text):
        return "retention"
    if re.search(r"\b(activar|reactivar|inactivo|dormido|recuperar|volver a operar)\b", text):
        return "activation"
    if re.search(r"\b(prioridad|prioridades|que hago|siguiente accion|siguiente acción)\b", text):
        return "commercial"
    return ""


def _rank_portfolio_actions(clients: list[dict], marketpulse: list[dict], intent: str) -> list[dict]:
    rows = []
    for client in clients:
        cu = str(client.get("cu") or "")
        mp = _for_client(marketpulse, cu)
        row = _score_portfolio_client(client, mp, intent)
        if row:
            rows.append(row)
    rows = sorted(rows, key=lambda r: (r["priorityRank"], r["score"]), reverse=True)
    return rows


def _score_portfolio_client(client: dict, mp: list[dict], intent: str) -> dict | None:
    stats = client.get("stats") or {}
    scores = client.get("scores") or {}
    cu = str(client.get("cu") or "")
    name = str(client.get("name") or client.get("clientName") or cu)
    trader = str(client.get("trader") or stats.get("mainTrader") or "")
    product = str(client.get("product") or stats.get("mainProduct") or "Spot")
    pair = str(client.get("pair") or stats.get("mainPair") or "USD/PEN")
    total_volume = _num(stats.get("totalVolumeUSD") or client.get("vol"), 0)
    avg_ticket = _num(stats.get("avgTicketUSD") or client.get("vol"), 0)
    acceptance = _num(stats.get("acceptanceRate"), 60)
    tx = _num(stats.get("totalTransactions"), 0)
    median = _num(stats.get("medianAccepted"), 10)
    threshold = _num(stats.get("spreadThreshold"), median + 4)
    price = _num(scores.get("price"), 50)
    rel = _num(scores.get("rel"), 50)
    soph = _num(scores.get("soph"), 50)
    urg = _num(scores.get("urg"), 50)
    risk = _num(scores.get("risk"), 50)
    mp_risk = len([m for m in mp if m.get("direction") == "risk" or m.get("severity") == "high"])
    mp_opp = len([m for m in mp if m.get("direction") == "opportunity"])

    if intent == "lead":
        score = 26 + soph * 0.28 + rel * 0.14 + min(total_volume / 850_000, 26) + mp_opp * 8
        category = "Lead comercial"
        why = f"Sofisticacion {soph:.0f}/100, volumen {_usd(total_volume)} y {mp_opp} senales de oportunidad."
        action = "Abrir conversacion de cobertura o producto alternativo y validar timing esta semana."
    elif intent == "spread":
        score = 30 + price * 0.32 + max(0, 72 - acceptance) * 0.35 + max(0, threshold - median) * 2.4 + mp_risk * 7
        category = "Defensa de spread"
        why = f"Sensibilidad precio {price:.0f}/100, aceptacion {acceptance:.0f}% y umbral {threshold:.1f} bps."
        action = f"Proponer rango defensivo {max(1, median - 1):.1f}-{median:.1f} bps antes de cotizar agresivo."
    elif intent == "retention":
        score = 28 + min(total_volume / 750_000, 28) + max(0, 78 - rel) * 0.35 + price * 0.16 + mp_risk * 8 + max(0, 70 - acceptance) * 0.2
        category = "Retencion"
        why = f"Cliente valioso ({_usd(total_volume)}) con relacion {rel:.0f}/100 y riesgo externo {mp_risk}."
        action = "Contactar con argumento de valor, revisar pricing historico y pactar siguiente operacion."
    elif intent == "activation":
        score = 30 + max(0, 16 - tx) * 2.5 + max(0, 68 - acceptance) * 0.32 + rel * 0.12 + urg * 0.10
        category = "Activacion"
        why = f"Baja actividad ({tx:.0f} transacciones), aceptacion {acceptance:.0f}% y ticket medio {_usd(avg_ticket)}."
        action = "Enviar mensaje corto con nivel indicativo, pregunta de timing y producto simple de entrada."
    else:
        candidates = []
        for sub in ("lead", "spread", "retention", "activation"):
            candidate = _score_portfolio_client(client, mp, sub)
            if candidate:
                candidates.append(candidate)
        return max(candidates, key=lambda r: r["score"]) if candidates else None

    score = round(min(100, max(0, score)), 1)
    if score < 48:
        return None
    priority = "P1" if score >= 78 else "P2" if score >= 63 else "P3"
    evidence = []
    if mp:
        evidence.append((mp[0].get("summary") or "Senal MarketPulse activa")[:120])
    if not evidence:
        evidence.append("Perfil KYO + historial de operaciones de la cartera visible.")
    prompt = _suggested_prompt(intent, name, product, pair, median, avg_ticket)
    return {
        "cu": cu,
        "clientName": name,
        "trader": trader,
        "sector": client.get("sector") or "",
        "pair": pair,
        "product": product,
        "category": category,
        "priority": priority,
        "priorityRank": 3 if priority == "P1" else 2 if priority == "P2" else 1,
        "score": score,
        "confidence": round(0.58 + min(len(mp) * 0.05 + tx / 450, 0.34), 2),
        "why": why,
        "recommendedAction": action,
        "evidence": evidence[:2],
        "spreadGuidance": f"Zona sugerida: {max(1, median - 1):.1f}-{min(threshold, median + 2):.1f} bps",
        "prompt": prompt,
    }


def _suggested_prompt(intent: str, name: str, product: str, pair: str, median: float, avg_ticket: float) -> str:
    if intent == "lead":
        return f"Prepara una conversacion comercial para {name} sobre {product} {pair} y oportunidad de cobertura."
    if intent == "spread":
        return f"Simula {product} {pair} para {name} por {_usd(avg_ticket)} a {median:.1f} bps y dame rango defensivo."
    if intent == "retention":
        return f"Dame plan de retencion para {name}: precio, relacion y mensaje para tesoreria."
    if intent == "activation":
        return f"Como reactivo a {name} con una primera operacion simple en {product} {pair}?"
    return f"Que accion comercial recomiendas para {name} esta semana?"


def _extract_offer(message: str, client: dict) -> dict:
    stats = client.get("stats") or {}
    spread = _num(stats.get("medianAccepted"), 10.0) + 2.0
    spread_match = re.search(r"(\d+(?:[.,]\d+)?)\s*bps", message, re.I)
    if spread_match:
        spread = float(spread_match.group(1).replace(",", "."))

    volume = _num(stats.get("avgTicketUSD") or client.get("vol"), 1_000_000)
    vol_match = re.search(r"(?:usd|\$)\s*([\d.,]+)\s*([mk])?\b", message, re.I)
    if vol_match:
        raw = float(vol_match.group(1).replace(",", ""))
        unit = (vol_match.group(2) or "").lower()
        volume = raw * 1_000_000 if unit == "m" else raw * 1_000 if unit == "k" else raw

    product = str(client.get("product") or stats.get("mainProduct") or "Spot")
    for candidate in ("Forward", "NDF", "Swap", "Spot", "Entrega total"):
        if candidate.lower() in message.lower():
            product = candidate
            break

    urgency = 82 if re.search(r"urgente|hoy|inmediata|inmediato|cerrar", message, re.I) else 50
    volatility = 78 if re.search(r"volatil|volátil|estres|stress", message, re.I) else 45
    return {
        "spread": round(spread, 1),
        "volumeUSD": volume,
        "product": product,
        "pair": str(client.get("pair") or stats.get("mainPair") or "USD/PEN"),
        "tipo": "Venta" if re.search(r"venta|vende", message, re.I) else "Compra",
        "urgency": urgency,
        "volatility": volatility,
        "channel": "Mesa de dinero",
        "trader": str(client.get("trader") or stats.get("mainTrader") or ""),
        "tenor": "Spot" if product == "Spot" else "30D",
    }


def _fallback_simulation(client: dict, offer: dict) -> dict:
    scores = client.get("scores") or {}
    stats = client.get("stats") or {}
    spread = _num(offer.get("spread"), _num(stats.get("medianAccepted"), 10) + 2)
    median = _num(stats.get("medianAccepted"), 10)
    price = _num(scores.get("price"), 55)
    rel = _num(scores.get("rel"), 55)
    urg = _num(scores.get("urg"), 50)
    risk = _num(scores.get("risk"), 50)
    soph = _num(scores.get("soph"), 50)
    gap = spread - median
    z = 1.1 - (0.18 + price / 240) * gap + offer["urgency"] / 70 + rel / 125 + risk / 180
    if offer["product"] in (client.get("product"), stats.get("mainProduct")):
        z += 0.15
    probability = max(0.02, min(0.985, 1 / (1 + math.exp(-z))))
    decision = "Acepta" if probability >= 0.66 else "Negocia" if probability >= 0.40 else "Rechaza"
    recommended = max(1.0, median + (1.8 if rel > 75 else 0.8 if price < 65 else -0.8))
    conservative = max(1.0, recommended - 2.0)
    aggressive = recommended + max(2.0, (100 - price) / 20)
    concession = max(0.5, min(5.0, max(0, spread - recommended) * 0.35 + _num(scores.get("neg"), 50) / 45))
    risk_score = int(max(0, min(96, (spread - recommended) * 12 + price * 0.35 - rel * 0.12)))
    drivers = [
        {"label": "Spread vs. rango del cliente", "val": round(-(spread - median) / max(median, 1), 2)},
        {"label": "Sensibilidad al precio", "val": round(-(price - 50) / 50, 2)},
        {"label": "Profundidad de relacion", "val": round((rel - 50) / 50, 2)},
        {"label": "Urgencia de ejecucion", "val": round((offer["urgency"] - 50) / 50, 2)},
        {"label": "Sofisticacion de producto", "val": round((soph - 50) / 60, 2)},
    ]
    return {
        "probability": round(probability, 4),
        "decision": decision,
        "recommended": round(recommended, 1),
        "conservative": round(conservative, 1),
        "aggressive": round(aggressive, 1),
        "counteroffer": {"prob": 0.55 if decision == "Negocia" else 0.22, "counter": round(max(1.0, spread - concession), 1), "concession": round(concession, 1)},
        "relationshipRisk": {"score": risk_score, "level": "Alto" if risk_score >= 60 else "Medio" if risk_score >= 32 else "Bajo"},
        "drivers": sorted(drivers, key=lambda d: abs(d["val"]), reverse=True),
        "benchmark": round(median, 1),
        "threshold": round(_num(stats.get("spreadThreshold"), median + 4), 1),
        "confidence": 0.64,
        "modelType": "KYO reglas + perfil visible",
    }


def _local_ai_explanation(message, client, offer, result, mp, intent, user) -> str | None:
    prompt = {
        "rol": "Eres el copiloto de escenarios de KYO para banca empresa/corporativa FX.",
        "instrucciones": [
            "Usa solo los datos provistos.",
            "Responde en espanol, maximo 5 bullets, accionable para un trader.",
            "No inventes precios de mercado ni noticias.",
            "Incluye decision, spread recomendado, riesgo y siguiente accion.",
        ],
        "usuario": user,
        "pregunta": message,
        "cliente": _client_summary(client),
        "oferta": offer,
        "simulacion": result,
        "marketpulse": mp,
        "intencion": intent,
    }
    provider = os.environ.get("KYO_AI_PROVIDER", "ollama").strip().lower()
    return _call_groq(prompt) if provider == "groq" else _call_ollama(prompt)


def _local_ai_portfolio_summary(message: str, rows: list[dict], intent: str, user: dict) -> str | None:
    if not rows:
        return None
    prompt = {
        "rol": "Eres KYO, copiloto comercial para banca empresa/corporativa FX.",
        "pregunta": message,
        "intencion_detectada": intent,
        "usuario": user,
        "clientes_priorizados": rows[:7],
        "instrucciones": [
            "Devuelve maximo 4 bullets en espanol.",
            "No repitas toda la tabla; destaca patron, top 3 y accion de hoy.",
            "Se simple y ejecutivo, pero con racional comercial.",
            "No inventes datos fuera de los campos provistos.",
        ],
    }
    provider = os.environ.get("KYO_AI_PROVIDER", "ollama").strip().lower()
    return _call_groq(prompt) if provider == "groq" else _call_ollama(prompt)


def _rule_portfolio_summary(rows: list[dict], intent: str) -> str:
    if not rows:
        return "No encontre clientes suficientes en la cartera visible para priorizar esta accion."
    top = rows[:3]
    names = ", ".join(r["clientName"] for r in top)
    avg_score = sum(r["score"] for r in top) / max(len(top), 1)
    label = {
        "lead": "leadear",
        "spread": "mejorar spread",
        "retention": "retener",
        "activation": "activar/reactivar",
        "commercial": "accionar",
    }.get(intent, "accionar")
    return (
        f"- Top prioridad para {label}: **{names}**.\n"
        f"- Score promedio top 3: **{avg_score:.0f}/100**; prioriza P1 hoy y P2 en 48h.\n"
        "- Usa la accion recomendada como siguiente paso y abre el prompt sugerido si necesitas simular el escenario.\n"
        "- Si hay pocos resultados, cambia a 'Todas las carteras' o carga datos reales para ampliar cobertura."
    )


def _playbook_steps(intent: str) -> list[str]:
    if intent == "lead":
        return [
            "Selecciona los P1 y valida si hay evento externo o necesidad de cobertura.",
            "Abre escenario IA para preparar mensaje y producto sugerido.",
            "Registra seguimiento en tracker con fecha de contacto.",
        ]
    if intent == "spread":
        return [
            "Revisa rango defensivo antes de cotizar.",
            "Simula el spread recomendado y uno 2 bps mas agresivo.",
            "Si la probabilidad cae bajo 60%, conserva precio y justifica con mercado.",
        ]
    if intent == "retention":
        return [
            "Contacta primero clientes P1 con mayor volumen o riesgo externo.",
            "Combina mejora de servicio con ajuste de precio, no solo descuento.",
            "Agenda siguiente operacion o revision de exposicion.",
        ]
    if intent == "activation":
        return [
            "Empieza con producto simple y ticket cercano al promedio historico.",
            "Usa una pregunta de timing para no sonar generico.",
            "Si responde, abre escenario para precio y siguiente producto.",
        ]
    return [
        "Trabaja P1 hoy, P2 en 48h y P3 como pipeline semanal.",
        "Convierte cada recomendacion en un escenario si necesitas precio o mensaje.",
        "Exporta o registra los seguimientos cuando cierres el contacto.",
    ]


def _call_ollama(prompt: dict) -> str | None:
    payload = {
        "model": model_name(),
        "stream": False,
        "think": False,
        "messages": [
            {"role": "system", "content": "/no_think\nEres KYO, copiloto financiero local y trazable."},
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
        ],
        "options": {"temperature": 0.25, "num_predict": 360},
    }
    try:
        req = urllib.request.Request(
            chat_endpoint(),
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=AI_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        text = ((data.get("message") or {}).get("content") or "").strip()
        return _strip_thinking(text) or None
    except Exception:
        return None


def _call_groq(prompt: dict) -> str | None:
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        return None
    payload = {
        "model": os.environ.get("GROQ_MODEL") or model_name(),
        "messages": [
            {"role": "system", "content": "Eres KYO, copiloto financiero trazable."},
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
        ],
        "temperature": 0.25,
        "max_tokens": 420,
    }
    try:
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=AI_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        return ((data.get("choices") or [{}])[0].get("message") or {}).get("content", "").strip() or None
    except Exception:
        return None


def _parts(client, offer, result, ai_text, mp, intent):
    parts = [
        {"type": "header", "decision": result["decision"], "probability": result["probability"], "confidence": result.get("confidence", 0.65)},
        {"type": "text", "content": f"**{client.get('name')}** · {offer['product']} {offer['pair']} · {_usd(offer['volumeUSD'])} · {offer['spread']} bps"},
        {"type": "text", "content": ai_text},
        {"type": "recommendation", "label": "Siguiente accion", "value": _next_action(intent, result), "sub": f"Spread recomendado {result['recommended']} bps"},
        {"type": "spreads", "conservative": result["conservative"], "recommended": result["recommended"], "aggressive": result["aggressive"]},
    ]
    if (result.get("relationshipRisk") or {}).get("level") != "Bajo":
        rr = result.get("relationshipRisk") or {}
        parts.append({"type": "risk", "level": rr.get("level", "Medio"), "score": rr.get("score", 0)})
    parts.append({"type": "drivers", "drivers": (result.get("drivers") or [])[:4]})
    evidence = [f"MarketPulse: {x.get('summary')}" for x in mp[:2] if x.get("summary")]
    if evidence:
        parts.append({"type": "text", "content": "**Contexto usado:** " + " ".join(evidence)})
    if "script" in intent:
        parts.append({"type": "script", "content": _script(client, offer, result)})
    return parts


def _rule_explanation(client, offer, result, mp, intent):
    decision = result.get("decision")
    prob = round(float(result.get("probability", 0)) * 100)
    line = f"- Decision esperada: {decision} con {prob}% de probabilidad.\n"
    line += f"- Recomiendo cotizar cerca de {result.get('recommended')} bps; conservador {result.get('conservative')} bps si quieres proteger relacion.\n"
    if mp:
        line += f"- MarketPulse relevante: {mp[0].get('summary')}.\n"
    line += "- Siguiente paso: simular el rango y registrar en el cotizador."
    return line


def _next_action(intent, result):
    if result["decision"] == "Rechaza":
        return "Rebajar spread y reabrir con argumento de mercado"
    if result["decision"] == "Negocia":
        return "Cotizar con margen para contraoferta controlada"
    return "Cerrar operacion y registrar aprendizaje"


def _script(client, offer, result):
    first = str(client.get("name") or "cliente").split()[0]
    return (
        f"{first}, te propongo cerrar {offer['product']} {offer['pair']} por {_usd(offer['volumeUSD'])} "
        f"a {result['recommended']} bps. El nivel recoge el contexto actual y nos permite asegurar ejecucion hoy."
    )


def _intent(message: str) -> str:
    flags = []
    if re.search(r"script|mensaje|decir|justificar", message, re.I):
        flags.append("script")
    if re.search(r"maxim|agresiv|revenue", message, re.I):
        flags.append("max_revenue")
    if re.search(r"relacion|conservador|preservar", message, re.I):
        flags.append("relationship")
    if re.search(r"forward|ndf|swap|producto|cobertura", message, re.I):
        flags.append("product")
    return ",".join(flags) or "pricing"


def _for_client(rows: list[dict], cu: str | None) -> list[dict]:
    cu = str(cu or "")
    return [r for r in rows if not r.get("cu") or str(r.get("cu")) == cu]


def _client_summary(client: dict) -> dict:
    stats = client.get("stats") or {}
    return {
        "cu": client.get("cu"),
        "name": client.get("name") or client.get("clientName"),
        "sector": client.get("sector"),
        "trader": client.get("trader") or stats.get("mainTrader"),
        "pair": client.get("pair") or stats.get("mainPair"),
        "product": client.get("product") or stats.get("mainProduct"),
        "acceptanceRate": stats.get("acceptanceRate"),
        "medianAccepted": stats.get("medianAccepted"),
        "spreadThreshold": stats.get("spreadThreshold"),
        "scores": client.get("scores") or {},
    }


def _strip_thinking(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I).strip()


def _norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").lower()).strip()


def _num(value: Any, default: float = 0.0) -> float:
    try:
        value = float(value)
        return value if math.isfinite(value) else default
    except Exception:
        return default


def _usd(value: Any) -> str:
    n = _num(value)
    if n >= 1_000_000:
        return f"USD {n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"USD {n / 1_000:.0f}K"
    return f"USD {n:.0f}"

