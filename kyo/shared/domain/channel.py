"""Canal de atención: normalización compartida para los universos comerciales.

La selección general del libro continúa usando Mesa de Dinero por defecto.
El orquestador arma aparte el universo multimoneda: conserva íntegra la
selección del trader —incluidas sus Divisas— y le suma las Divisas del canal
OA, que es la mesa operativa de esas filas en el detalle Empresa.
Mantener la clasificación aquí evita comparar aliases incompatibles entre la
limpieza, los filtros y la calibración de aceptación.
"""

from __future__ import annotations

import re
import unicodedata


CHANNEL_GROUP_LABELS = {
    "mesa": "Mesa de dinero",
    "banca_negocio": "Banca negocio",
    "electronico": "Canal electrónico",
    "agencia": "Tienda / agencia",
    "telefonico": "Canal telefónico",
    "otros": "Otros canales",
    "sin_canal": "Sin canal",
    "todos": "Todos los canales",
}


def channel_key(value: object) -> str:
    """Normaliza a mayusculas sin acentos ni signos, para comparar tokens."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^A-Za-z0-9]+", " ", text).strip().upper()
    return re.sub(r"\s+", " ", text)


def is_mesa_channel(value: object) -> bool:
    """True si el canal corresponde a la mesa de dinero.

    Se compara por tokens y no por igualdad exacta: los libros escriben este
    campo de formas distintas —``MD``, ``Mesa``, ``Mesa de dinero``,
    ``MD - Mesa``— y exigir una sola forma descartaba en silencio libros
    enteros. Ningun otro canal del libro (digital, tienda, app, banca
    telefonica, sucursal) contiene estos tokens.
    """
    tokens = set(channel_key(value).split())
    return bool(tokens & {"MD", "MESA"})


def channel_group(value: object) -> str:
    """Agrupa las variantes libres del libro en opciones estables de UI."""
    key = channel_key(value)
    tokens = set(key.split())
    if not key:
        return "sin_canal"
    if is_mesa_channel(key):
        return "mesa"
    if {"BANCA", "NEGOCIO"}.issubset(tokens):
        return "banca_negocio"
    if tokens & {"DIGITAL", "APP", "WEB", "INTERNET", "ELECTRONICO", "ELECTRONICA", "CE"}:
        return "electronico"
    if tokens & {"TIENDA", "AGENCIA", "SUCURSAL", "OFICINA"}:
        return "agencia"
    if tokens & {"TELEFONO", "TELEFONICO", "TELEFONICA", "CALL", "CONTACT"}:
        return "telefonico"
    return "otros"


def normalize_channel_selection(values: object) -> set[str]:
    """Valida la selección del consolidador; vacío conserva el histórico MD."""
    if values is None:
        return {"mesa"}
    if isinstance(values, str):
        candidates = [values]
    else:
        candidates = list(values)
    aliases = {
        "md": "mesa", "mesa de dinero": "mesa",
        "banca negocio": "banca_negocio",
        "canal electronico": "electronico", "digital": "electronico",
        "tienda": "agencia", "sucursal": "agencia",
        "telefonica": "telefonico",
        "otro": "otros", "all": "todos", "*": "todos",
    }
    selected: set[str] = set()
    for value in candidates:
        raw = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
        friendly = channel_key(value).lower()
        key = aliases.get(friendly, raw)
        if key not in CHANNEL_GROUP_LABELS:
            raise ValueError(f"Canal no válido: {value}.")
        selected.add(key)
    return selected or {"mesa"}


def channel_matches_selection(value: object, selected: object) -> bool:
    groups = normalize_channel_selection(selected)
    return "todos" in groups or channel_group(value) in groups


def channel_display(value: object) -> str:
    """Etiqueta canónica para filtros y exportaciones, sin perder 'Otros'."""
    group = channel_group(value)
    if group == "otros":
        return str(value or "").strip() or CHANNEL_GROUP_LABELS[group]
    return CHANNEL_GROUP_LABELS[group]


def is_explicitly_other_channel(value: object) -> bool:
    """True solo si el canal esta declarado y no es mesa.

    Un canal vacio no es una negacion: las cotizaciones cargadas a mano suelen
    omitirlo, y descartarlas perderia justamente la evidencia de aceptacion que
    el modelo necesita. Solo se excluye lo que dice explicitamente otra cosa.
    """
    return bool(channel_key(value)) and not is_mesa_channel(value)
