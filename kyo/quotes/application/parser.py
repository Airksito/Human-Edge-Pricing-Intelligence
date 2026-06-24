"""Convert a trader's free-text rejection into structured quote fields via the
local AI runtime. The JSON extraction is pure and unit-tested; the network call
is best-effort and never raises (the editable card is the quality gate)."""

from __future__ import annotations

import json
import re
import urllib.request

from kyo.ai.infrastructure.local_provider import chat_endpoint, model_name

ALLOWED = {
    "fecha", "cu", "cliente", "producto", "moneda", "tipo", "volumen_usd",
    "spread", "tc", "estado", "trader", "canal", "motivo_rechazo",
    "spread_competidor", "contraoferta", "notas",
}
AI_TIMEOUT = 30

_PROMPT = (
    "Eres un extractor. Del texto del trader devuelve SOLO un objeto JSON con las "
    "claves que puedas inferir (NUNCA inventes valores que no esten en el texto): "
    "cliente, cu, producto (Spot/Forward/NDF/Swap), moneda (ej. USD/PEN), tipo "
    "(Compra/Venta), volumen_usd (numero), spread (bps, numero), tc (tipo de cambio "
    "cotizado, numero), spread_competidor (numero), contraoferta (numero), "
    "motivo_rechazo, canal, notas, estado (Aceptada/Rechazada/Negociada). REGLAS: "
    "(1) cliente = la EMPRESA que pidio la cotizacion (suele abrir la frase); un "
    "banco competidor ('se fue con BCP/Interbank/Scotiabank a N') NUNCA es cliente: "
    "ese N es spread_competidor. (2) 'me rechazo'/'rechazo' → estado Rechazada; "
    "'acepto'/'cerro' → Aceptada; 'contraoferto'/'negociando' → Negociada. (3) un "
    "numero entre 2 y 6 con decimales (ej. 3.7, 3.715) es tc, NO spread; el spread "
    "va en bps (ej. 12, 15.5); si no se menciona spread, omite la clave. (4) '2M' o "
    "'2 millones' = volumen_usd 2000000. No incluyas explicaciones."
)


def extract_fields(raw_text: str) -> dict:
    """Parse the model's reply into known quote fields. Pure, no network."""
    out: dict = {}
    match = re.search(r"\{.*\}", raw_text or "", re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, dict):
                out = {k: v for k, v in data.items() if k in ALLOWED and v not in (None, "")}
        except (json.JSONDecodeError, ValueError):
            out = {}
    out.setdefault("estado", "Rechazada")
    return out


def _num(value: str) -> float | None:
    try:
        return float(str(value).replace(",", "."))
    except Exception:
        return None


def _rule_parse_quote_text(text: str) -> dict:
    """Deterministic extraction when the local model is unavailable."""
    raw = str(text or "").strip()
    low = raw.lower()
    out: dict = {}

    if re.search(r"\b(acept[oó]|acepto|cerr[oó]|cerro|tom[oó]|tomo)\b", low):
        out["estado"] = "Aceptada"
    elif re.search(r"\b(contraofert|negociando|negociad)\b", low):
        out["estado"] = "Negociada"
    else:
        out["estado"] = "Rechazada"

    if re.search(r"\bforward\b", low):
        out["producto"] = "Forward"
    elif re.search(r"\bndf\b", low):
        out["producto"] = "NDF"
    elif re.search(r"\bswap\b", low):
        out["producto"] = "Swap"
    elif re.search(r"\bspot\b", low):
        out["producto"] = "Spot"

    if re.search(r"\bventa|vende|vendio|vendió\b", low):
        out["tipo"] = "Venta"
    elif re.search(r"\bcompra|compro|compró\b", low):
        out["tipo"] = "Compra"

    pair = re.search(r"\b([A-Z]{3})\s*[/\-]\s*([A-Z]{3})\b", raw)
    if pair:
        out["moneda"] = f"{pair.group(1)}/{pair.group(2)}"

    vol = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:m|mm|mill[oó]n|millones)\b", low)
    if vol:
        n = _num(vol.group(1))
        if n is not None:
            out["volumen_usd"] = int(n * 1_000_000)
    else:
        vol = re.search(r"(?:usd|us\$|\$)\s*(\d[\d.,]*)", low)
        if vol:
            n = _num(vol.group(1).replace(".", ""))
            if n is not None:
                out["volumen_usd"] = n

    tc = re.search(r"\b([2-6][.,]\d{2,5})\b", low)
    if tc:
        out["tc"] = _num(tc.group(1))

    spread = re.search(r"\b(?:spread|a|en)\s*(\d+(?:[.,]\d+)?)\s*(?:bps|bp|puntos?)\b", low)
    if spread:
        n = _num(spread.group(1))
        if n is not None and not (2 <= n <= 6 and "." in str(n)):
            out["spread"] = n

    competitor = re.search(r"\b(?:con|contra|se fue con)\s+([a-zA-ZÁÉÍÓÚáéíóúñÑ .]+?)\s+a\s+(\d+(?:[.,]\d+)?)\s*(?:bps|bp)?\b", raw, re.IGNORECASE)
    if competitor:
        n = _num(competitor.group(2))
        if n is not None and n > 6:
            out["spread_competidor"] = n
            if out.get("spread") == n and "spread" not in low:
                out.pop("spread", None)
            out["motivo_rechazo"] = f"Mejor precio de {competitor.group(1).strip()}"

    if "motivo_rechazo" not in out and out["estado"] == "Rechazada":
        out["motivo_rechazo"] = "Precio/competencia" if re.search(r"\b(precio|compet|bcp|bbva|interbank|scotia)\b", low) else "No especificado"
    out["notas"] = raw[:240]
    return {k: v for k, v in out.items() if k in ALLOWED and v not in (None, "")}


def _clean_competitor_spread(fields: dict, text: str) -> dict:
    out = dict(fields or {})
    low = str(text or "").lower()
    if (
        out.get("spread") is not None
        and out.get("spread_competidor") is not None
        and _num(out.get("spread")) == _num(out.get("spread_competidor"))
        and "spread" not in low
    ):
        out.pop("spread", None)
    return out


def parse_quote_text(text: str) -> dict:
    """Best-effort: ask the local model, then extract fields. Never raises."""
    payload = {
        "model": model_name(),
        "stream": False,
        "think": False,
        "messages": [
            {"role": "system", "content": "/no_think\n" + _PROMPT},
            {"role": "user", "content": str(text or "")},
        ],
        "options": {"temperature": 0.1, "num_predict": 220},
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
        content = ((data.get("message") or {}).get("content") or "")
        fields = extract_fields(content)
        return _clean_competitor_spread({**_rule_parse_quote_text(text), **fields}, text)
    except Exception:
        return _clean_competitor_spread(_rule_parse_quote_text(text), text)

