"""
tools/export_consolidado.py
============================
Genera un único Excel con TODAS las cotizaciones registradas en Human Edge,
consolidando registros del formulario manual, Notas IA, simulador y
las operaciones del libro Excel cargado.

Hojas generadas:
  1. Todas          — universo completo (manual + IA + simulador + Excel)
  2. Aceptadas      — estado = Aceptada
  3. Rechazadas     — estado = Rechazada  (clave para entrenar el modelo)
  4. Negociadas     — estado = Negociada / En negociación
  5. Del Excel      — operaciones ejecutadas del libro importado (source=excel)
  6. Manual + IA    — solo capturas manuales y de Notas IA (source=manual/chat)

Uso:
    python tools/export_consolidado.py
    python tools/export_consolidado.py --host http://localhost:8502
    python tools/export_consolidado.py --output mi_reporte.xlsx
    python tools/export_consolidado.py --sqlite-only   # sin servidor

Requiere:
    pip install openpyxl          (siempre)
    pip install requests          (opcional — para leer del servidor activo)
"""

from __future__ import annotations
import argparse
import csv
import io
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Dependencias opcionales
# ---------------------------------------------------------------------------
try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
except ImportError:
    print("ERROR: openpyxl no instalado.  Ejecuta:  pip install openpyxl")
    sys.exit(1)

try:
    import requests as _req
    _HAS_REQUESTS = True
except ImportError:
    _HAS_REQUESTS = False

# ---------------------------------------------------------------------------
# Rutas por defecto
# ---------------------------------------------------------------------------
ROOT     = Path(__file__).parent.parent
DATA_DIR = ROOT / "data"
DB_PATH  = DATA_DIR / "kyo_data.db"

# ---------------------------------------------------------------------------
# Esquema de columnas para el Excel
# ---------------------------------------------------------------------------
COLS = [
    ("fecha",             "Fecha"),
    ("cu",                "CU Cliente"),
    ("cliente",           "Cliente"),
    ("producto",          "Producto"),
    ("moneda",            "Moneda"),
    ("tipo",              "Tipo (C/V)"),
    ("volumen_usd",       "Volumen USD"),
    ("spread",            "Spread (bps)"),
    ("tc",                "TC Cotizado"),
    ("estado",            "Estado"),
    ("trader",            "Trader"),
    ("canal",             "Canal"),
    ("motivo_rechazo",    "Motivo Rechazo"),
    ("spread_competidor", "Spread Competidor"),
    ("contraoferta",      "Contraoferta (bps)"),
    ("notas",             "Notas"),
    ("source",            "Origen"),
]
FIELDS = [c[0] for c in COLS]
LABELS = [c[1] for c in COLS]

# Colores por hoja (fondo de cabecera)
SHEET_COLORS = {
    "Todas":        "1E3A5F",   # azul oscuro
    "Aceptadas":    "1A6B3C",   # verde
    "Rechazadas":   "922B21",   # rojo
    "Negociadas":   "5B2C8E",   # violeta
    "Del Excel":    "1A5276",   # azul medio
    "Manual + IA":  "7D6608",   # dorado
}
ALT_FILL = PatternFill("solid", fgColor="F4F6F9")


# ---------------------------------------------------------------------------
# Fuentes de datos
# ---------------------------------------------------------------------------

def _from_server(host: str) -> list[dict] | None:
    """Descarga el CSV consolidado del servidor activo."""
    if not _HAS_REQUESTS:
        return None
    try:
        url = f"{host.rstrip('/')}/api/quotes/export?dataset=all"
        r = _req.get(url, timeout=8)
        r.raise_for_status()
        text = r.content.decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(text), delimiter=";"))
        print(f"[server] {len(rows)} filas descargadas de {url}")
        return rows
    except Exception as exc:
        print(f"[server] no disponible ({exc}) — leyendo SQLite directo")
        return None


def _from_sqlite(db_path: Path) -> list[dict]:
    """Lee cotizaciones directamente del SQLite."""
    if not db_path.exists():
        print(f"[sqlite] DB no encontrada en {db_path}")
        return []
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    sql = """
        SELECT fecha, cu, cliente, producto, moneda, tipo, volumen_usd,
               spread, tc, estado, trader, canal, motivo_rechazo,
               spread_competidor, contraoferta, notas, source
        FROM quotes
        ORDER BY COALESCE(fecha,'') DESC
    """
    rows = [dict(r) for r in conn.execute(sql).fetchall()]
    conn.close()
    print(f"[sqlite] {len(rows)} filas leídas de {db_path}")
    return rows


def _normalize(rows: list[dict]) -> list[dict]:
    """Asegura que cada fila tenga todas las columnas."""
    out = []
    for r in rows:
        rec = {f: r.get(f) for f in FIELDS}
        # Limpieza de nulos vacíos para mejor lectura en Excel
        for k, v in rec.items():
            if v in (None, "", "None", "nan"):
                rec[k] = None
        out.append(rec)
    return out


# ---------------------------------------------------------------------------
# Escritura del Excel
# ---------------------------------------------------------------------------

def _write_sheet(ws, rows: list[dict], header_hex: str) -> None:
    header_fill = PatternFill("solid", fgColor=header_hex)
    header_font = Font(name="Calibri", color="FFFFFF", bold=True, size=11)
    thin = Side(style="thin", color="D5D8DC")
    border = Border(bottom=thin)

    # Cabecera
    for ci, label in enumerate(LABELS, 1):
        c = ws.cell(row=1, column=ci, value=label)
        c.fill  = header_fill
        c.font  = header_font
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = border

    # Filas de datos
    for ri, rec in enumerate(rows, 2):
        fill = ALT_FILL if ri % 2 == 0 else None
        for ci, field in enumerate(FIELDS, 1):
            cell = ws.cell(row=ri, column=ci, value=rec.get(field))
            cell.alignment = Alignment(vertical="center")
            if fill:
                cell.fill = fill

    # Anchos automáticos
    for ci, (field, label) in enumerate(COLS, 1):
        max_w = len(label)
        for rec in rows:
            v = rec.get(field)
            if v is not None:
                max_w = max(max_w, len(str(v)))
        ws.column_dimensions[get_column_letter(ci)].width = min(max_w + 3, 55)

    if rows:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(COLS))}{len(rows) + 1}"
    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 22


def _estado_matches(estado: str | None, *keywords: str) -> bool:
    s = str(estado or "").strip().lower()
    return any(s.startswith(kw) for kw in keywords)


def build_excel(all_rows: list[dict], output_path: Path) -> None:
    wb = openpyxl.Workbook()

    sheets = [
        ("Todas",       all_rows),
        ("Aceptadas",   [r for r in all_rows if _estado_matches(r.get("estado"), "acept")]),
        ("Rechazadas",  [r for r in all_rows if _estado_matches(r.get("estado"), "rechaz")]),
        ("Negociadas",  [r for r in all_rows if _estado_matches(r.get("estado"), "negoci", "en neg")]),
        ("Del Excel",   [r for r in all_rows if r.get("source") == "excel"]),
        ("Manual + IA", [r for r in all_rows if r.get("source") in ("manual", "chat", "simulator")]),
    ]

    first = True
    for name, rows in sheets:
        ws = wb.active if first else wb.create_sheet(name)
        ws.title = name
        first = False
        _write_sheet(ws, rows, SHEET_COLORS.get(name, "1E3A5F"))
        print(f"  ✓ Hoja '{name}': {len(rows)} cotizaciones")

    # Portada de resumen (primera hoja)
    wb.move_sheet("Todas", offset=-len(wb.worksheets))

    wb.save(output_path)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Exporta todas las cotizaciones de Human Edge a un Excel consolidado",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--host", default="http://localhost:8502",
        help="URL del servidor Human Edge (default: http://localhost:8502)"
    )
    parser.add_argument(
        "--output", default=None,
        help="Ruta del archivo .xlsx de salida"
    )
    parser.add_argument(
        "--sqlite-only", action="store_true",
        help="Leer directamente del SQLite sin intentar conectar al servidor"
    )
    parser.add_argument(
        "--db", default=None,
        help=f"Ruta alternativa al SQLite (default: {DB_PATH})"
    )
    args = parser.parse_args()

    db_path = Path(args.db) if args.db else DB_PATH
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    output = Path(args.output) if args.output else Path(f"he_cotizaciones_{ts}.xlsx")

    print("=" * 60)
    print("  HE: Human Edge — Exportación consolidada de cotizaciones")
    print("=" * 60)

    # 1. Intentar servidor
    rows: list[dict] | None = None
    if not args.sqlite_only:
        rows = _from_server(args.host)

    # 2. Fallback a SQLite directo
    if rows is None:
        raw = _from_sqlite(db_path)
        rows = _normalize(raw)
    else:
        rows = _normalize(rows)

    if not rows:
        print("\n[warn] No hay cotizaciones para exportar. Registra algunas primero.")
        return

    print(f"\n[export] Generando Excel con {len(rows)} cotizaciones → {output}")
    build_excel(rows, output)

    print(f"\n{'=' * 60}")
    print(f"  Excel generado exitosamente:")
    print(f"  {output.resolve()}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
