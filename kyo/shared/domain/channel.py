"""Canal de atencion: que operaciones cuentan como cotizadas en mesa.

Lo usan dos contextos —la limpieza del libro y la calibracion de aceptacion—
asi que vive en shared/domain. El cotizador debe mirar solo lo cotizado en
mesa: un spread de canal digital o de tienda responde a una politica de precio
distinta y contaminaria tanto el benchmark como la probabilidad de aceptacion.
"""

from __future__ import annotations

import re
import unicodedata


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


def is_explicitly_other_channel(value: object) -> bool:
    """True solo si el canal esta declarado y no es mesa.

    Un canal vacio no es una negacion: las cotizaciones cargadas a mano suelen
    omitirlo, y descartarlas perderia justamente la evidencia de aceptacion que
    el modelo necesita. Solo se excluye lo que dice explicitamente otra cosa.
    """
    return bool(channel_key(value)) and not is_mesa_channel(value)
