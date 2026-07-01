"""Commercial leads engine for Human Edge.

Parses the SharePoint leads Excel (an operations history: one row per executed
operation) and derives, per client, the monthly activity pattern plus a
suggested tracking state for the desk:

    Activo · Por activar · Reactivar · Riesgo de churn · (Perdido = manual)

The trader can override the state and record follow-up via lead_tracking
(see src/leads_db.py); this module is pure data logic, no I/O.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date

import pandas as pd

from kyo.shared.domain.text import strip_accents

# Spanish short month labels, index 1-12.
MONTH_LABELS = ["", "Ene", "Feb", "Mar", "Abr", "May", "Jun",
                "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]

STATES = ["Activo", "Por activar", "Reactivar", "Riesgo de churn", "Perdido"]

ACTIONS = {
    "Activo": "Mantener relación: ofrecer cobertura del flujo recurrente y monitorear spread.",
    "Por activar": "Lead con poca actividad: agendar primera reunión y proponer una operación piloto.",
    "Riesgo de churn": "La frecuencia cayó: llamar esta semana y validar si está operando con otro banco.",
    "Perdido": "Evaluar re-pitch el próximo trimestre con una propuesta diferenciada.",
}


def _norm_header(name: str) -> str:
    base = strip_accents(str(name or "")).lower()
    base = base.replace("(", " ").replace(")", " ").replace(",", " ").replace("_", " ")
    return " ".join(base.split())


def _canonical_column(header: str) -> str | None:
    h = _norm_header(header)
    if h.startswith("feclaboral") or h.startswith("fec laboral") or h.startswith("fecha"):
        return "fecha"
    if h.startswith("codunico") or h.startswith("cod unico") or h == "cu":
        return "cu"
    if h.startswith("nomcclie") or h.startswith("nombre"):
        return "cliente"
    if h.startswith("moneda"):
        return "moneda"
    if h.startswith("producto"):
        return "producto"
    if h.startswith("tipo"):
        return "tipo_op"
    if h.startswith("monto usd") or h.startswith("monto") or h.startswith("volumen usd"):
        return "monto_usd"
    if h.startswith("trader"):
        return "trader"
    if h.startswith("level 2") or h.startswith("level2"):
        return "subsegmento"
    if h.startswith("level"):
        return "segmento"
    if h.startswith("rof"):
        return "rof"
    return None


def parse_leads_rows(df: pd.DataFrame) -> list[dict]:
    """Normalize the SharePoint leads Excel into canonical operation rows.
    Rows without a parseable date or a client code are dropped. Each row gets
    a stable content-hash id so re-uploading the same file never duplicates."""
    mapping: dict[str, str] = {}
    for col in df.columns:
        canon = _canonical_column(col)
        if canon and canon not in mapping.values():
            mapping[col] = canon
    sub = df[list(mapping.keys())].rename(columns=mapping)

    rows: list[dict] = []
    for _, raw in sub.iterrows():
        # CODUNICO is "General" in Excel → all-digit codes parse as float
        # ("123.0"); strip the trailing ".0" so leads match the operations CU.
        cu = re.sub(r"\.0$", "", str(raw.get("cu") or "").strip())
        # Leads (SharePoint) come as ISO YYYY-MM-DD — do NOT force dayfirst here
        # (it would misread 2026-05-12 as Dec 5). dayfirst is only for the
        # operations book (d/mm/yy) in data_processing.
        fecha = pd.to_datetime(raw.get("fecha"), errors="coerce")
        if not cu or pd.isna(fecha):
            continue
        try:
            monto = float(raw.get("monto_usd"))
        except (TypeError, ValueError):
            monto = 0.0
        row = {
            "fecha": fecha.strftime("%Y-%m-%d"),
            "cu": cu,
            "cliente": str(raw.get("cliente") or "").strip() or cu,
            "moneda": str(raw.get("moneda") or "").strip(),
            "producto": str(raw.get("producto") or "").strip(),
            "tipo_op": str(raw.get("tipo_op") or "").strip(),
            "monto_usd": monto,
            "trader": str(raw.get("trader") or "").strip(),
            "segmento": str(raw.get("segmento") or "").strip(),
            "subsegmento": str(raw.get("subsegmento") or "").strip(),
            "rof": str(raw.get("rof") or "").strip(),
        }
        key = "|".join([row["rof"], row["fecha"], row["cu"], f"{monto:.2f}", row["tipo_op"]])
        row["id"] = hashlib.md5(key.encode("utf-8")).hexdigest()
        rows.append(row)
    return rows


def _months_between(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month)


def _shift_month(d: date, delta: int) -> date:
    total = d.year * 12 + (d.month - 1) + delta
    return date(total // 12, total % 12 + 1, 1)


def _suggest_state(total_ops: int, months_since_last: int) -> str:
    if months_since_last <= 1:
        return "Activo"
    if total_ops <= 2:
        return "Por activar"
    if months_since_last <= 3:
        return "Riesgo de churn"
    return "Reactivar"


def build_lead_profiles(rows: list[dict], today: date | None = None) -> list[dict]:
    """Aggregate operation rows per client into a tracking profile: monthly
    activity (last 12 months), suggested state and recommended action."""
    today = today or date.today()
    by_cu: dict[str, list[dict]] = {}
    for r in rows:
        if r.get("cu") and r.get("fecha"):
            by_cu.setdefault(str(r["cu"]), []).append(r)

    window = [_shift_month(today, -i) for i in range(11, -1, -1)]
    profiles: list[dict] = []
    for cu, ops in by_cu.items():
        ops = sorted(ops, key=lambda o: o["fecha"])
        last = ops[-1]
        first_d = date.fromisoformat(ops[0]["fecha"][:10])
        last_d = date.fromisoformat(last["fecha"][:10])
        months_since = max(0, _months_between(last_d, today))

        per_month: dict[str, dict] = {}
        for o in ops:
            key = o["fecha"][:7]
            slot = per_month.setdefault(key, {"ops": 0, "monto": 0.0})
            slot["ops"] += 1
            slot["monto"] += float(o.get("monto_usd") or 0)

        monthly = []
        for m in window:
            key = f"{m.year:04d}-{m.month:02d}"
            slot = per_month.get(key)
            monthly.append({
                "month": key,
                "label": MONTH_LABELS[m.month],
                "active": bool(slot),
                "ops": slot["ops"] if slot else 0,
                "monto": round(slot["monto"], 2) if slot else 0.0,
            })

        total_ops = len(ops)
        estado = _suggest_state(total_ops, months_since)
        if estado == "Reactivar":
            accion = (f"Sin operar desde {MONTH_LABELS[last_d.month]} {last_d.year} "
                      f"({last_d.strftime('%Y-%m')}): contactar con propuesta de spread competitivo.")
        else:
            accion = ACTIONS[estado]

        traders = [o.get("trader") for o in ops if o.get("trader")]
        segmentos = [o.get("segmento") for o in ops if o.get("segmento")]
        subsegs = [o.get("subsegmento") for o in ops if o.get("subsegmento")]
        productos = sorted({o.get("producto") for o in ops if o.get("producto")})
        monto_total = round(sum(float(o.get("monto_usd") or 0) for o in ops), 2)
        monto_12m = round(sum(m["monto"] for m in monthly), 2)

        profiles.append({
            "cu": cu,
            "cliente": last.get("cliente") or cu,
            "trader": max(set(traders), key=traders.count) if traders else "",
            "segmento": segmentos[-1] if segmentos else "",
            "subsegmento": subsegs[-1] if subsegs else "",
            "productos": productos,
            "totalOps": total_ops,
            "montoTotal": monto_total,
            "monto12m": monto_12m,
            "primeraOp": ops[0]["fecha"],
            "ultimaOp": last["fecha"],
            "mesesSinOperar": months_since,
            "mesesActivos12m": sum(1 for m in monthly if m["active"]),
            "monthly": monthly,
            "estadoSugerido": estado,
            "accion": accion,
        })

    # Most urgent first: churn risk, then reactivate, then activate, then active.
    order = {"Riesgo de churn": 0, "Reactivar": 1, "Por activar": 2, "Activo": 3, "Perdido": 4}
    profiles.sort(key=lambda p: (order.get(p["estadoSugerido"], 9), -p["montoTotal"]))
    return profiles


# Demo leads — mirror the demo client book (same CUs/names/traders as data.js)
# with distinct activity patterns so every tracking state is represented.
# Month offsets are relative to "today" at call time.
_DEMO_PATTERNS = [
    ("CU-10428", "Alicorp", "M. Tafur", "Grupo 1", "Corporativo", 250_000, [0, 1, 2, 3, 4, 5, 7, 9]),
    ("CU-30277", "Gloria", "M. Tafur", "Grupo 1", "Corporativo", 480_000, [0, 1, 2, 3, 5, 6, 8, 10]),
    ("CU-20911", "Ferreycorp", "J. Salas", "Grupo 1", "Corporativo", 350_000, [2, 3, 4, 5, 6, 7, 8]),
    ("CU-11067", "Belcorp", "C. Rivas", "Grupo 1", "Empresa", 180_000, [3, 4, 5, 6, 8, 9]),
    ("CU-50834", "Camposol", "M. Tafur", "Grupo 2", "Empresa", 900_000, [5, 7, 9, 11]),
    ("CU-70915", "Ransa", "P. León", "Grupo 2", "Empresa", 120_000, [6, 8, 10]),
    ("CU-13854", "Nexa Resources", "J. Salas", "Grupo 2", "Corporativo", 1_500_000, [4]),
    ("CU-41102", "Aceros Arequipa", "C. Rivas", "Grupo 2", "Pyme", 60_000, [0, 2]),
]


def demo_lead_ops(today: date | None = None) -> list[dict]:
    """Deterministic synthetic lead operations for demo mode (no upload yet)."""
    today = today or date.today()
    rows: list[dict] = []
    for cu, cliente, trader, seg, subseg, monto, offsets in _DEMO_PATTERNS:
        for off in offsets:
            m = _shift_month(today, -off)
            fecha = f"{m.year:04d}-{m.month:02d}-15"
            rows.append({
                "id": f"demo-{cu}-{fecha}",
                "fecha": fecha, "cu": cu, "cliente": cliente,
                "moneda": "USD/PEN", "producto": "DIVISAS", "tipo_op": "Compra",
                "monto_usd": float(monto), "trader": trader,
                "segmento": seg, "subsegmento": subseg, "rof": f"DEMO-{cu}-{off}",
            })
    return rows


def lead_detail(profile: dict, ops: list[dict], events: list[dict]) -> dict:
    """Extend a merged lead profile with everything its dedicated page needs:
    product mix (by USD volume), average ticket, the client's raw operations
    and the persisted timeline events."""
    cu = str(profile.get("cu"))
    cu_ops = sorted(
        (o for o in ops if str(o.get("cu")) == cu),
        key=lambda o: str(o.get("fecha") or ""), reverse=True,
    )
    mix: dict[str, float] = {}
    for o in cu_ops:
        prod = str(o.get("producto") or "Otro").strip() or "Otro"
        mix[prod] = mix.get(prod, 0.0) + float(o.get("monto_usd") or 0)
    total_mix = sum(mix.values()) or 1.0
    product_mix = [
        {"producto": k, "pct": round(v / total_mix * 100, 1), "monto": round(v, 2)}
        for k, v in sorted(mix.items(), key=lambda kv: -kv[1])
    ]
    montos = [float(o.get("monto_usd") or 0) for o in cu_ops]
    ticket = round(sum(montos) / len(montos), 2) if montos else 0.0
    return {
        **profile,
        "productMix": product_mix,
        "ticketPromedio": ticket,
        "operaciones": cu_ops[:60],
        "events": events or [],
    }


def _profile_summary_rows(detail: dict) -> list[tuple[str, str]]:
    return [
        ("Cliente", str(detail.get("cliente") or "")),
        ("CU", str(detail.get("cu") or "")),
        ("Estado", str(detail.get("estado") or detail.get("estadoSugerido") or "")),
        ("Estado sugerido por Human Edge", str(detail.get("estadoSugerido") or "")),
        ("Segmento", str(detail.get("segmento") or "")),
        ("Subsegmento", str(detail.get("subsegmento") or "")),
        ("Trader", str(detail.get("trader") or "")),
        ("Monto 12M (USD)", f"{detail.get('monto12m', 0):,.2f}"),
        ("Monto total (USD)", f"{detail.get('montoTotal', 0):,.2f}"),
        ("Ticket promedio (USD)", f"{detail.get('ticketPromedio', 0):,.2f}"),
        ("Operaciones totales", str(detail.get("totalOps", 0))),
        ("Meses activos (12M)", str(detail.get("mesesActivos12m", 0))),
        ("Meses sin operar", str(detail.get("mesesSinOperar", 0))),
        ("Primera operación", str(detail.get("primeraOp") or "")),
        ("Última operación", str(detail.get("ultimaOp") or "")),
        ("Acción sugerida", str(detail.get("accion") or "")),
        ("Próxima acción (trader)", str(detail.get("proximaAccion") or "")),
        ("Fecha próxima acción", str(detail.get("fechaAccion") or "")),
        ("Notas vigentes", str(detail.get("notas") or "")),
    ]


def lead_profile_csv(detail: dict) -> bytes:
    """Full lead profile as a single semicolon CSV with sections: resumen,
    actividad mensual, mix de productos y timeline."""
    import csv
    import io

    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["PERFIL DE LEAD"])
    for k, v in _profile_summary_rows(detail):
        w.writerow([k, v])
    w.writerow([])
    w.writerow(["ACTIVIDAD MENSUAL (12M)"])
    w.writerow(["Mes", "Operaciones", "Monto USD"])
    for m in detail.get("monthly") or []:
        w.writerow([m.get("month"), m.get("ops"), f"{m.get('monto', 0):,.2f}"])
    w.writerow([])
    w.writerow(["MIX DE PRODUCTOS"])
    w.writerow(["Producto", "% del volumen", "Monto USD"])
    for p in detail.get("productMix") or []:
        w.writerow([p.get("producto"), p.get("pct"), f"{p.get('monto', 0):,.2f}"])
    w.writerow([])
    w.writerow(["TIMELINE DE SEGUIMIENTO"])
    w.writerow(["Fecha", "Tipo", "Detalle", "Estado", "Próxima acción", "Fecha acción", "Trader"])
    for e in detail.get("events") or []:
        w.writerow([
            str(e.get("fecha") or "")[:16], e.get("tipo"), e.get("detalle"),
            e.get("estado"), e.get("proxima_accion"), e.get("fecha_accion"), e.get("trader"),
        ])
    return buf.getvalue().encode("utf-8-sig")


def lead_profile_xlsx(detail: dict) -> bytes:
    """Multi-sheet Excel: Perfil · Actividad 12M · Productos · Timeline ·
    Operaciones. openpyxl is already a project dependency (Excel ingestion)."""
    import io

    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    bold = Font(bold=True)

    ws = wb.active
    ws.title = "Perfil"
    ws.append(["Campo", "Valor"])
    for cell in ws[1]:
        cell.font = bold
    for k, v in _profile_summary_rows(detail):
        ws.append([k, v])
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 60

    ws2 = wb.create_sheet("Actividad 12M")
    ws2.append(["Mes", "Operaciones", "Monto USD"])
    for cell in ws2[1]:
        cell.font = bold
    for m in detail.get("monthly") or []:
        ws2.append([m.get("month"), m.get("ops"), m.get("monto")])
    ws2.column_dimensions["A"].width = 12

    ws3 = wb.create_sheet("Productos")
    ws3.append(["Producto", "% del volumen", "Monto USD"])
    for cell in ws3[1]:
        cell.font = bold
    for p in detail.get("productMix") or []:
        ws3.append([p.get("producto"), p.get("pct"), p.get("monto")])
    ws3.column_dimensions["A"].width = 24

    ws4 = wb.create_sheet("Timeline")
    ws4.append(["Fecha", "Tipo", "Detalle", "Estado", "Próxima acción", "Fecha acción", "Trader"])
    for cell in ws4[1]:
        cell.font = bold
    for e in detail.get("events") or []:
        ws4.append([
            str(e.get("fecha") or "")[:16], e.get("tipo"), e.get("detalle"),
            e.get("estado"), e.get("proxima_accion"), e.get("fecha_accion"), e.get("trader"),
        ])
    for col, width in (("A", 18), ("C", 60), ("E", 28), ("G", 14)):
        ws4.column_dimensions[col].width = width

    ws5 = wb.create_sheet("Operaciones")
    ws5.append(["Fecha", "Producto", "Tipo", "Monto USD", "Moneda", "Trader", "ROF"])
    for cell in ws5[1]:
        cell.font = bold
    for o in detail.get("operaciones") or []:
        ws5.append([
            o.get("fecha"), o.get("producto"), o.get("tipo_op"),
            o.get("monto_usd"), o.get("moneda"), o.get("trader"), o.get("rof"),
        ])
    ws5.column_dimensions["A"].width = 12

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def merge_tracking(profiles: list[dict], tracking_rows: list[dict]) -> list[dict]:
    """Overlay the trader's manual tracking on the suggested profiles: the
    trader-set state wins; notes / next action ride along."""
    by_cu = {str(t.get("cu")): t for t in tracking_rows or []}
    out = []
    for p in profiles:
        t = by_cu.get(str(p["cu"])) or {}
        out.append({
            **p,
            "estado": t.get("estado") or p["estadoSugerido"],
            "estadoManual": bool(t.get("estado")),
            "notas": t.get("notas") or "",
            "proximaAccion": t.get("proxima_accion") or "",
            "fechaAccion": t.get("fecha_accion") or "",
            "trackedBy": t.get("trader") or "",
            "trackedAt": t.get("updated_at") or "",
        })
    return out

