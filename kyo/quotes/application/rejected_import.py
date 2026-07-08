"""application/rejected_import.py — Excel/CSV de cotizaciones rechazadas → filas
de la tabla `quotes` (mismo destino que el formulario del perfil de cliente).

Formato esperado (ver plantilla /api/data/template?dataset=quotes):
Fecha, Hora, CU, Nombre Cliente, Producto, Moneda, Tipo Ope, Spread Cotizado,
Estado, Motivo Rechazo, Spread Competidor, Contraoferta, Volumen USD, Trader, Notas
"""

from __future__ import annotations
import unicodedata

import pandas as pd

from kyo.operations.application.ingest import load as ingest_load

_COLUMN_MAP = {
    "fecha": "fecha",
    "cu": "cu",
    "nombrecliente": "cliente",
    "producto": "producto",
    "moneda": "moneda",
    "tipoope": "tipo",
    "spreadcotizado": "spread",
    "estado": "estado",
    "motivorechazo": "motivo_rechazo",
    "spreadcompetidor": "spread_competidor",
    "contraoferta": "contraoferta",
    "volumenusd": "volumen_usd",
    "trader": "trader",
    "notas": "notas",
}
_NUMERIC = {"spread", "spread_competidor", "contraoferta", "volumen_usd"}
_TARGETS = set(_COLUMN_MAP.values())


def _norm(col) -> str:
    s = unicodedata.normalize("NFKD", str(col)).encode("ascii", "ignore").decode()
    return "".join(ch for ch in s.lower() if ch.isalnum())


def _is_blank(v) -> bool:
    return v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() in ("", "nan", "NaT")


def _fmt_cu(v) -> str:
    """Mismo criterio que clean.py: pandas infiere el CU como número en CSV
    con separador ';' y le come los ceros a la izquierda ('0465799' → 465799).
    Quita el '.0' de flotantes y rellena a 7 dígitos (formato bancario peruano)."""
    s = str(v).strip()
    if s.endswith(".0"):
        s = s[:-2]
    if s.isdigit() and len(s) < 7:
        s = s.zfill(7)
    return s


def parse_rejected_quotes(file_bytes: bytes, filename: str) -> list[dict]:
    """Lee el archivo y devuelve filas listas para qdb.upsert_many. Filas sin
    CU se descartan (no se puede asociar la cotización a un cliente)."""
    ig = ingest_load(file_bytes, filename)
    df = ig.df
    rename = {col: _COLUMN_MAP[_norm(col)] for col in df.columns if _norm(col) in _COLUMN_MAP}
    df = df.rename(columns=rename)

    rows: list[dict] = []
    for _, r in df.iterrows():
        cu = r.get("cu") if "cu" in df.columns else None
        if _is_blank(cu):
            continue
        row: dict = {}
        for target in _TARGETS:
            val = r.get(target) if target in df.columns else None
            if _is_blank(val):
                val = None
            elif target in _NUMERIC:
                try:
                    val = float(val)
                except (TypeError, ValueError):
                    val = None
            elif hasattr(val, "isoformat"):
                try:
                    val = val.isoformat()
                except Exception:
                    val = str(val)
            else:
                val = str(val).strip()
            row[target] = val
        row["cu"] = _fmt_cu(cu)
        row["estado"] = row.get("estado") or "Rechazada"
        row["source"] = "upload_rechazos"
        rows.append(row)
    return rows
