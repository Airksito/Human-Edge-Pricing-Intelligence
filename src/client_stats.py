"""Per-client activity statistics for the redesigned Clientes table.

For every client (CU) of the operations book this module derives:

  - monthly activity heatmap (last 12 months: operated / not operated, ops, volume)
  - spread charged: min / average / max in bps plus their S/ and USD equivalents
  - total traded volume in USD and S/
  - months without operating + irregular-behaviour risk flag ("cliente en riesgo")

Pure data logic (pandas in, plain dicts out) so it is unit-testable and reusable
by the payload builder, the featured engine and the Cotizador summary.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

MONTH_LABELS = ["", "Ene", "Feb", "Mar", "Abr", "May", "Jun",
                "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]


def _shift_month(d: date, delta: int) -> date:
    total = d.year * 12 + (d.month - 1) + delta
    return date(total // 12, total % 12 + 1, 1)


def _months_between(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month)


def detect_risk(active_months: list[str], today: date) -> tuple[bool, str]:
    """Irregular-behaviour detection: learn the client's habitual frequency from
    the gaps between active months and flag when the current silence breaks it.

    active_months: sorted list of 'YYYY-MM' strings where the client operated.
    """
    if not active_months:
        return False, ""
    months = sorted(set(active_months))
    dates = [date(int(m[:4]), int(m[5:7]), 1) for m in months]
    last = dates[-1]
    silence = _months_between(last, today)

    if len(dates) == 1:
        # One-shot client: risky once it has been quiet for a quarter.
        if silence >= 3:
            return True, f"Operó una sola vez y lleva {silence} meses sin operar."
        return False, ""

    gaps = [_months_between(a, b) for a, b in zip(dates[:-1], dates[1:])]
    typical = float(np.median(gaps)) if gaps else 1.0
    threshold = max(2.0, typical * 1.8)
    if silence >= threshold:
        if typical <= 1.2:
            return True, f"Operaba mensualmente y lleva {silence} meses sin operar."
        return True, (f"Operaba cada ~{typical:.0f} meses y lleva {silence} "
                      "meses sin operar (rompió su patrón).")
    return False, ""


def build_client_activity(clean: pd.DataFrame, today: date | None = None,
                          spot_fallback: float | None = None) -> dict[str, dict]:
    """Aggregate the clean operations DataFrame into per-CU activity stats.

    Returns {cu: {...}} ready to be embedded in each frontend client object.
    """
    today = today or date.today()
    out: dict[str, dict] = {}
    if clean is None or len(clean) == 0:
        return out

    df = clean.copy()
    if "fecha_laboral" not in df.columns:
        df["fecha_laboral"] = pd.NaT
    df["fecha_laboral"] = pd.to_datetime(df["fecha_laboral"], errors="coerce")
    for col in ("volumen_usd", "spread", "usd_pen"):
        if col not in df.columns:
            df[col] = np.nan
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if "tipo_ope" not in df.columns:
        df["tipo_ope"] = None

    window = [_shift_month(today, -i) for i in range(11, -1, -1)]
    window_keys = [f"{m.year:04d}-{m.month:02d}" for m in window]
    label_by_key = {f"{m.year:04d}-{m.month:02d}": MONTH_LABELS[m.month] for m in window}

    # Vectorized aggregations (one groupby pass each) — the per-client Python
    # loop with sub-DataFrames was the slowest step of the whole upload.
    df["_month"] = df["fecha_laboral"].dt.strftime("%Y-%m")
    df["_margin"] = df["volumen_usd"].fillna(0.0) * df["spread"].fillna(0.0) / 10000.0
    df["_compra"] = df["tipo_ope"].astype(str).str.lower().str.startswith("c").astype(int)
    df["_hasdate"] = df["fecha_laboral"].notna().astype(int)

    per_month: dict[str, dict] = {}
    mgrp = df[df["_month"].notna()].groupby(["cu", "_month"], sort=False).agg(
        ops=("_month", "size"), vol=("volumen_usd", "sum"))
    for (cu, mk), r in mgrp.iterrows():
        per_month.setdefault(str(cu), {})[mk] = {"ops": int(r["ops"]), "vol": float(r["vol"])}

    g = df.groupby("cu", sort=False)
    agg = g.agg(
        spread_min=("spread", "min"), spread_avg=("spread", "mean"), spread_max=("spread", "max"),
        vol_sum=("volumen_usd", "sum"), tc_med=("usd_pen", "median"), total=("cu", "size"),
        first=("fecha_laboral", "min"), last=("fecha_laboral", "max"),
        margin=("_margin", "sum"), compra=("_compra", "sum"),
    )

    rof_by_cu: dict[str, str] = {}
    if "rof" in df.columns:
        rof_df = df[["cu", "rof"]].copy()
        rof_df["rof"] = rof_df["rof"].astype(str).str.strip()
        rof_df = rof_df[~rof_df["rof"].isin({"", "nan", "None", "NaN"})]
        for cu_val, grp in rof_df.groupby("cu"):
            modes = grp["rof"].mode()
            if len(modes):
                rof_by_cu[str(cu_val)] = str(modes.iloc[0])

    for cu, row in agg.iterrows():
        cu = str(cu)
        fx = float(row["tc_med"]) if pd.notna(row["tc_med"]) else (float(spot_fallback) if spot_fallback else None)
        pm = per_month.get(cu, {})
        monthly = [{
            "month": k, "label": label_by_key[k], "active": k in pm,
            "ops": pm.get(k, {}).get("ops", 0), "volumeUsd": round(pm.get(k, {}).get("vol", 0.0), 2),
        } for k in window_keys]
        all_active_months = sorted(pm.keys())
        last_op = row["last"]
        months_since = (_months_between(last_op.date().replace(day=1), today.replace(day=1))
                        if pd.notna(last_op) else None)
        risk, risk_reason = detect_risk(all_active_months, today)

        def _spread_views(bps):
            if bps is None or not np.isfinite(bps):
                return {"bps": None, "pen": None, "usdPerMillion": None}
            return {"bps": round(float(bps), 1),
                    "pen": round(fx * bps / 10000, 4) if fx else None,
                    "usdPerMillion": round(float(bps) * 100, 0)}

        vol_usd = float(row["vol_sum"] or 0.0)
        margin_usd = float(row["margin"] or 0.0)
        total = int(row["total"])
        compra = int(row["compra"])
        out[cu] = {
            "monthly": monthly,
            "activeMonths12m": sum(1 for m in monthly if m["active"]),
            "operatedMonths": all_active_months,
            "totalOps": total,
            "firstOp": row["first"].strftime("%Y-%m-%d") if pd.notna(row["first"]) else None,
            "lastOp": last_op.strftime("%Y-%m-%d") if pd.notna(last_op) else None,
            "monthsSinceLast": months_since,
            "risk": bool(risk),
            "riskReason": risk_reason,
            "spreadMin": _spread_views(float(row["spread_min"]) if pd.notna(row["spread_min"]) else None),
            "spreadAvg": _spread_views(float(row["spread_avg"]) if pd.notna(row["spread_avg"]) else None),
            "spreadMax": _spread_views(float(row["spread_max"]) if pd.notna(row["spread_max"]) else None),
            "volumeUsd": round(vol_usd, 2),
            "volumePen": round(vol_usd * fx, 2) if fx else None,
            "marginUsd": round(margin_usd, 2),
            "marginPen": round(margin_usd * fx, 2) if fx else None,
            "fx": round(fx, 4) if fx else None,
            "compraOps": compra,
            "ventaOps": total - compra,
            "rof": rof_by_cu.get(cu),
        }
    return out
