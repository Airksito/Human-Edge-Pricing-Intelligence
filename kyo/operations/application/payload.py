"""pipeline/payload.py — Ensambla el JSON que consume el frontend.
Migrado de web_server._build_frontend_payload + helpers.
"""

from __future__ import annotations
import math
import numpy as np
import pandas as pd

from kyo.operations.domain import catalog
from kyo.operations.domain.models import CleanResult
from kyo.pricing.domain.service import calculate_acceptance_probability
from kyo.clients.domain.activity import build_client_activity


HIERARCHY_FIELDS = (
    "cartera", "level2", "level3", "ejecutivo", "trader",
    "oficina", "structure", "typology_group", "grupo_economico",
    "cliente_legal",
)


def build(
    filename: str,
    clean: CleanResult,
    tx_features: pd.DataFrame,
    profiles: pd.DataFrame,
    model_results: dict,
) -> dict:
    tx_groups = {str(cu): g for cu, g in tx_features.groupby("cu", sort=False)}
    empty_tx  = tx_features.iloc[0:0]

    clients = [
        _profile_to_client(row, tx_groups.get(str(row.get("cu")), empty_tx))
        for _, row in profiles.iterrows()
    ]

    portfolio_map, carteras = _portfolio_maps(clean.df)
    activity = build_client_activity(clean.df)

    for c in clients:
        pm = portfolio_map.get(c["cu"]) or {}
        c["cartera"]   = pm.get("cartera") or c.get("trader") or ""
        for field in HIERARCHY_FIELDS[1:]:
            c[field] = pm.get(field) or (c.get(field) if field == "trader" else "") or ""
        c["activity"]  = activity.get(c["cu"])
        # Real Estate: "0" en Grupo Económico es el placeholder de "sin grupo
        # asignado" del Excel de origen, no un grupo real. Mostrarlo tal cual deja
        # indistinguibles a varios clientes distintos; se cae al nombre legal.
        ge = c["grupo_economico"].strip()
        c["grupoEconomicoDisplay"] = c["cliente_legal"] if ge in ("", "0") else c["grupo_economico"]

    all_quotes = _build_all_quotes(tx_features, {c["cu"]: c["name"] for c in clients})

    df = clean.df
    products = [p for p in catalog.PRODUCT_CATALOG if p in set(df["producto"].dropna().astype(str))] if "producto" in df else catalog.PRODUCT_CATALOG
    # Si no hay columna trader pero sí cartera, usar cartera como dimensión de filtro
    trader_col = "trader" if "trader" in df.columns else ("cartera" if "cartera" in df.columns else None)
    traders  = sorted(df[trader_col].dropna().unique().tolist()) if trader_col else catalog.TRADERS
    channels = sorted(set(df["canal"].dropna().astype(str).tolist()) | set(catalog.CHANNELS)) if "canal" in df else catalog.CHANNELS
    tipo     = sorted(set(df["tipo_ope"].dropna().astype(str).tolist()) | set(catalog.OPERATION_TYPES)) if "tipo_ope" in df else catalog.OPERATION_TYPES

    return {
        "mode": "uploaded",
        "filename": filename,
        "clients": clients,
        "operations": [],
        "operationsCount": len(df),
        "allQuotes": all_quotes,
        "products": products,
        "channels": channels,
        "traders": traders,
        "carteras": carteras,
        "tipo": tipo,
        "meta": clean.meta,
        "model": {
            "trained":     bool(model_results.get("trained")),
            "type":        model_results.get("model_type"),
            "message":     model_results.get("message"),
            "diagnostics": model_results.get("diagnostics", {}),
        },
    }


# ------------------------------------------------------------------
# Portfolio map
# ------------------------------------------------------------------

def _portfolio_maps(df: pd.DataFrame) -> tuple[dict, list]:
    client_map: dict = {}
    carteras:   dict = {}
    if df is None or len(df) == 0:
        return client_map, []

    has_cart = "cartera" in df.columns
    has_eje = "ejecutivo" in df.columns
    dimension_maps = {
        field: _mode_map(df, "cu", field)
        for field in HIERARCHY_FIELDS
        if field in df.columns
    }

    for cu in df["cu"].dropna().unique():
        s = str(cu)
        client_map[s] = {
            field: values.get(s, "")
            for field, values in dimension_maps.items()
        }

    if has_cart:
        sub = df[["cartera"] + (["ejecutivo"] if has_eje else [])].dropna(subset=["cartera"])
        if has_eje:
            for cart, grp in sub.groupby("cartera", sort=False)["ejecutivo"]:
                ejes = {str(x) for x in grp.dropna().unique() if str(x) not in ("None", "nan", "")}
                carteras[str(cart)] = ejes
        else:
            for cart in sub["cartera"].dropna().unique():
                carteras[str(cart)] = set()

    catalog = [{"cartera": c, "ejecutivos": sorted(e)} for c, e in sorted(carteras.items())]
    return client_map, catalog


def _mode_map(df, key, val) -> dict:
    if key not in df.columns or val not in df.columns:
        return {}
    sub = df[[key, val]].dropna(subset=[key, val])
    if len(sub) == 0:
        return {}
    counts = sub.groupby([key, val], sort=False).size().reset_index(name="_n")
    counts = counts.sort_values("_n", kind="stable").drop_duplicates(key, keep="last")
    return {str(k): str(v) for k, v in zip(counts[key], counts[val])}


# ------------------------------------------------------------------
# allQuotes (feed de cotizaciones recientes)
# ------------------------------------------------------------------

def _build_all_quotes(tx_features: pd.DataFrame, name_by_cu: dict, per_client: int = 60) -> list:
    df = tx_features
    if df is None or "cu" not in df.columns or len(df) == 0:
        return []
    # Foco USD/PEN spot: el libro de cotizaciones refleja operaciones USD/PEN con
    # spread real (col J). Las divisas (EUR/PEN) son otra gestión y se excluyen aquí;
    # se descarta cualquier fila sin spread ("elimina spot que no refleje spread").
    if "moneda" in df.columns:
        df = df[df["moneda"].astype(str) == "USD/PEN"]
    if "spread" in df.columns:
        sp = pd.to_numeric(df["spread"], errors="coerce")
        df = df[sp.notna() & (sp != 0)]
    if len(df) == 0:
        return []
    if "fecha_laboral" in df.columns:
        df = df.sort_values("fecha_laboral", ascending=False, na_position="last")
    # per_client alto: muestra el historial completo de la gran mayoría de clientes
    # (mediana ~21 ops) acotando solo a los hiperactivos para no inflar el payload.
    df = df.groupby("cu", sort=False).head(per_client).reset_index(drop=True)
    n = len(df)
    if n == 0:
        return []

    _BAD = ("", "nan", "None", "NaT")

    def _str(name, default):
        if name not in df.columns:
            return [default] * n
        v = df[name]; s = v.astype(str)
        return s.mask(v.isna() | s.str.strip().isin(_BAD), default).tolist()

    def _num(name, nd=None):
        if name not in df.columns:
            return [0.0] * n
        v = pd.to_numeric(df[name], errors="coerce").fillna(0.0).replace([np.inf, -np.inf], 0.0)
        return (v.round(nd) if nd is not None else v).astype(float).tolist()

    def _safe_float(v):
        try:
            f = float(v)
            return 0.0 if (math.isnan(f) or math.isinf(f)) else f
        except Exception:
            return 0.0

    fecha_dt = pd.to_datetime(df["fecha_laboral"], errors="coerce") if "fecha_laboral" in df.columns else pd.Series([pd.NaT]*n)
    date_disp = fecha_dt.dt.strftime("%d %b").where(fecha_dt.notna(), "—").tolist()
    # ISO (YYYY-MM-DD) para que el filtro por mes del frontend funcione.
    fecha_iso = fecha_dt.dt.strftime("%Y-%m-%d").where(fecha_dt.notna(), "").tolist()
    cu     = [str(x) for x in df["cu"].tolist()]
    ticket = _str("ticket", "")
    prod, pair, tipo = _str("producto","Spot"), _str("moneda","USD/PEN"), _str("tipo_ope","Compra")
    vol, spread      = _num("volumen_usd"), _num("spread", 1)
    canal            = _str("canal","Mesa de dinero")
    # Trader = "Trader Cartera Actual" (col T → cartera), no la constante "Mesa FX".
    cartera = _str("cartera", "")
    ejec    = _str("ejecutivo", "")
    # TC mostrado = precio transado al cliente (USD/PENTR, col M); cae a mercado (col K).
    tc_tr  = _num("usd_pen_tr", 4)
    tc_mkt = _num("usd_pen", 4)

    out = []
    for i in range(n):
        t = ticket[i]
        trader_i = cartera[i] or ejec[i] or "Mesa FX"
        tc_i = tc_tr[i] if tc_tr[i] else tc_mkt[i]
        out.append({
            "id": t if t and t not in _BAD else f"Q{90000+i}",
            "date": date_disp[i], "fecha": fecha_iso[i], "product": prod[i], "pair": pair[i], "tipo": tipo[i],
            "volumeUSD": vol[i], "spreadQuoted": spread[i], "tc": tc_i, "accepted": True,
            "counteroffer": False, "counterSpread": None, "finalSpread": spread[i],
            "trader": trader_i, "channel": canal[i], "volatility": "Estable", "reason": None,
            "cu": cu[i], "clientName": name_by_cu.get(cu[i], cu[i]), "status": "Aceptada",
        })
    return out


# ------------------------------------------------------------------
# Client object
# ------------------------------------------------------------------

def _profile_to_client(row, g: pd.DataFrame) -> dict:
    cu     = row.get("cu")
    spot_g = g
    if "producto" in g.columns:
        prod = g["producto"].astype(str).str.strip().str.lower()
        spot_g = g[prod.isin(("spot", "trading"))]
    spread = spot_g["spread"].dropna() if "spread" in spot_g.columns else pd.Series([], dtype=float)
    median = float((spread.median() if len(spread) else row.get("median_spread")) or 12.0)
    avg_s  = float((spread.mean() if len(spread) else row.get("avg_spread")) or median)
    std_s  = float((spread.std(ddof=0) if len(spread) else row.get("spread_std")) or 0.0)
    max_s = float(spread.max()) if len(spread) else float(row.get("max_spread") or median)
    threshold = max(median + 2.0, max_s, avg_s + max(std_s * 1.5, 1.5))

    arch = _segment_to_arch(row.get("client_segment"))

    offer = {"proposed_spread": median, "amount_usd": float(row.get("avg_volume_usd") or 0),
             "product": row.get("main_producto"), "market_context": "Estable"}
    acceptance = calculate_acceptance_probability(row.to_dict(), offer, median)

    return {
        "cu": str(cu),
        "name": str(row.get("nombre_cliente") or cu),
        "sector": str(row.get("volume_tier") or "Cliente"),
        "segment": str(row.get("client_segment") or "Cliente"),
        "arch": arch,
        "pair": str(row.get("main_moneda") or "USD/PEN"),
        "product": str(row.get("main_producto") or "Spot"),
        "trader": str(row.get("main_trader") or "Mesa FX"),
        "pen": 0,
        "vol": float(row.get("avg_volume_usd") or 0),
        "scores": {
            "price": _s100(row.get("price_sensitivity_proxy")),
            "rel":   _s100(row.get("relationship_depth_score")),
            "soph":  _s100(row.get("sophistication_score")),
            "urg":   _s100(row.get("urgency_proxy_score")),
            "neg":   _s100(row.get("negotiation_proxy_score")),
            "risk":  _s100(row.get("risk_appetite_proxy")),
        },
        "stats": {
            "medianAccepted":     round(median, 1),
            "avgAcceptedSpread":  round(avg_s, 1),
            "avgRejectedSpread":  round(threshold + 2.0, 1),
            "spreadThreshold":    round(threshold, 1),
            "acceptanceRate":     int(round(acceptance * 100)),
            "rejectionRate":      int(round((1 - acceptance) * 100)),
            "counterofferRate":   _s100(row.get("negotiation_proxy_score")),
            "totalTransactions":  int(row.get("total_transactions") or len(g)),
            "totalQuotes":        int(row.get("total_transactions") or len(g)),
            "totalVolumeUSD":     float(row.get("total_volume_usd") or 0),
            "avgTicketUSD":       float(row.get("avg_volume_usd") or 0),
            "activeDays":         int(row.get("active_days") or 0),
            "relationshipAge":    0,
            "mainTrader":         str(row.get("main_trader") or "Mesa FX"),
            "mainProduct":        str(row.get("main_producto") or "Spot"),
            "mainPair":           str(row.get("main_moneda") or "USD/PEN"),
        },
        "histogram":          _spread_histogram(spread),
        "productMix":         _product_mix(g),
        "rejectedQuoteNotes": [],
        "notes": [],
    }


def _segment_to_arch(segment) -> str:
    s = str(segment or "").lower()
    if "price" in s:        return "sensible"
    if "sophisticated" in s: return "sofisticado"
    if "opportunistic" in s: return "oportunista"
    if "relationship" in s or "strategic" in s: return "relacional"
    if "low-data" in s or "occasional" in s: return "urgente"
    return "negociador"


def _s100(value, default=50) -> int:
    try:
        return int(round((float(value) - 1.0) / 4.0 * 100))
    except Exception:
        return default


def _spread_histogram(spread: pd.Series) -> list[int]:
    values = [float(v) for v in spread.dropna().tolist()]
    if not values:
        return [0] * 9
    lo, hi = min(values), max(values)
    if hi <= lo:
        out = [0] * 9; out[4] = len(values); return out
    buckets = [0] * 9
    for v in values:
        buckets[min(8, int((v - lo) / (hi - lo) * 9))] += 1
    return buckets


def _product_mix(g: pd.DataFrame) -> dict:
    counts = g["producto"].fillna("Spot").astype(str).value_counts() if "producto" in g.columns else pd.Series({"Spot": 1})
    total  = float(counts.sum() or 1)
    mix    = {p: 0 for p in catalog.PRODUCTS}
    for prod, cnt in counts.items():
        mix[str(prod)] = int(round(float(cnt) / total * 100))
    diff = 100 - sum(mix.values())
    if mix:
        mix[max(mix, key=mix.get)] += diff
    return mix
