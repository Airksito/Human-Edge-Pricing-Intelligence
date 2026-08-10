"""Normalizacion de datos de contacto compartidos entre modulos.

El telefono se guarda tal como lo escribio el trader (formato local peruano,
prefijo internacional, anexos) tras validar que sea un numero plausible: la
mesa marca desde la UI y un formato canonico impuesto haria perder el anexo.
"""

from __future__ import annotations

import re

# Digitos con separadores habituales y prefijo internacional o codigo de area
# entre parentesis al inicio.
PHONE_RE = re.compile(r"^[+(]?[0-9][0-9 ()./+-]{5,29}$")
PHONE_MAX_LENGTH = 40
MIN_DIGITS = 6


class InvalidPhone(ValueError):
    """El texto recibido no es un numero de contacto utilizable."""


def normalize_phone(value, *, field: str = "phone") -> str | None:
    """Devuelve el telefono saneado, o None cuando no hay valor."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise InvalidPhone(f"{field} debe ser texto")
    text = value.strip()
    if not text:
        return None
    if len(text) > PHONE_MAX_LENGTH:
        raise InvalidPhone(f"{field} excede {PHONE_MAX_LENGTH} caracteres")
    if len(re.sub(r"\D", "", text)) < MIN_DIGITS or not PHONE_RE.fullmatch(text):
        raise InvalidPhone(f"{field} no es un numero de contacto valido")
    return text
