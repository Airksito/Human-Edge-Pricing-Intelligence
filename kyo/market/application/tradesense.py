"""TradeSense commercial lead engine for Human Edge."""

from __future__ import annotations

import csv
import io
import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from typing import Any

from kyo.ai.infrastructure.local_provider import chat_endpoint, model_name, provider_name


EXPORT_COLUMNS = [
    "prioridad",
    "cliente",
    "cu",
    "trader",
    "sector",
    "moneda",
    "producto",
    "tipo_lead",
    "score",
    "confianza",
    "insight",
    "accion_recomendada",
    "racional",
]

AI_TIMEOUT = 45


def build_tradesense(
    clients: list[dict] | None,
    operations: list[dict] | None = None,
    quotes: list[dict] | None = None,
    marketpulse: list[dict] | None = None,
    use_ai: bool = True,
) -> dict:
    """Build prioritized commercial leads from all currently available Human Edge signals."""
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    clients = clients or []
    operations = operations or []
    quotes = quotes or []
    marketpulse = marketpulse or []
    leads = []
    for client in clients:
        leads.extend(_client_leads(client, operations, quotes, marketpulse, now))
    leads = sorted(leads, key=lambda r: (r["priorityRank"], r["score"]), reverse=True)
    macro = _rule_summary(leads)
    ai_mode = "rules"
    if use_ai:
        ai = local_ai_tradesense_summary(leads[:12])
        if ai:
            macro = ai
            ai_mode = _ai_provider_name()
    return {
        "ok": True,
        "generatedAt": now,
        "aiMode": ai_mode,
        "summary": macro,
        "leads": leads,
        "counts": {
            "total": len(leads),
            "p1": len([x for x in leads if x["priority"] == "P1"]),
            "p2": len([x for x in leads if x["priority"] == "P2"]),
            "p3": len([x for x in leads if x["priority"] == "P3"]),
        },
        "warnings": [] if ai_mode != "rules" else ["IA local no disponible; usando scoring comercial trazable."],
    }


def tradesense_to_unified_leads(leads: list[dict]) -> list[dict]:
    """Map TradeSense leads to the unified-leads contract (tag 'TradeSense') so
    the Leads page consolidates both engines."""
    urgency = {"P1": "Alta", "P2": "Media", "P3": "Baja"}
    rows = []
    for lead in leads or []:
        rows.append({
            "tag": "TradeSense",
            "cu": lead.get("cu"),
            "cliente": lead.get("clientName"),
            "producto": lead.get("product"),
            "moneda": lead.get("pair") or "USD/PEN",
            "insight": lead.get("summary") or "",
            "urgencia": urgency.get(lead.get("priority"), "Media"),
            "confianza": lead.get("confidence") or 0.5,
            "fuente": f"TradeSense {lead.get('priority') or ''}".strip(),
            "explicacion": lead.get("rationale") or "",
            "accion": lead.get("recommendedAction") or "",
            "lead_type": lead.get("leadType") or "tradesense",
            "trader": lead.get("trader") or "",
        })
    return rows


def filter_leads(leads: list[dict], filters: dict | None = None) -> list[dict]:
    filters = filters or {}
    out = leads or []
    for key, field in (("cu", "cu"), ("trader", "trader"), ("priority", "priority")):
        value = str(filters.get(key) or "").strip().lower()
        if value:
            out = [x for x in out if str(x.get(field) or "").strip().lower() == value]
    return out


def tradesense_export_csv(leads: list[dict]) -> bytes:
    rows = []
    for lead in leads or []:
        rows.append({
            "prioridad": lead.get("priority", ""),
            "cliente": lead.get("clientName", ""),
            "cu": lead.get("cu", ""),
            "trader": lead.get("trader", ""),
            "sector": lead.get("sector", ""),
            "moneda": lead.get("pair", ""),
            "producto": lead.get("product", ""),
            "tipo_lead": lead.get("leadType", ""),
            "score": lead.get("score", ""),
            "confianza": lead.get("confidence", ""),
            "insight": lead.get("summary", ""),
            "accion_recomendada": lead.get("recommendedAction", ""),
            "racional": lead.get("rationale", ""),
        })
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=EXPORT_COLUMNS, delimiter=";")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def local_ai_tradesense_summary(leads: list[dict]) -> str | None:
    if not leads:
        return None
    prompt = [
        "Eres TradeSense, un copiloto comercial para banca corporativa FX.",
        "Resume prioridades de prospeccion usando solo los leads dados.",
        "Devuelve 4 bullets en espanol, accionables y ultra concisos.",
        "",
        "Leads:",
    ]
    for lead in leads[:12]:
        prompt.append(
            f"- {lead['priority']} {lead['clientName']} ({lead['trader']}): "
            f"{lead['summary']} Accion: {lead['recommendedAction']}"
        )
    text = "\n".join(prompt)
    provider = (os.environ.get("HE_AI_PROVIDER") or os.environ.get("KYO_AI_PROVIDER") or "ollama").strip().lower()
    return _call_groq(text) if provider == "groq" else _call_ollama(text)


def _client_leads(client, operations, quotes, marketpulse, now):
    cu = str(client.get("cu") or "")
    name = str(client.get("name") or client.get("clientName") or cu)
    trader = str(client.get("trader") or (client.get("stats") or {}).get("mainTrader") or "")
    sector = str(client.get("sector") or "Cliente")
    product = str(client.get("product") or (client.get("stats") or {}).get("mainProduct") or "Spot")
    pair = str(client.get("pair") or (client.get("stats") or {}).get("mainPair") or "USD/PEN")
    scores = client.get("scores") or {}
    stats = client.get("stats") or {}
    product_mix = client.get("productMix") or {}
    client_quotes = [q for q in quotes if str(q.get("cu") or "") == cu]
    client_ops = [o for o in operations if str(o.get("cu") or "") == cu]
    mp = [m for m in marketpulse if str(m.get("cu") or "") == cu]
    rejected = [q for q in client_quotes if str(q.get("status") or "").lower().startswith("rech") or q.get("accepted") is False]
    total_volume = _num(stats.get("totalVolumeUSD") or client.get("vol"), 0)
    acceptance = _num(stats.get("acceptanceRate"), 60)
    price = _num(scores.get("price"), 50)
    rel = _num(scores.get("rel"), 50)
    soph = _num(scores.get("soph"), 50)
    urg = _num(scores.get("urg"), 50)
    tx = _num(stats.get("totalTransactions") or len(client_ops), len(client_ops))
    mp_risk = len([m for m in mp if m.get("direction") == "risk"])
    mp_opp = len([m for m in mp if m.get("direction") == "opportunity"])
    leads = []

    p1_score = min(100, 34 + total_volume / 900_000 + price * 0.25 + len(rejected) * 5 + mp_risk * 7)
    if p1_score >= 62:
        leads.append(_lead(
            now, "P1", 3, cu, name, trader, sector, pair, product, "pricing_defense",
            p1_score, 0.72 + min(mp_risk * 0.04, 0.16),
            f"{name}: proteger flujo y precio antes de la proxima cotizacion.",
            f"Volumen {total_volume:,.0f} USD, sensibilidad {int(price)}/100, rechazos recientes {len(rejected)}, MarketPulse riesgo {mp_risk}.",
            "Preparar rango conservador, justificar spread con MarketPulse y contactar hoy.",
            [m.get("id") for m in mp[:3]],
        ))

    forward_mix = _num(product_mix.get("Forward"), 0)
    p2_score = min(100, 30 + soph * 0.45 + mp_opp * 8 + (25 - min(forward_mix, 25)) * 0.7 + (10 if product in {"Forward", "NDF", "Swap"} else 0))
    if p2_score >= 60:
        leads.append(_lead(
            now, "P2", 2, cu, name, trader, sector, pair, product, "hedge_cross_sell",
            p2_score, 0.68 + min(mp_opp * 0.05, 0.18),
            f"{name}: oportunidad de conversacion de cobertura.",
            f"Sofisticacion {int(soph)}/100, mix Forward {forward_mix:.0f}%, senales externas de oportunidad {mp_opp}.",
            "Abrir escenario Forward/NDF y conectar la propuesta con el contexto externo.",
            [m.get("id") for m in mp[:3]],
        ))

    p3_score = min(100, 36 + max(0, 70 - acceptance) * 0.45 + max(0, 8 - tx) * 4 + urg * 0.12 + rel * 0.08)
    if p3_score >= 58:
        leads.append(_lead(
            now, "P3", 1, cu, name, trader, sector, pair, product, "reactivation",
            p3_score, 0.62,
            f"{name}: lead de reactivacion o seguimiento comercial.",
            f"Aceptacion {acceptance:.0f}%, transacciones {tx:.0f}, urgencia {int(urg)}/100, relacion {int(rel)}/100.",
            "Enviar mensaje corto con nivel indicativo y una pregunta de timing.",
            [m.get("id") for m in mp[:2]],
        ))

    return leads


def _lead(generated, priority, rank, cu, name, trader, sector, pair, product, lead_type,
          score, confidence, summary, rationale, action, marketpulse_ids):
    return {
        "id": f"TS-{abs(hash((cu, priority, lead_type, generated))) % 10_000_000}",
        "generatedAt": generated,
        "priority": priority,
        "priorityRank": rank,
        "cu": cu,
        "clientName": name,
        "trader": trader,
        "sector": sector,
        "pair": pair,
        "product": product,
        "leadType": lead_type,
        "score": round(float(score), 1),
        "confidence": round(min(0.95, max(0.1, float(confidence))), 2),
        "summary": summary,
        "rationale": rationale,
        "recommendedAction": action,
        "marketPulseIds": [x for x in marketpulse_ids if x],
        "icon": "target" if priority == "P1" else "layers" if priority == "P2" else "refresh",
        "tone": "var(--reject)" if priority == "P1" else "var(--blue)" if priority == "P2" else "var(--green-700)",
    }


def _rule_summary(leads):
    if not leads:
        return "Sin leads comerciales activos con el libro visible."
    counts = {p: len([x for x in leads if x["priority"] == p]) for p in ("P1", "P2", "P3")}
    top = leads[0]
    return (
        f"- P1 defensa/pricing: {counts['P1']} clientes.\n"
        f"- P2 cross-sell/cobertura: {counts['P2']} clientes.\n"
        f"- P3 reactivacion: {counts['P3']} clientes.\n"
        f"- Primer foco: {top['clientName']} — {top['recommendedAction']}"
    )


def _call_ollama(prompt: str) -> str | None:
    payload = {
        "model": model_name(),
        "stream": False,
        "think": False,
        "options": {"temperature": 0.22, "num_predict": 460},
        "messages": [
            {"role": "system", "content": "Responde en espanol, Markdown limpio, tono ejecutivo comercial."},
            {"role": "user", "content": "/no_think\n" + prompt + "\n/no_think"},
        ],
    }
    data = _http_post_json(chat_endpoint(), payload, timeout=AI_TIMEOUT)
    message = ((data or {}).get("message") or {})
    return (message.get("content") or "").strip() or None


def _call_groq(prompt: str) -> str | None:
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        return None
    model = os.environ.get("GROQ_MODEL") or os.environ.get("HE_LOCAL_AI_MODEL") or os.environ.get("KYO_LOCAL_AI_MODEL") or "llama-3.3-70b-versatile"
    payload = {
        "model": model,
        "temperature": 0.22,
        "max_tokens": 420,
        "messages": [
            {"role": "system", "content": "Responde en espanol, Markdown limpio, tono ejecutivo comercial."},
            {"role": "user", "content": prompt},
        ],
    }
    data = _http_post_json(
        "https://api.groq.com/openai/v1/chat/completions",
        payload,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        return data["choices"][0]["message"]["content"].strip()
    except Exception:
        return None


def _http_post_json(url: str, payload: dict, headers: dict | None = None, timeout: int = 16) -> dict | None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    hdrs = {"Content-Type": "application/json"}
    hdrs.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=hdrs, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except Exception:
        return None


def _ai_provider_name() -> str:
    return provider_name()


def _num(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except Exception:
        return default

