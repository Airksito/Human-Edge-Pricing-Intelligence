"""Análisis de notas del cliente para pre-cargar una cotización.

Este caso de uso convierte las notas libres del trader (más los scores y las
estadísticas del perfil) en un conjunto de valores estructurados que deben
sugerirse automáticamente al abrir el cotizador: producto, dirección, canal,
spread sugerido, sensibilidad al precio, competidores y ventana horaria.

La extracción es determinista y no depende de la red (se prueba con unit tests).
La IA local, cuando está lista, sólo enriquece/afina el resultado base; nunca es
requisito para obtener sugerencias.
"""

from __future__ import annotations

import re
from typing import Any

# Catálogos alineados con el frontend (web/data.js).
PRODUCTS = ["Spot", "Forward", "Swap", "NDF"]
CHANNELS = ["Mesa de dinero", "Plataforma FX", "Teléfono", "Banca relacional"]

# Bancos de la plaza que suelen aparecer como competencia en las notas.
_COMPETITORS = {
    "bcp": "BCP", "credito": "BCP", "crédito": "BCP",
    "bbva": "BBVA", "continental": "BBVA",
    "scotia": "Scotiabank", "scotiabank": "Scotiabank",
    "interbank": "Interbank",
    "banbif": "BanBif", "pichincha": "Pichincha",
    "citi": "Citibank", "citibank": "Citibank",
    "santander": "Santander", "gnb": "GNB", "comercio": "Banco de Comercio",
}

_PRODUCT_PATTERNS = [
    ("Forward", r"\bforwards?\b|\bfwd\b|\bseguro de cambio\b"),
    ("NDF", r"\bndf\b|\bnon[- ]?deliverable\b"),
    ("Swap", r"\bswaps?\b"),
    ("Spot", r"\bspot\b|\bcontado\b"),
]

_CHANNEL_PATTERNS = [
    ("Plataforma FX", r"\bplataforma\b|\bportal\b|\bfx\s*online\b|\bweb\b|\bapp\b|\bself[- ]?service\b"),
    ("Teléfono", r"\btel[eé]fono\b|\bllama(?:da|r|n)?\b|\bcelular\b|\bwhats?app\b"),
    ("Banca relacional", r"\bbanca relacional\b|\bejecutiv[oa]\b|\bsectorista\b|\brelacion(?:al|amiento)\b"),
    ("Mesa de dinero", r"\bmesa\b|\btrader\b|\bdealer\b"),
]

_MORNING = r"\b(temprano|primera hora|apertura|ma[ñn]ana|am|9\s*am|10\s*am|antes del? mediod[ií]a)\b"
_AFTERNOON = r"\b(tarde|cierre|fixing|fin del? d[ií]a|pm|3\s*pm|4\s*pm|despu[eé]s del? mediod[ií]a)\b"


def _texts(notes: list[dict]) -> str:
    """Concatena el texto de todas las notas en una sola cadena en minúsculas."""
    parts = []
    for n in notes or []:
        t = (n.get("text") or "").strip()
        if t:
            parts.append(t)
    return "\n".join(parts)


def _all_tags(notes: list[dict]) -> list[str]:
    tags: list[str] = []
    for n in notes or []:
        for t in n.get("tags") or []:
            if t:
                tags.append(str(t))
    return tags


def _num(value: Any) -> float | None:
    try:
        f = float(str(value).replace(",", "."))
        return f if f == f else None  # descarta NaN
    except (TypeError, ValueError):
        return None


def _score(scores: dict, key: str) -> float | None:
    v = _num((scores or {}).get(key))
    return v


def _first_match_label(text: str, patterns: list[tuple[str, str]]) -> str | None:
    for label, pattern in patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return label
    return None


def _detect_direction(text: str) -> str | None:
    """Compra/Venta según el verbo dominante en las notas (el más reciente/frecuente)."""
    buys = len(re.findall(r"\bcompr(?:a|as|ó|o|ar|ando)\b|\bimporta(?:dor|ción|cion)?\b|\bpaga\b", text, re.IGNORECASE))
    sells = len(re.findall(r"\bvend(?:e|es|ió|io|er|iendo)\b|\bventa\b|\bexporta(?:dor|ción|cion)?\b|\brecibe d[oó]lares\b", text, re.IGNORECASE))
    if buys == 0 and sells == 0:
        return None
    return "Compra" if buys >= sells else "Venta"


def _detect_competitors(text: str) -> list[str]:
    found: list[str] = []
    low = text.lower()
    for token, name in _COMPETITORS.items():
        if re.search(r"\b" + re.escape(token) + r"\b", low) and name not in found:
            found.append(name)
    return found


def _detect_spread_hints(text: str) -> dict[str, float]:
    """Números de spread mencionados: propio (bps) y del competidor."""
    out: dict[str, float] = {}
    # spread propio: "spread 12", "a 15 bps", "15 puntos"
    m = re.search(r"\b(?:spread|a|en|de)\s*(\d{1,3}(?:[.,]\d+)?)\s*(?:bps|bp|puntos?|pips?)\b", text, re.IGNORECASE)
    if m:
        n = _num(m.group(1))
        if n is not None and n > 0:
            out["spread"] = n
    # competidor: "se fue con BCP a 10", "BBVA le dio 8 bps"
    m = re.search(r"(?:con|contra|se fue con|le dio|ofreci[oó])\s+[a-záéíóúñ .]*?(\d{1,3}(?:[.,]\d+)?)\s*(?:bps|bp|puntos?)?", text, re.IGNORECASE)
    if m:
        n = _num(m.group(1))
        if n is not None and 0 < n <= 300:
            out["competidor"] = n
    return out


def _sensitivity(price_score: float | None, tags: list[str], text: str) -> str:
    """Sensibilidad al precio: alta / media / baja."""
    price_flag = ("Precio" in tags) or ("Competencia" in tags) or bool(
        re.search(r"\bcompet|\bmejor precio\b|\bcaro\b|\bajusta(?:r|do)\b|\bafina(?:r)?\b|\bpreci[oa]\b", text, re.IGNORECASE)
    )
    if price_score is not None:
        if price_score >= 70 or price_flag:
            return "alta"
        if price_score >= 45:
            return "media"
        return "baja"
    return "alta" if price_flag else "media"


def _suggested_spread(stats: dict, sensitivity: str, hints: dict[str, float]) -> tuple[float | None, str]:
    """Spread sugerido y su racional, respetando el rango del perfil.

    - Sensibilidad ALTA → cerca de la mediana histórica (competitivo).
    - Sensibilidad MEDIA → punto medio entre mediana y umbral.
    - Sensibilidad BAJA → se puede empujar hacia (por debajo de) el umbral.
    Si hay competidor citado, no proponer por encima de él.
    """
    median = _num((stats or {}).get("medianAccepted"))
    threshold = _num((stats or {}).get("spreadThreshold"))
    if median is None:
        return None, "Sin mediana histórica para anclar el spread."
    if threshold is None or threshold <= median:
        threshold = median + 4.0

    if sensitivity == "alta":
        value = median
        why = "Cliente sensible al precio: anclar a la mediana histórica para no perder la operación."
    elif sensitivity == "baja":
        value = median + (threshold - median) * 0.75
        why = "Baja sensibilidad: hay margen para acercarse al umbral sin gatillar rechazo."
    else:
        value = median + (threshold - median) * 0.4
        why = "Sensibilidad media: punto intermedio entre mediana y umbral."

    competitor = hints.get("competidor")
    if competitor is not None and competitor < value:
        value = competitor
        why = f"Igualar el precio del competidor citado ({competitor:g} bps) para retener al cliente."

    # Nunca sugerir por encima del umbral de rechazo.
    value = min(value, threshold)
    return round(float(value), 1), why


def _urgency(tags: list[str], urg_score: float | None, text: str) -> str | None:
    if "Urgencia" in tags or re.search(r"\burgente\b|\bhoy mismo\b|\bcuanto antes\b|\binmediat", text, re.IGNORECASE):
        return "Alta"
    if urg_score is not None and urg_score >= 65:
        return "Alta"
    if urg_score is not None and urg_score <= 30:
        return "Baja"
    return None


def _time_window(text: str) -> str | None:
    has_morning = bool(re.search(_MORNING, text, re.IGNORECASE))
    has_afternoon = bool(re.search(_AFTERNOON, text, re.IGNORECASE))
    if has_morning and not has_afternoon:
        return "Mañana"
    if has_afternoon and not has_morning:
        return "Tarde / cierre"
    return None


def derive_quote_autofill(notes: list[dict], scores: dict | None = None,
                          stats: dict | None = None) -> dict[str, Any]:
    """Devuelve los campos que deberían pre-cargarse al cotizar.

    Estructura:
        {
          "fields": {producto, moneda, tipo, canal, spreadSugerido, urgencia},
          "signals": {sensibilidadPrecio, competidores[], ventanaHoraria, ...},
          "suggestions": [ {campo, valor, motivo, confianza} ],
          "confidence": "alta|media|baja",
        }
    """
    scores = scores or {}
    stats = stats or {}
    text = _texts(notes)
    tags = _all_tags(notes)

    fields: dict[str, Any] = {}
    suggestions: list[dict[str, Any]] = []

    def suggest(campo: str, valor: Any, motivo: str, confianza: str) -> None:
        if valor in (None, ""):
            return
        suggestions.append({"campo": campo, "valor": valor, "motivo": motivo, "confianza": confianza})

    # --- Producto ---
    prod = _first_match_label(text, _PRODUCT_PATTERNS)
    if prod:
        fields["producto"] = prod
        suggest("Producto", prod, "Mencionado explícitamente en las notas.", "alta")
    elif (stats.get("mainProduct") in PRODUCTS):
        fields["producto"] = stats["mainProduct"]
        suggest("Producto", stats["mainProduct"], "Producto más operado por el cliente.", "media")

    # --- Moneda ---
    pair = re.search(r"\b([A-Z]{3})\s*[/\-]\s*([A-Z]{3})\b", text)
    if pair:
        fields["moneda"] = f"{pair.group(1)}/{pair.group(2)}"
        suggest("Moneda", fields["moneda"], "Par citado en las notas.", "alta")
    elif stats.get("mainPair"):
        fields["moneda"] = stats["mainPair"]
        suggest("Moneda", stats["mainPair"], "Par más operado por el cliente.", "media")

    # --- Dirección (Compra/Venta) ---
    direction = _detect_direction(text)
    if direction:
        fields["tipo"] = direction
        suggest("Compra/Venta", direction, "Sesgo dominante en el comportamiento descrito.", "media")

    # --- Canal ---
    canal = _first_match_label(text, _CHANNEL_PATTERNS)
    if canal:
        fields["canal"] = canal
        suggest("Canal", canal, "Canal preferido detectado en las notas.", "media")

    # --- Sensibilidad al precio + spread sugerido ---
    hints = _detect_spread_hints(text)
    sensitivity = _sensitivity(_score(scores, "price"), tags, text)
    spread_value, spread_why = _suggested_spread(stats, sensitivity, hints)
    if spread_value is not None:
        fields["spreadSugerido"] = spread_value
        suggest("Spread sugerido", f"{spread_value:g} bps", spread_why,
                "alta" if "competidor" in hints else "media")

    # --- Urgencia ---
    urgencia = _urgency(tags, _score(scores, "urg"), text)
    if urgencia:
        fields["urgencia"] = urgencia
        suggest("Urgencia", urgencia, "Señal de urgencia en las notas o el score.",
                "alta" if urgencia == "Alta" else "media")

    # --- Señales de contexto (no son campos del formulario, pero guían al trader) ---
    competitors = _detect_competitors(text)
    time_window = _time_window(text)
    signals: dict[str, Any] = {
        "sensibilidadPrecio": sensitivity,
        "competidores": competitors,
        "ventanaHoraria": time_window,
        "spreadCompetidor": hints.get("competidor"),
        "relacionFuerte": ("Relación" in tags) or ((_score(scores, "rel") or 0) >= 70),
        "aperturaProductos": ("Producto" in tags) or ((_score(scores, "soph") or 0) >= 60),
    }
    if competitors:
        suggest("Competencia", ", ".join(competitors),
                "Bancos citados como competencia — justificar el precio.", "alta")
    if time_window:
        suggest("Ventana horaria", time_window,
                "Momento del día preferido para contactar/cerrar.", "media")

    # Confianza global: cuántos campos duros salieron de texto explícito.
    hard = sum(1 for s in suggestions if s["confianza"] == "alta")
    confidence = "alta" if hard >= 3 else "media" if hard >= 1 or suggestions else "baja"

    return {
        "fields": fields,
        "signals": signals,
        "suggestions": suggestions,
        "confidence": confidence,
    }


def rule_based_summary(client_name: str, notes: list[dict], scores: dict | None,
                       autofill: dict | None = None) -> str | None:
    """Resumen determinista de las notas, orientado a la acción de cotizar."""
    notes = notes or []
    if not notes:
        return None
    scores = scores or {}
    autofill = autofill or derive_quote_autofill(notes, scores)
    signals = autofill.get("signals", {})
    fields = autofill.get("fields", {})

    parts: list[str] = [f"{client_name or 'El cliente'} tiene {len(notes)} nota(s) registradas."]

    sens = signals.get("sensibilidadPrecio")
    if sens == "alta":
        parts.append("Alta sensibilidad al precio: compara activamente y exige spreads competitivos.")
    elif sens == "baja":
        parts.append("Baja sensibilidad al precio: prioriza servicio y ejecución por sobre el spread.")

    if signals.get("competidores"):
        parts.append("Competencia citada: " + ", ".join(signals["competidores"]) + ".")
    if signals.get("relacionFuerte"):
        parts.append("La relación comercial es un activo — cuidar continuidad y confianza.")
    if signals.get("aperturaProductos"):
        parts.append("Muestra apetito por coberturas cuando se explica el beneficio.")
    if signals.get("ventanaHoraria"):
        parts.append(f"Prefiere operar en la {str(signals['ventanaHoraria']).lower()}.")

    if fields:
        pre = []
        if fields.get("producto"):      pre.append(f"producto {fields['producto']}")
        if fields.get("tipo"):          pre.append(fields["tipo"].lower())
        if fields.get("spreadSugerido"): pre.append(f"spread ~{fields['spreadSugerido']:g} bps")
        if fields.get("canal"):         pre.append(f"canal {fields['canal']}")
        if pre:
            parts.append("Al cotizar, pre-cargar: " + ", ".join(pre) + ".")

    return " ".join(parts)
