"""services/client_stats.py — Heatmap, spreads y detección de riesgo.
Copia directa de src/client_stats.py sin dependencias externas.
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
    if not active_months:
        return False, ""
    months = sorted(set(active_months))
    dates  = [date(int(m[:4]), int(m[5:7]), 1) for m in months]
    last   = dates[-1]
    silence = _months_between(last, today)
    if len(dates) == 1:
        if silence >= 3:
            return True, f"Operó una sola vez y lleva {silence} meses sin operar."
        return False, ""
    gaps     = [_months_between(a, b) for a, b in zip(dates[:-1], dates[1:])]
    typical  = float(np.median(gaps)) if gaps else 1.0
    threshold = max(2.0, typical * 1.8)
    if silence >= threshold:
        if typical <= 1.2:
            return True, f"Operaba mensualmente y lleva {silence} meses sin operar."
        return True, f"Operaba cada ~{typical:.0f} meses y lleva {silence} meses sin operar (rompió su patrón)."
    return False, ""


def build_client_activity(
    clean: pd.DataFrame,
    today: date | None = None,
    spot_fallback: float | None = None,
) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if clean is None or len(clean) == 0:
        return out

    df = clean.copy()
    if "fecha_laboral" not in df.columns:
        df["fecha_laboral"] = pd.NaT
    df["fecha_laboral"] = pd.to_datetime(df["fecha_laboral"], errors="coerce")
    if today is None:
        latest = df["fecha_laboral"].dropna().max()
        today = latest.date() if pd.notna(latest) else date.today()
    for col in ("volumen_usd", "spread", "usd_pen", "usd_pen_tr"):
        if col not in df.columns:
            df[col] = np.nan
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if "producto" not in df.columns:
        df["producto"] = "Spot"
    if "moneda" not in df.columns:
        df["moneda"] = "USD/PEN"
    if "tipo_ope" not in df.columns:
        df["tipo_ope"] = None

    window     = [_shift_month(today, -i) for i in range(11, -1, -1)]
    window_keys = [f"{m.year:04d}-{m.month:02d}" for m in window]
    label_by_key = {f"{m.year:04d}-{m.month:02d}": MONTH_LABELS[m.month] for m in window}

    df["_month"]  = df["fecha_laboral"].dt.strftime("%Y-%m")
    spot_mask = df["producto"].astype(str).str.strip().str.lower().isin(("spot", "trading"))
    df["_spot_spread"] = df["spread"].where(spot_mask)
    df["_margin"] = df["volumen_usd"].fillna(0.0) * df["_spot_spread"].fillna(0.0) / 10000.0

    # Los rangos de spread deben cubrir exactamente las cotizaciones que la UI
    # lista (payload._build_all_quotes): USD/PEN con spread real. Agregar sobre
    # _spot_spread mezclaba universos — metía EUR/PEN y spreads 0 (mínimos de
    # "0 bps") y dejaba fuera forwards USD/PEN que sí se muestran.
    quote_mask = (df["moneda"].astype(str) == "USD/PEN") & df["spread"].notna() & (df["spread"] != 0)
    df["_quote_spread"] = df["spread"].where(quote_mask)
    df["_compra"] = df["tipo_ope"].astype(str).str.lower().str.startswith("c").astype(int)

    per_month: dict = {}
    mgrp = df[df["_month"].notna()].groupby(["cu", "_month"], sort=False).agg(
        ops=("_month", "size"), vol=("volumen_usd", "sum"))
    for (cu, mk), r in mgrp.iterrows():
        per_month.setdefault(str(cu), {})[mk] = {"ops": int(r["ops"]), "vol": float(r["vol"])}

    g   = df.groupby("cu", sort=False)
    agg = g.agg(
        spread_min=("_quote_spread", "min"), spread_avg=("_quote_spread", "mean"), spread_max=("_quote_spread", "max"),
        vol_sum=("volumen_usd", "sum"), tc_med=("usd_pen", "median"), total=("cu", "size"),
        first=("fecha_laboral", "min"), last=("fecha_laboral", "max"),
        margin=("_margin", "sum"), compra=("_compra", "sum"), spot_ops=("_spot_spread", "count"),
    )

    latest_spot: dict[str, dict] = {}
    spot_quotes = df[df["_quote_spread"].notna()].copy()
    if len(spot_quotes):
        spot_quotes = spot_quotes.sort_values("fecha_laboral", ascending=False, na_position="last")
        for cu, r in spot_quotes.groupby("cu", sort=False).head(1).set_index("cu").iterrows():
            tc = r.get("usd_pen_tr")
            if pd.isna(tc) or not float(tc or 0):
                tc = r.get("usd_pen")
            latest_spot[str(cu)] = {
                "date": r["fecha_laboral"].strftime("%Y-%m-%d") if pd.notna(r["fecha_laboral"]) else None,
                "spread": round(float(r["_quote_spread"]), 1) if pd.notna(r["_quote_spread"]) else None,
                "tc": round(float(tc), 4) if pd.notna(tc) and float(tc or 0) else None,
                "product": str(r.get("producto") or "Spot"),
                "tipo": str(r.get("tipo_ope") or ""),
            }

    # Stats últimos 3 meses
    cutoff_3m = pd.Timestamp(_shift_month(today, -3))
    df3 = df[df["fecha_laboral"] >= cutoff_3m]
    g3  = df3.groupby("cu", sort=False)
    agg3 = g3.agg(
        spread_min=("_quote_spread", "min"), spread_avg=("_quote_spread", "mean"), spread_max=("_quote_spread", "max"),
        vol_sum=("volumen_usd", "sum"), margin=("_margin", "sum"), spot_ops=("_spot_spread", "count"),
    ) if len(df3) else pd.DataFrame()

    for cu, row in agg.iterrows():
        cu = str(cu)
        fx = float(row["tc_med"]) if pd.notna(row["tc_med"]) else (float(spot_fallback) if spot_fallback else None)
        pm = per_month.get(cu, {})
        monthly = [{"month": k, "label": label_by_key[k], "active": k in pm,
                    "ops": pm.get(k, {}).get("ops", 0),
                    "volumeUsd": round(pm.get(k, {}).get("vol", 0.0), 2)} for k in window_keys]
        all_active = sorted(pm.keys())
        last_op    = row["last"]
        months_since = (_months_between(last_op.date().replace(day=1), today.replace(day=1))
                        if pd.notna(last_op) else None)
        risk, risk_reason = detect_risk(all_active, today)

        def sv(bps):
            if bps is None or not np.isfinite(bps):
                return {"bps": None, "pen": None, "usdPerMillion": None}
            return {"bps": round(float(bps), 1),
                    "pen": round(fx * bps / 10000, 4) if fx else None,
                    "usdPerMillion": round(float(bps) * 100, 0)}

        vol_usd    = float(row["vol_sum"] or 0.0)
        margin_usd = float(row["margin"] or 0.0)
        total      = int(row["total"])
        compra     = int(row["compra"])
        spot_ops   = int(row["spot_ops"] or 0)

        # 3-month stats
        r3 = agg3.loc[cu] if cu in agg3.index else None
        vol3 = float(r3["vol_sum"]) if r3 is not None and pd.notna(r3["vol_sum"]) else 0.0
        margin3 = float(r3["margin"]) if r3 is not None and pd.notna(r3["margin"]) else 0.0

        out[cu] = {
            "monthly": monthly, "activeMonths12m": sum(1 for m in monthly if m["active"]),
            "operatedMonths": all_active, "totalOps": total,
            "firstOp": row["first"].strftime("%Y-%m-%d") if pd.notna(row["first"]) else None,
            "lastOp":  last_op.strftime("%Y-%m-%d")     if pd.notna(last_op)    else None,
            "monthsSinceLast": months_since, "risk": bool(risk), "riskReason": risk_reason,
            "spreadMin": sv(float(row["spread_min"]) if pd.notna(row["spread_min"]) else None),
            "spreadAvg": sv(float(row["spread_avg"]) if pd.notna(row["spread_avg"]) else None),
            "spreadMax": sv(float(row["spread_max"]) if pd.notna(row["spread_max"]) else None),
            "spreadMin3m": sv(float(r3["spread_min"]) if r3 is not None and pd.notna(r3["spread_min"]) else None),
            "spreadAvg3m": sv(float(r3["spread_avg"]) if r3 is not None and pd.notna(r3["spread_avg"]) else None),
            "spreadMax3m": sv(float(r3["spread_max"]) if r3 is not None and pd.notna(r3["spread_max"]) else None),
            "spotOps": spot_ops,
            "spotOps3m": int(r3["spot_ops"]) if r3 is not None and "spot_ops" in r3 and pd.notna(r3["spot_ops"]) else 0,
            "lastQuote": latest_spot.get(cu),
            "volumeUsd": round(vol_usd, 2),
            "volumePen": round(vol_usd * fx, 2) if fx else None,
            "volumeUsd3m": round(vol3, 2),
            "totalRevenue": round(margin_usd, 2),
            "totalRevenue3m": round(margin3, 2),
            "fx": round(fx, 4) if fx else None,
            "compraOps": compra, "ventaOps": total - compra,
        }
    return out

