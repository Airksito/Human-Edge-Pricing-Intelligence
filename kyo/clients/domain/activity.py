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
    if "cu" not in df.columns:
        return out
    # El CU debe tener el mismo tipo en todos los groupby. Algunos archivos lo
    # entregan numérico y otros como texto; mezclar ambos hacía que el resumen
    # global existiera, pero que el desglose por divisa no encontrara al cliente.
    df["cu"] = df["cu"].astype(str)
    if "fecha_laboral" not in df.columns:
        df["fecha_laboral"] = pd.NaT
    df["fecha_laboral"] = pd.to_datetime(df["fecha_laboral"], errors="coerce")
    if today is None:
        latest = df["fecha_laboral"].dropna().max()
        today = latest.date() if pd.notna(latest) else date.today()
    for col in ("volumen_usd", "volumen_div", "spread", "rof", "usd_pen", "usd_pen_tr"):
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
    annual_window = [date(year, month, 1) for year in (today.year - 1, today.year) for month in range(1, 13)]
    annual_keys = [f"{m.year:04d}-{m.month:02d}" for m in annual_window]
    annual_label_by_key = {f"{m.year:04d}-{m.month:02d}": MONTH_LABELS[m.month] for m in annual_window}

    df["_month"]  = df["fecha_laboral"].dt.strftime("%Y-%m")
    df["_pair"] = (
        df["moneda"].fillna("USD/PEN").astype(str).str.strip().str.upper()
        .replace({"": "USD/PEN", "NAN": "USD/PEN", "NONE": "USD/PEN"})
    )
    spot_mask = df["producto"].astype(str).str.strip().str.lower().isin(("spot", "trading", "divisas"))
    df["_spot_spread"] = df["spread"].where(spot_mask)
    # El ROF del detalle ya está expresado en PEN. No se vuelve a convertir
    # por USD/PEN; el cálculo por spread sólo cubre formatos legados sin ROF.
    calculated_rof_pen = df["volumen_usd"].fillna(0.0) * df["spread"].fillna(0.0) / 10000.0
    df["_margin"] = df["rof"].where(df["rof"].notna(), calculated_rof_pen)

    # Los rangos de spread deben cubrir exactamente las cotizaciones que la UI
    # lista (payload._build_all_quotes): USD/PEN con spread real. Agregar sobre
    # _spot_spread mezclaba universos — metía EUR/PEN y spreads 0 (mínimos de
    # "0 bps") y dejaba fuera forwards USD/PEN que sí se muestran.
    quote_mask = (df["_pair"] == "USD/PEN") & df["spread"].notna() & (df["spread"] != 0)
    df["_quote_spread"] = df["spread"].where(quote_mask)
    # Estadísticas por par para Spot multimoneda. Todos los pares, incluido
    # USD/PEN, se limitan a Spot/Trading/Divisas: mezclar Forward/NDF hacía que el rango
    # rotulado como "Spot histórico" y sus gráficos usaran otro universo.
    divisa_eligible = pd.Series(True, index=df.index)
    if "eligible_divisa_spread" in df.columns:
        raw_eligible = df["eligible_divisa_spread"]
        if pd.api.types.is_bool_dtype(raw_eligible):
            divisa_eligible = raw_eligible.fillna(False)
        else:
            divisa_eligible = raw_eligible.fillna(False).astype(str).str.strip().str.lower().isin(
                ("1", "true", "yes", "si", "sí")
            )
    pair_operation_scope = spot_mask
    pair_pricing_scope = spot_mask & ((df["_pair"] == "USD/PEN") | divisa_eligible)
    pair_mask = df["spread"].notna() & (df["spread"] != 0) & pair_pricing_scope
    df["_pair_spread"] = df["spread"].where(pair_mask)
    df["_compra"] = df["tipo_ope"].astype(str).str.lower().str.startswith("c").astype(int)
    df["_volume_div_effective"] = df["volumen_div"].where(
        df["_pair"] != "USD/PEN", df["volumen_usd"]
    )

    per_month: dict = {}
    mgrp = df[df["_month"].notna()].groupby(["cu", "_month"], sort=False).agg(
        ops=("_month", "size"), vol=("volumen_usd", "sum"),
        rof_pen=("_margin", "sum"), spread_avg=("_quote_spread", "mean"))
    for (cu, mk), r in mgrp.iterrows():
        per_month.setdefault(str(cu), {})[mk] = {
            "ops": int(r["ops"]), "vol": float(r["vol"]), "rof": float(r["rof_pen"]),
            "spread": round(float(r["spread_avg"]), 2) if pd.notna(r["spread_avg"]) else None,
        }

    # Serie mensual a la granularidad cliente + par. Es la fuente única de los
    # tres gráficos y evita que al seleccionar EUR/USD se sigan viendo volumen,
    # ROF o spreads globales del cliente.
    pair_per_month: dict = {}
    pair_month_source = df[df["_month"].notna() & pair_operation_scope].copy()
    pair_mgrp = pair_month_source.groupby(["cu", "_pair", "_month"], sort=False).agg(
        ops=("_month", "size"),
        vol=("volumen_usd", "sum"),
        vol_div=("_volume_div_effective", lambda values: values.sum(min_count=1)),
        rof_pen=("_margin", "sum"),
        spread_avg=("_pair_spread", "mean"),
    )
    for (cu, pair, mk), r in pair_mgrp.iterrows():
        pair_per_month.setdefault(str(cu), {}).setdefault(str(pair), {})[mk] = {
            "ops": int(r["ops"]),
            "vol": float(r["vol"]),
            "vol_div": float(r["vol_div"]) if pd.notna(r["vol_div"]) else None,
            "rof": float(r["rof_pen"]),
            "spread": round(float(r["spread_avg"]), 2) if pd.notna(r["spread_avg"]) else None,
        }

    g   = df.groupby("cu", sort=False)
    agg = g.agg(
        spread_min=("_quote_spread", "min"), spread_med=("_quote_spread", "median"),
        spread_avg=("_quote_spread", "mean"), spread_max=("_quote_spread", "max"),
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
    pair_source = df[df["_pair_spread"].notna()].copy()
    pair_agg = pair_source.groupby(["cu", "_pair"], sort=False).agg(
        spread_min=("_pair_spread", "min"),
        spread_med=("_pair_spread", "median"),
        spread_avg=("_pair_spread", "mean"),
        spread_max=("_pair_spread", "max"),
        operations=("_pair_spread", "count"),
    ) if len(pair_source) else pd.DataFrame()
    pair3_source = df3[df3["_pair_spread"].notna()].copy()
    pair3_agg = pair3_source.groupby(["cu", "_pair"], sort=False).agg(
        spread_min=("_pair_spread", "min"),
        spread_avg=("_pair_spread", "mean"),
        spread_max=("_pair_spread", "max"),
        operations=("_pair_spread", "count"),
    ) if len(pair3_source) else pd.DataFrame()

    pair_totals_source = df[pair_operation_scope].copy()
    pair_totals = pair_totals_source.groupby(["cu", "_pair"], sort=False).agg(
        vol_sum=("volumen_usd", "sum"),
        vol_div_sum=("_volume_div_effective", lambda values: values.sum(min_count=1)),
        total=("cu", "size"),
        first=("fecha_laboral", "min"), last=("fecha_laboral", "max"),
        margin=("_margin", "sum"), compra=("_compra", "sum"),
    ) if len(pair_totals_source) else pd.DataFrame()
    pair_channels: dict[tuple[str, str], list[str]] = {}
    if "canal" in pair_totals_source.columns:
        for (pair_cu, pair_name), values in pair_totals_source.groupby(
            ["cu", "_pair"], sort=False
        )["canal"]:
            channels = sorted({
                str(value).strip() for value in values.dropna()
                if str(value).strip() and str(value).strip().lower() not in ("nan", "none")
            })
            pair_channels[(str(pair_cu), str(pair_name))] = channels
    pair3_totals_source = df3[pair_operation_scope.loc[df3.index]].copy() if len(df3) else df3
    pair3_totals = pair3_totals_source.groupby(["cu", "_pair"], sort=False).agg(
        vol_sum=("volumen_usd", "sum"), total=("cu", "size"), margin=("_margin", "sum"),
    ) if len(pair3_totals_source) else pd.DataFrame()

    for cu, row in agg.iterrows():
        cu = str(cu)
        fx = float(row["tc_med"]) if pd.notna(row["tc_med"]) else (float(spot_fallback) if spot_fallback else None)
        pm = per_month.get(cu, {})
        monthly = [{"month": k, "label": label_by_key[k], "active": k in pm,
                    "ops": pm.get(k, {}).get("ops", 0),
                    "volumeUsd": round(pm.get(k, {}).get("vol", 0.0), 2),
                    "rofPen": round(pm.get(k, {}).get("rof", 0.0), 2),
                    "spreadAvgBps": pm.get(k, {}).get("spread")} for k in window_keys]
        annual_monthly = [{
            "month": key,
            "year": int(key[:4]),
            "monthNumber": int(key[5:7]),
            "label": annual_label_by_key[key],
            "active": key in pm,
            "ops": pm.get(key, {}).get("ops", 0),
            "volumeUsd": round(pm.get(key, {}).get("vol", 0.0), 2),
            "rofPen": round(pm.get(key, {}).get("rof", 0.0), 2),
            "spreadAvgBps": pm.get(key, {}).get("spread"),
        } for key in annual_keys]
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

        spreads_by_pair: dict[str, dict] = {}
        if len(pair_totals):
            try:
                client_pairs = pair_totals.xs(cu, level=0)
            except KeyError:
                client_pairs = pd.DataFrame()
            for raw_pair, totals_row in client_pairs.iterrows():
                pair = str(raw_pair or "").strip().upper()
                if not pair:
                    continue
                pair_row = pair_agg.loc[(cu, raw_pair)] if len(pair_agg) and (cu, raw_pair) in pair_agg.index else None
                pair3_row = None
                if len(pair3_agg) and (cu, raw_pair) in pair3_agg.index:
                    pair3_row = pair3_agg.loc[(cu, raw_pair)]
                pair3_total = pair3_totals.loc[(cu, raw_pair)] if len(pair3_totals) and (cu, raw_pair) in pair3_totals.index else None
                ppm = pair_per_month.get(cu, {}).get(pair, {})
                pair_monthly = [{
                    "month": key, "label": label_by_key[key], "active": key in ppm,
                    "ops": ppm.get(key, {}).get("ops", 0),
                    "volumeUsd": round(ppm.get(key, {}).get("vol", 0.0), 2),
                    "volumeDiv": round(ppm.get(key, {}).get("vol_div"), 2) if ppm.get(key, {}).get("vol_div") is not None else None,
                    "rofPen": round(ppm.get(key, {}).get("rof", 0.0), 2),
                    "spreadAvgBps": ppm.get(key, {}).get("spread"),
                } for key in window_keys]
                pair_annual = [{
                    "month": key, "year": int(key[:4]), "monthNumber": int(key[5:7]),
                    "label": annual_label_by_key[key], "active": key in ppm,
                    "ops": ppm.get(key, {}).get("ops", 0),
                    "volumeUsd": round(ppm.get(key, {}).get("vol", 0.0), 2),
                    "volumeDiv": round(ppm.get(key, {}).get("vol_div"), 2) if ppm.get(key, {}).get("vol_div") is not None else None,
                    "rofPen": round(ppm.get(key, {}).get("rof", 0.0), 2),
                    "spreadAvgBps": ppm.get(key, {}).get("spread"),
                } for key in annual_keys]
                pair_active = sorted(ppm.keys())
                pair_last = totals_row["last"]
                pair_months_since = (
                    _months_between(pair_last.date().replace(day=1), today.replace(day=1))
                    if pd.notna(pair_last) else None
                )
                pair_risk, pair_risk_reason = detect_risk(pair_active, today)
                pair_volume = float(totals_row["vol_sum"] or 0.0)
                pair_volume_div = float(totals_row["vol_div_sum"]) if pd.notna(totals_row["vol_div_sum"]) else None
                pair_margin = float(totals_row["margin"] or 0.0)
                pair_total = int(totals_row["total"] or 0)
                pair_compra = int(totals_row["compra"] or 0)
                spreads_by_pair[pair] = {
                    "monthly": pair_monthly,
                    "annualMonthly": pair_annual,
                    "comparisonYears": [today.year - 1, today.year],
                    "channels": pair_channels.get((cu, pair), []),
                    "channelSource": "OA" if pair != "USD/PEN" and "OA" in pair_channels.get((cu, pair), []) else (", ".join(pair_channels.get((cu, pair), [])) or None),
                    "activeMonths12m": sum(1 for item in pair_monthly if item["active"]),
                    "operatedMonths": pair_active,
                    "totalOps": pair_total,
                    "firstOp": totals_row["first"].strftime("%Y-%m-%d") if pd.notna(totals_row["first"]) else None,
                    "lastOp": pair_last.strftime("%Y-%m-%d") if pd.notna(pair_last) else None,
                    "monthsSinceLast": pair_months_since,
                    "risk": bool(pair_risk),
                    "riskReason": pair_risk_reason,
                    "spreadMin": sv(pair_row["spread_min"] if pair_row is not None else None),
                    "spreadMedian": sv(pair_row["spread_med"] if pair_row is not None else None),
                    "spreadAvg": sv(pair_row["spread_avg"] if pair_row is not None else None),
                    "spreadMax": sv(pair_row["spread_max"] if pair_row is not None else None),
                    "spreadMin3m": sv(pair3_row["spread_min"] if pair3_row is not None else None),
                    "spreadAvg3m": sv(pair3_row["spread_avg"] if pair3_row is not None else None),
                    "spreadMax3m": sv(pair3_row["spread_max"] if pair3_row is not None else None),
                    "operations": int(pair_row["operations"] or 0) if pair_row is not None else 0,
                    "operations3m": int(pair3_row["operations"] or 0) if pair3_row is not None else 0,
                    "volumeUsd": round(pair_volume, 2),
                    "volumeDiv": round(pair_volume_div, 2) if pair_volume_div is not None else None,
                    "volumePen": round(pair_volume * fx, 2) if fx else None,
                    "volumeUsd3m": round(float(pair3_total["vol_sum"]), 2) if pair3_total is not None else 0.0,
                    "totalRevenue": round(pair_margin, 2),
                    "totalRevenue3m": round(float(pair3_total["margin"]), 2) if pair3_total is not None else 0.0,
                    "totalRofPen": round(pair_margin, 2),
                    "totalRofPen3m": round(float(pair3_total["margin"]), 2) if pair3_total is not None else 0.0,
                    "compraOps": pair_compra,
                    "ventaOps": pair_total - pair_compra,
                }

        # 3-month stats
        r3 = agg3.loc[cu] if cu in agg3.index else None
        vol3 = float(r3["vol_sum"]) if r3 is not None and pd.notna(r3["vol_sum"]) else 0.0
        margin3 = float(r3["margin"]) if r3 is not None and pd.notna(r3["margin"]) else 0.0

        out[cu] = {
            "monthly": monthly, "annualMonthly": annual_monthly,
            "spreadsByPair": spreads_by_pair,
            "comparisonYears": [today.year - 1, today.year],
            "activeMonths12m": sum(1 for m in monthly if m["active"]),
            "operatedMonths": all_active, "totalOps": total,
            "firstOp": row["first"].strftime("%Y-%m-%d") if pd.notna(row["first"]) else None,
            "lastOp":  last_op.strftime("%Y-%m-%d")     if pd.notna(last_op)    else None,
            "monthsSinceLast": months_since, "risk": bool(risk), "riskReason": risk_reason,
            "spreadMin": sv(float(row["spread_min"]) if pd.notna(row["spread_min"]) else None),
            "spreadMedian": sv(float(row["spread_med"]) if pd.notna(row["spread_med"]) else None),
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
            "totalRofPen": round(margin_usd, 2),
            "totalRofPen3m": round(margin3, 2),
            "fx": round(fx, 4) if fx else None,
            "compraOps": compra, "ventaOps": total - compra,
        }
    return out

