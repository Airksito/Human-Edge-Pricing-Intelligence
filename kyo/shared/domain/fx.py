"""Convenciones y matemáticas canónicas para cotizaciones FX Spot.

La unidad interna es siempre USD por una unidad de divisa. La interfaz puede
mostrar la convención de mercado (por ejemplo USD/JPY) sin cambiar la economía
del spread, expresado como ROF PEN por USD en puntos base.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re


@dataclass(frozen=True)
class CurrencyConvention:
    currency: str
    pair: str
    direct: bool
    decimals: int
    label: str


_CONVENTIONS = (
    CurrencyConvention("EUR", "EUR/USD", True, 4, "Euro"),
    CurrencyConvention("GBP", "GBP/USD", True, 4, "Libra esterlina"),
    CurrencyConvention("JPY", "USD/JPY", False, 4, "Yen japonés"),
    CurrencyConvention("CHF", "USD/CHF", False, 4, "Franco suizo"),
    CurrencyConvention("BRL", "USD/BRL", False, 4, "Real brasileño"),
    CurrencyConvention("CAD", "USD/CAD", False, 4, "Dólar canadiense"),
    CurrencyConvention("AUD", "AUD/USD", True, 4, "Dólar australiano"),
    CurrencyConvention("CLP", "USD/CLP", False, 4, "Peso chileno"),
    CurrencyConvention("COP", "USD/COP", False, 4, "Peso colombiano"),
    CurrencyConvention("MXN", "USD/MXN", False, 4, "Peso mexicano"),
    CurrencyConvention("CNY", "USD/CNY", False, 4, "Yuan chino"),
)

CURRENCY_CONVENTIONS = {item.currency: item for item in _CONVENTIONS}
PAIR_TO_CURRENCY = {item.pair: item.currency for item in _CONVENTIONS}
SUPPORTED_DIVISA_CURRENCIES = tuple(item.currency for item in _CONVENTIONS)


def finite_positive(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def finite_nonnegative(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def currency_code(value) -> str:
    """Extrae la moneda ISO desde ``15 - EUR``, ``EUR/USD`` o ``USD/JPY``."""
    raw = str(value or "").strip().upper().replace("-", "/")
    if raw in ("USD", "USD/PEN", "USDPEN"):
        return "USD"
    if raw in PAIR_TO_CURRENCY:
        return PAIR_TO_CURRENCY[raw]
    for token in raw.split("/"):
        if token in CURRENCY_CONVENTIONS:
            return token
    match = re.search(r"(?:^|[^A-Z])([A-Z]{3})\s*$", raw)
    candidate = match.group(1) if match else raw[:3]
    return candidate if candidate in CURRENCY_CONVENTIONS else "USD"


def convention(value) -> CurrencyConvention | None:
    return CURRENCY_CONVENTIONS.get(currency_code(value))


def market_pair(value) -> str:
    item = convention(value)
    return item.pair if item else "USD/PEN"


def quote_convention(value) -> str:
    item = convention(value)
    if not item:
        return "pen_per_usd"
    return "usd_per_div" if item.direct else "div_per_usd"


def is_divisa(value, product: str = "Spot") -> bool:
    return str(product or "Spot").strip().lower() == "spot" and currency_code(value) != "USD"


def canonical_from_display(rate, value) -> float | None:
    """Convierte la convención visible a USD por unidad de divisa."""
    number = finite_positive(rate)
    item = convention(value)
    if number is None or item is None:
        return None
    return number if item.direct else 1.0 / number


def display_from_canonical(rate, value) -> float | None:
    number = finite_positive(rate)
    item = convention(value)
    if number is None or item is None:
        return None
    return number if item.direct else 1.0 / number


def infer_canonical_rate(raw_rate, value, client_canonical=None) -> tuple[float | None, str]:
    """Normaliza históricos que alternan tasa directa y recíproca por fila.

    Cuando existe el TC cliente derivado de los volúmenes, elige entre el valor
    crudo y su recíproco por distancia logarítmica. Sin esa referencia respeta
    la convención de mercado configurada.
    """
    raw = finite_positive(raw_rate)
    if raw is None:
        return None, "invalid"
    client = finite_positive(client_canonical)
    if client is None:
        direct = canonical_from_display(raw, value)
        return direct, quote_convention(value)
    candidates = ((raw, "usd_per_div"), (1.0 / raw, "div_per_usd"))
    chosen = min(candidates, key=lambda item: abs(math.log(item[0] / client)))
    return chosen


def economic_spread_bps(rof_pen, volume_usd) -> float | None:
    rof = finite_nonnegative(rof_pen)
    volume = finite_positive(volume_usd)
    if rof is None or volume is None:
        return None
    return rof / volume * 10_000.0


def client_rate_from_spread(desk_rate_canonical, spread_bps, usd_pen, side) -> float:
    desk = finite_positive(desk_rate_canonical)
    spread = finite_nonnegative(spread_bps)
    pen = finite_positive(usd_pen)
    if desk is None or spread is None or pen is None:
        raise ValueError("TC TR, spread y USD/PEN deben ser positivos.")
    margin = spread / (10_000.0 * pen)
    if not 0 <= margin < 1:
        raise ValueError("El spread no produce un TC válido para la referencia USD/PEN.")
    if str(side or "").strip().lower().startswith("v"):
        return desk / (1.0 - margin)
    return desk / (1.0 + margin)


def spread_from_rates(client_rate_canonical, desk_rate_canonical, usd_pen) -> float:
    client = finite_positive(client_rate_canonical)
    desk = finite_positive(desk_rate_canonical)
    pen = finite_positive(usd_pen)
    if client is None or desk is None or pen is None:
        raise ValueError("Los tipos de cambio deben ser positivos.")
    return abs(client - desk) / client * pen * 10_000.0


def quote_amounts(*, client_rate_canonical, spread_bps, volume_usd=None,
                  volume_div=None, volume_basis="USD") -> dict:
    rate = finite_positive(client_rate_canonical)
    spread = finite_nonnegative(spread_bps)
    if rate is None or spread is None:
        raise ValueError("TC cliente y spread deben ser positivos.")
    basis = str(volume_basis or "USD").strip().upper()
    if basis == "DIV":
        div = finite_positive(volume_div)
        if div is None:
            raise ValueError("Volumen DIV debe ser positivo.")
        usd = div * rate
    else:
        usd = finite_positive(volume_usd)
        if usd is None:
            raise ValueError("Volumen USD debe ser positivo.")
        div = usd / rate
        basis = "USD"
    return {
        "volume_usd": usd,
        "volume_div": div,
        "volume_basis": basis,
        "rof_pen": usd * spread / 10_000.0,
    }


def currency_options() -> list[dict]:
    return [
        {
            "currency": item.currency,
            "pair": item.pair,
            "quoteConvention": "usd_per_div" if item.direct else "div_per_usd",
            "decimals": item.decimals,
            "label": item.label,
        }
        for item in _CONVENTIONS
    ]
