"""Políticas del dominio de pricing."""

from __future__ import annotations

import math

from kyo import settings as config
from kyo.pricing.domain.profile import normalise_profile

SPREAD_CANDIDATES = (5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 70, 80)

# Pasos "redondos" que un trader reconoce. Un cliente de rango 3,800 bps
# redondeado a 0.5 produce 3487.5: precisión que los datos no respaldan.
# Todos son enteros y divisores de una escala entera: la mesa cotiza en bps
# enteros, así que la grilla nunca debe ofrecer medios puntos.
GRID_STEPS = (1.0, 5.0, 10.0, 25.0, 50.0, 100.0, 250.0, 500.0, 1000.0)


def _grid_step(values) -> float:
    """Mayor paso redondo que no colapse los puntos de la grilla.

    La condición es ``s <= raw``. Elegir el primer ``s >= raw`` agranda el paso
    por encima de la separación disponible y colapsa 13 candidatos en 7.
    """
    finite = sorted(float(v) for v in values)
    if len(finite) < 2:
        return GRID_STEPS[0]
    raw = (finite[-1] - finite[0]) / (len(finite) - 1)
    if raw <= 0:
        return GRID_STEPS[0]
    return max([step for step in GRID_STEPS if step <= raw], default=GRID_STEPS[0])


def _round_grid(values) -> tuple[float, ...]:
    """Redondea a un paso adaptativo, acota a [piso, techo], ordena y dedup.

    El orden importa: el piso y el techo se aplican DESPUÉS de redondear. Al
    revés, un cliente con ``lo = 3`` y paso 1000 genera un candidato de 0 bps,
    que viola el piso.

    La grilla siempre sale en bps enteros: es la unidad en que la mesa cotiza.
    """
    values = [float(v) for v in values]
    if not values:
        return ()
    step = _grid_step(values)
    lo = math.ceil(config.SPREAD_FLOOR_BPS)
    hi = math.floor(config.SPREAD_CEIL_BPS)
    out = set()
    for v in values:
        rounded = round(v / step) * step
        out.add(float(max(lo, min(hi, round(rounded)))))
    return tuple(sorted(out))


def _linspace(lo: float, hi: float, n: int) -> list[float]:
    if n <= 1 or hi <= lo:
        return [lo]
    step = (hi - lo) / (n - 1)
    return [lo + step * i for i in range(n)]


def spread_candidates(profile: dict, benchmark: float | None) -> tuple[float, ...]:
    """Grilla de spreads candidatos adaptada al cliente.

    - >= SPREAD_HIST_MIN_TX transacciones: rango derivado del historial propio
      (min/max/std), con margen para explorar arriba y abajo.
    - Menos transacciones: múltiplos del benchmark (0.5x..2.5x).
    - Sin perfil ni benchmark: SPREAD_CANDIDATES por defecto.
    """
    profile = normalise_profile(profile)
    n = config.SPREAD_GRID_POINTS
    try:
        total_tx = float(profile.get("total_transactions") or 0)
    except (TypeError, ValueError):
        total_tx = 0.0

    def _num(key):
        try:
            v = profile.get(key)
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None

    mn, mx, std = _num("min_spread"), _num("max_spread"), _num("spread_std")

    if total_tx >= config.SPREAD_HIST_MIN_TX and mn is not None and mx is not None and mx > 0:
        margin = (std or 0.0)
        lo = mn - margin
        hi = mx + margin
        if hi <= lo:
            hi = lo + max(1.0, lo * 0.5)
        return _round_grid(_linspace(lo, hi, n))

    if benchmark and float(benchmark) > 0:
        b = float(benchmark)
        return _round_grid(_linspace(b * 0.5, b * 2.5, n))

    return SPREAD_CANDIDATES
