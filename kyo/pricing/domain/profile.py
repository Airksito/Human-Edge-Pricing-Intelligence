"""Semantica canonica de los perfiles consumidos por pricing.

Los perfiles pueden venir del DataFrame almacenado o del ``clientProfile`` de
una oferta. Esta frontera garantiza que ambos origenes tengan exactamente los
mismos dominios antes de construir la grilla, calcular probabilidades o formar
la firma de deduplicacion.
"""

from __future__ import annotations

import math


PROFILE_HISTORY_FIELDS = (
    "avg_spread", "median_spread", "min_spread", "max_spread", "spread_std",
)
PROFILE_SCORE_FIELDS = (
    "price_sensitivity_proxy",
    "urgency_proxy_score",
    "relationship_depth_score",
    "negotiation_proxy_score",
    "sophistication_score",
)
PROFILE_NUMERIC_DEFAULTS = {
    "total_transactions": 0.0,
    **{field: 3.0 for field in PROFILE_SCORE_FIELDS},
}


def canonical_text(value, default: str = "") -> str:
    result = str(value or "").strip()
    return result or default


def canonical_cu(value) -> str:
    """Conserva ceros a la izquierda y elimina solo espacios exteriores."""
    return canonical_text(value)


def optional_finite(value) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def normalise_profile(profile: dict | None) -> dict:
    """Devuelve un perfil canonico sin convertir ausencias en datos reales.

    Los spreads historicos son magnitudes no negativas, la cantidad de
    transacciones no puede ser negativa y los cinco scores producidos por el
    perfilador pertenecen al dominio cerrado [1, 5]. Un valor invalido se
    omite para activar el default o la cascada de benchmark ya existente.
    """
    data = dict(profile) if isinstance(profile, dict) else {}

    if "cu" in data:
        cu = canonical_cu(data.get("cu"))
        if cu:
            data["cu"] = cu
        else:
            data.pop("cu", None)

    if "client_segment" in data:
        # El motor compara el segmento sin distinguir mayusculas. Guardar esa
        # misma forma evita firmas diferentes para perfiles equivalentes.
        segment = canonical_text(data.get("client_segment")).casefold()
        if segment:
            data["client_segment"] = segment
        else:
            data.pop("client_segment", None)

    for field in PROFILE_HISTORY_FIELDS:
        parsed = optional_finite(data.get(field))
        if parsed is None or parsed < 0:
            data.pop(field, None)
        else:
            data[field] = parsed

    transactions = optional_finite(data.get("total_transactions"))
    if transactions is None or transactions < 0:
        data.pop("total_transactions", None)
    else:
        data["total_transactions"] = transactions

    for field in PROFILE_SCORE_FIELDS:
        parsed = optional_finite(data.get(field))
        if parsed is None or not 1.0 <= parsed <= 5.0:
            data.pop(field, None)
        else:
            data[field] = parsed

    median = data.get("median_spread")
    minimum = data.get("min_spread")
    maximum = data.get("max_spread")
    if minimum is not None and maximum is not None and minimum > maximum:
        # No se puede saber cual extremo es confiable. Ignorar ambos evita una
        # grilla invertida conservando la mediana para la cascada.
        data.pop("min_spread", None)
        data.pop("max_spread", None)
    else:
        average = data.get("avg_spread")
        if average is not None and minimum is not None and minimum > average:
            data.pop("avg_spread", None)
        if average is not None and maximum is not None and average > maximum:
            data.pop("avg_spread", None)
        if median is not None and minimum is not None and minimum > median:
            data.pop("min_spread", None)
        if median is not None and maximum is not None and median > maximum:
            data.pop("max_spread", None)

    return data
