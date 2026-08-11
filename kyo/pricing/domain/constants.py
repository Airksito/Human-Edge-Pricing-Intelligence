"""Políticas del dominio de pricing."""

from __future__ import annotations

import math

from kyo import settings as config
from kyo.pricing.domain.profile import normalise_profile

SPREAD_CANDIDATES = (5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 70, 80)

def _round_grid(values, floor: float | None = None) -> tuple[float, ...]:
    """Redondea al bps entero más cercano, acota a [piso, techo], ordena y dedup.

    El bps entero es la unidad en que cotiza la mesa, y es también la máxima
    resolución disponible: no se agrupa a pasos más gruesos (5, 25, 250...).
    Agrupar restaba precisión donde más se trabaja — un cliente de rango
    90–160 bps quedaba clavado a múltiplos de 5 y el recomendado solo podía
    caer ahí. El entero ya elimina la precisión falsa (3487.5) sin ese costo.

    El orden importa: el piso y el techo se aplican DESPUÉS de redondear. Al
    revés, un cliente con ``lo = 3`` generaba un candidato bajo el piso.
    """
    values = [float(v) for v in values]
    if not values:
        return ()
    client_floor = (
        float(floor)
        if floor is not None and math.isfinite(float(floor)) and float(floor) > 0
        else 0.0
    )
    hi = math.floor(config.SPREAD_CEIL_BPS)
    lo = min(hi, math.ceil(max(config.SPREAD_FLOOR_BPS, client_floor)))
    out = {float(max(lo, min(hi, round(v)))) for v in values}
    return tuple(sorted(out))


def _linspace(lo: float, hi: float, n: int) -> list[float]:
    if n <= 1 or hi <= lo:
        return [lo]
    step = (hi - lo) / (n - 1)
    return [lo + step * i for i in range(n)]


def spread_candidates(profile: dict, benchmark: float | None,
                      band: tuple[float, float] | None = None) -> tuple[float, ...]:
    """Grilla de spreads candidatos adaptada al cliente.

    - Con ``band``: rango del régimen reciente del cliente, que la capa de
      aplicación calcula sobre la historia ponderada por recencia. Tiene
      prioridad sobre el min/max histórico porque un cliente que se abrió ya
      abandonó la parte baja de su historia: sugerir ahí sería regalar precio.
    - >= SPREAD_HIST_MIN_TX transacciones: rango derivado del historial propio
      (min/max/std), con margen para explorar arriba y abajo.
    - Menos transacciones: múltiplos del benchmark (0.5x..2.5x).
    - Sin perfil ni benchmark: SPREAD_CANDIDATES por defecto.

    El dominio no calcula la banda —eso exige el DataFrame ponderado, que vive
    en application— pero sí decide qué hacer con ella.
    """
    profile = normalise_profile(profile)
    n = config.SPREAD_GRID_POINTS

    def _num(key):
        try:
            v = profile.get(key)
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None

    mn, mx, std = _num("min_spread"), _num("max_spread"), _num("spread_std")
    historical_floor = mn if mn is not None and math.isfinite(mn) and mn > 0 else None

    if band is not None:
        low, high = band
        if all(isinstance(v, (int, float)) and math.isfinite(v) for v in (low, high)) \
                and 0 < low < high:
            margin = float(config.BAND_EXPLORE_MARGIN)
            return _round_grid(
                _linspace(low * (1 - margin), high * (1 + margin), n),
                floor=historical_floor,
            )
    try:
        total_tx = float(profile.get("total_transactions") or 0)
    except (TypeError, ValueError):
        total_tx = 0.0

    if total_tx >= config.SPREAD_HIST_MIN_TX and mn is not None and mx is not None and mx > 0:
        margin = (std or 0.0)
        lo = mn
        hi = mx + margin
        if hi <= lo:
            hi = lo + max(1.0, lo * 0.5)
        return _round_grid(_linspace(lo, hi, n), floor=historical_floor)

    if benchmark and float(benchmark) > 0:
        b = float(benchmark)
        return _round_grid(
            _linspace(b * 0.5, b * 2.5, n), floor=historical_floor,
        )

    return SPREAD_CANDIDATES
