"""Catálogo y vocabulario canónico del dominio de operaciones FX."""

COLUMN_MAP: dict[str, str] = {
    "fecha laboral": "fecha_laboral",
    "feclaboral": "fecha_laboral",
    "fecha": "fecha_laboral",
    "código único": "cu",
    "codigo unico": "cu",
    "codunico": "cu",
    "cu": "cu",
    "nombre cliente": "nombre_cliente",
    "nomcclie": "nombre_cliente",
    "cliente": "nombre_cliente",
    "producto": "producto",
    "moneda": "moneda",
    "tipo ope": "tipo_ope",
    "tipo_ope": "tipo_ope",
    "tipo op": "tipo_ope",
    "tipo_op": "tipo_ope",
    "volumen usd": "volumen_usd",
    "monto usd": "volumen_usd",
    "spread": "spread",
    "canal": "canal",
    "ticket": "ticket",
    "trader": "trader",
    "cartera actual": "cartera",
    "cartera": "cartera",
    "ejecutivo": "ejecutivo",
    "trader cartera actual": "cartera",
    "sectorista": "ejecutivo",
    "usd/pen": "usd_pen",
    "tc": "usd_pen",
    "tipo de cambio": "usd_pen",
    "usd/pentr": "usd_pen_tr",
    "level": "level",
    "level 2": "level2",
    "rof": "rof",
}

EXCLUDED_PRODUCTS = frozenset({"OPCIONES", "IRS", "NDF"})
PRODUCT_CATALOG = ("Spot", "Forward", "Swap", "TRADING")
PRODUCTS = ("Spot", "Forward", "Swap")
CHANNELS = ("Mesa de dinero", "Digital", "Telefónico")
TRADERS = ("Mesa FX",)
OPERATION_TYPES = ("Compra", "Venta")
