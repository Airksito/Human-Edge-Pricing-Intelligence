"""Construccion del workbook Excel que compila todos los outputs de Human Edge.

El modulo no depende de FastAPI: la API y el script local usan exactamente la
misma funcion, evitando que el exportable y la aplicacion diverjan.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from io import BytesIO
import json
import math
from typing import Any

import numpy as np
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from kyo.pricing.domain.service import calculate_acceptance_probability


SHEET_MAP = [
    ("00_Indice", "Inventario y trazabilidad de las hojas incluidas."),
    ("01_Operaciones", "Dataset limpio normalizado usado por Human Edge."),
    ("02_Features_Operacion", "Variables derivadas por operacion usadas por los modelos."),
    ("03_Features_Cliente", "Agregados historicos calculados por cliente."),
    ("04_Perfiles", "Scores, segmentos y perfiles conductuales por cliente."),
    ("05_Rangos_Spread", "Minimo, percentiles, mediana, promedio, maximo y umbral por cliente."),
    ("06_Aceptacion", "Probabilidad simulada de aceptacion al spread de referencia; no es LogReg."),
    ("07_Mix_Productos", "Participacion de operaciones y volumen por cliente y producto."),
    ("08_Dias_Semana", "Frecuencia historica de operacion por cliente y dia habil."),
    ("09_Calendario", "Probabilidad diaria futura de operar, generada por el modelo Featured."),
    ("10_Modelo_Operacion", "Estado, diagnosticos y configuracion del ensemble de operacion."),
    ("11_LogReg_Coef", "Coeficientes de LogisticRegression para probabilidad de operar."),
    ("12_GB_Importancia", "Importancia de variables del GradientBoosting del ensemble."),
    ("13_Modelo_Spread", "Diagnosticos del RandomForest de benchmark historico de spread."),
    ("14_Quotes_UI", "Feed de cotizaciones/operaciones recientes enviado al frontend."),
    ("15_Clientes_UI", "Salida final por cliente consumida por la interfaz, aplanada."),
]


def build_kyo_workbook(
    *,
    clean: pd.DataFrame,
    tx_features: pd.DataFrame | None,
    client_features: pd.DataFrame | None,
    profiles: pd.DataFrame | None,
    payload: dict | None,
    spread_model_results: dict | None,
    featured_model: dict | None,
    filename: str | None = None,
    calendar_start: date | None = None,
    calendar_days: int = 31,
) -> bytes:
    """Devuelve un .xlsx en memoria con todos los outputs procesados de Human Edge."""
    clean = _frame(clean)
    tx_features = _frame(tx_features)
    client_features = _frame(client_features)
    profiles = _frame(profiles)
    payload = payload or {}
    spread_model_results = spread_model_results or {}
    featured_model = featured_model or {"trained": False}
    calendar_start = calendar_start or date.today()
    calendar_end = calendar_start + timedelta(days=max(1, int(calendar_days)))

    clients_ui = payload.get("clients") if isinstance(payload.get("clients"), list) else []
    quotes_ui = payload.get("allQuotes") if isinstance(payload.get("allQuotes"), list) else []

    frames: dict[str, pd.DataFrame] = {
        "00_Indice": pd.DataFrame(),
        "01_Operaciones": clean,
        "02_Features_Operacion": tx_features,
        "03_Features_Cliente": client_features,
        "04_Perfiles": profiles,
        "05_Rangos_Spread": _spread_ranges(tx_features, profiles),
        "06_Aceptacion": _acceptance_frame(profiles, tx_features),
        "07_Mix_Productos": _product_mix(clean),
        "08_Dias_Semana": _weekday_frame(clean),
        "09_Calendario": _calendar_frame(clean, featured_model, calendar_start, calendar_end),
        "10_Modelo_Operacion": _featured_metadata(featured_model),
        "11_LogReg_Coef": _logreg_coefficients(featured_model),
        "12_GB_Importancia": _gb_importances(featured_model),
        "13_Modelo_Spread": _spread_model_metadata(spread_model_results),
        "14_Quotes_UI": _records_frame(quotes_ui),
        "15_Clientes_UI": _records_frame(clients_ui),
    }
    frames["00_Indice"] = _index_frame(
        frames, filename, clean, featured_model, spread_model_results,
        calendar_start, calendar_end,
    )

    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl", datetime_format="yyyy-mm-dd hh:mm:ss") as writer:
        for sheet_name, _description in SHEET_MAP:
            df = _excel_safe(frames.get(sheet_name, pd.DataFrame()))
            if df.shape[1] == 0:
                df = pd.DataFrame({"estado": ["Sin datos disponibles"]})
            df.to_excel(writer, sheet_name=sheet_name, index=False)
            _format_sheet(writer.book[sheet_name], len(df), len(df.columns))
    return output.getvalue()


def _index_frame(frames, filename, clean, featured, spread_model, start, end) -> pd.DataFrame:
    meta = {
        "archivo_origen": filename or "",
        "generado_en": datetime.now().isoformat(timespec="seconds"),
        "filas_operaciones": len(clean),
        "clientes": int(clean["cu"].nunique()) if "cu" in clean else 0,
        "modelo_operacion_entrenado": bool(featured.get("trained")),
        "modelo_spread_entrenado": bool(spread_model.get("trained")),
        "calendario_desde": start.isoformat(),
        "calendario_hasta": end.isoformat(),
    }
    rows = []
    descriptions = dict(SHEET_MAP)
    for sheet, description in SHEET_MAP:
        rows.append({
            "tipo_registro": "HOJA",
            "hoja": sheet,
            "campo": "*",
            "tipo_dato": "",
            "descripcion": description,
            "archivo_origen": meta["archivo_origen"],
            "generado_en": meta["generado_en"],
            "filas_operaciones": meta["filas_operaciones"],
            "clientes": meta["clientes"],
            "modelo_operacion_entrenado": meta["modelo_operacion_entrenado"],
            "modelo_spread_entrenado": meta["modelo_spread_entrenado"],
            "calendario_desde": meta["calendario_desde"],
            "calendario_hasta": meta["calendario_hasta"],
        })
        frame = frames.get(sheet)
        if isinstance(frame, pd.DataFrame):
            for column in frame.columns:
                rows.append({
                    "tipo_registro": "CAMPO",
                    "hoja": sheet,
                    "campo": str(column),
                    "tipo_dato": str(frame[column].dtype),
                    "descripcion": _field_description(str(column), descriptions[sheet]),
                    "archivo_origen": meta["archivo_origen"],
                    "generado_en": meta["generado_en"],
                    "filas_operaciones": meta["filas_operaciones"],
                    "clientes": meta["clientes"],
                    "modelo_operacion_entrenado": meta["modelo_operacion_entrenado"],
                    "modelo_spread_entrenado": meta["modelo_spread_entrenado"],
                    "calendario_desde": meta["calendario_desde"],
                    "calendario_hasta": meta["calendario_hasta"],
                })
    return pd.DataFrame(rows)


def _field_description(column: str, sheet_description: str) -> str:
    known = {
        "cu": "Identificador unico del cliente.",
        "fecha": "Fecha ISO del registro o pronostico.",
        "fecha_laboral": "Fecha y hora normalizada de la operacion.",
        "spread": "Spread observado en puntos basicos.",
        "spread_referencia_bps": "Spread benchmark usado para simular aceptacion.",
        "probabilidad_aceptacion": "Probabilidad decimal simulada de aceptar la cotizacion.",
        "porcentaje_aceptacion": "Probabilidad de aceptacion expresada en porcentaje.",
        "probabilidad_operar": "Probabilidad decimal del ensemble de operar ese dia.",
        "porcentaje_operar": "Probabilidad de operar expresada en porcentaje.",
        "coef_estandarizado": "Coeficiente LogReg sobre la variable estandarizada.",
        "coef_escala_original": "Coeficiente LogReg convertido a la escala original.",
        "importancia": "Importancia relativa reportada por GradientBoosting.",
        "umbral_riesgo_spread": "Mayor entre maximo historico, mediana+2 y promedio+1.5 desviaciones.",
    }
    return known.get(column, f"Campo de la salida: {sheet_description}")


def _spread_ranges(tx: pd.DataFrame, profiles: pd.DataFrame) -> pd.DataFrame:
    if tx.empty or "cu" not in tx or "spread" not in tx:
        return pd.DataFrame()
    work = tx.copy()
    if "producto" in work:
        work = work[work["producto"].astype(str).str.strip().str.lower().isin(("spot", "trading", "divisas"))]
    work["spread"] = pd.to_numeric(work["spread"], errors="coerce")
    work = work.dropna(subset=["spread"])
    if work.empty:
        return pd.DataFrame()
    agg = work.groupby("cu")["spread"].agg(
        operaciones="count", spread_min="min", spread_p25=lambda s: s.quantile(.25),
        spread_mediana="median", spread_promedio="mean",
        spread_p75=lambda s: s.quantile(.75), spread_max="max", spread_std="std",
    ).reset_index()
    if not profiles.empty and "cu" in profiles:
        keep = [c for c in ("cu", "nombre_cliente", "main_producto", "main_moneda", "client_segment") if c in profiles]
        agg = profiles[keep].drop_duplicates("cu").merge(agg, on="cu", how="right")
    agg["umbral_riesgo_spread"] = np.maximum.reduce([
        agg["spread_mediana"].fillna(0) + 2.0,
        agg["spread_max"].fillna(0),
        agg["spread_promedio"].fillna(0) + np.maximum(agg["spread_std"].fillna(0) * 1.5, 1.5),
    ])
    return agg


def _acceptance_frame(profiles: pd.DataFrame, tx: pd.DataFrame) -> pd.DataFrame:
    if profiles.empty or "cu" not in profiles:
        return pd.DataFrame()
    median_map = {}
    if not tx.empty and {"cu", "spread"}.issubset(tx.columns):
        median_map = pd.to_numeric(tx["spread"], errors="coerce").groupby(tx["cu"]).median().to_dict()
    rows = []
    for _, row in profiles.iterrows():
        profile = row.to_dict()
        cu = row.get("cu")
        benchmark = _finite(median_map.get(cu, row.get("median_spread", row.get("avg_spread", 0))))
        offer = {
            "proposed_spread": benchmark,
            "amount_usd": _finite(row.get("avg_volume_usd")),
            "product": row.get("main_producto"),
            "market_context": "Estable",
        }
        probability = calculate_acceptance_probability(profile, offer, benchmark)
        rows.append({
            "cu": cu, "nombre_cliente": row.get("nombre_cliente"),
            "producto_referencia": row.get("main_producto"),
            "spread_referencia_bps": benchmark,
            "volumen_referencia_usd": offer["amount_usd"],
            "probabilidad_aceptacion": probability,
            "porcentaje_aceptacion": probability * 100,
            "metodo": "Funcion logistica simulada (services.pricing)",
            "advertencia": "Proxy de decision; no fue entrenado con rechazos reales.",
        })
    return pd.DataFrame(rows)


def _product_mix(clean: pd.DataFrame) -> pd.DataFrame:
    if clean.empty or "cu" not in clean or "producto" not in clean:
        return pd.DataFrame()
    work = clean.copy()
    work["producto"] = work["producto"].fillna("Sin producto").astype(str)
    work["volumen_usd"] = pd.to_numeric(work.get("volumen_usd", 0), errors="coerce").fillna(0)
    out = work.groupby(["cu", "producto"], dropna=False).agg(
        operaciones=("producto", "size"), volumen_usd=("volumen_usd", "sum")
    ).reset_index()
    totals = out.groupby("cu").agg(total_operaciones=("operaciones", "sum"), total_volumen_usd=("volumen_usd", "sum"))
    out = out.join(totals, on="cu")
    out["mix_operaciones_pct"] = np.where(out["total_operaciones"] > 0, out["operaciones"] / out["total_operaciones"] * 100, 0)
    out["mix_volumen_pct"] = np.where(out["total_volumen_usd"] > 0, out["volumen_usd"] / out["total_volumen_usd"] * 100, 0)
    return out


def _weekday_frame(clean: pd.DataFrame) -> pd.DataFrame:
    if clean.empty or "cu" not in clean or "fecha_laboral" not in clean:
        return pd.DataFrame()
    work = clean[[c for c in ("cu", "nombre_cliente", "fecha_laboral") if c in clean]].copy()
    work["fecha_laboral"] = pd.to_datetime(work["fecha_laboral"], errors="coerce")
    work = work.dropna(subset=["fecha_laboral"])
    work["dia_num"] = work["fecha_laboral"].dt.dayofweek
    labels = {0: "Lunes", 1: "Martes", 2: "Miercoles", 3: "Jueves", 4: "Viernes", 5: "Sabado", 6: "Domingo"}
    work["dia_semana"] = work["dia_num"].map(labels)
    group_cols = [c for c in ("cu", "nombre_cliente", "dia_num", "dia_semana") if c in work]
    out = work.groupby(group_cols, dropna=False).size().reset_index(name="operaciones")
    out["total_cliente"] = out.groupby("cu")["operaciones"].transform("sum")
    out["frecuencia_pct"] = np.where(out["total_cliente"] > 0, out["operaciones"] / out["total_cliente"] * 100, 0)
    return out.sort_values(["cu", "dia_num"])


def _calendar_frame(clean, featured, start, end) -> pd.DataFrame:
    if clean.empty:
        return pd.DataFrame()
    from kyo.forecasting.application.service import predict_featured_calendar
    result = predict_featured_calendar(clean, featured, start, end, threshold=0.0)
    rows = []
    for day, clients in (result.get("days") or {}).items():
        for item in clients:
            rows.append({
                "fecha": day, "cu": item.get("cu"),
                "probabilidad_operar": item.get("probability"),
                "porcentaje_operar": _finite(item.get("probability")) * 100,
                "direccion_esperada": item.get("direction"),
                "producto_esperado": item.get("product"),
                "monto_estimado_usd": item.get("amountUsd"),
                "modelo_entrenado": bool(result.get("modelTrained")),
            })
    return pd.DataFrame(rows)


def _featured_metadata(model: dict) -> pd.DataFrame:
    excluded = {"logreg", "gb"}
    rows = [{"parametro": k, "valor": _scalar(v)} for k, v in model.items() if k not in excluded]
    rows.extend([
        {"parametro": "arquitectura", "valor": "0.5 LogisticRegression + 0.5 GradientBoostingClassifier"},
        {"parametro": "objetivo", "valor": "P(cliente opera en un dia habil)"},
    ])
    return pd.DataFrame(rows)


def _logreg_coefficients(model: dict) -> pd.DataFrame:
    if not model.get("trained") or model.get("logreg") is None:
        return pd.DataFrame()
    from kyo.forecasting.application.service import FEATURES
    pipe = model["logreg"]
    clf, scaler = pipe.named_steps["clf"], pipe.named_steps["scale"]
    coef = clf.coef_[0]
    scale = np.where(scaler.scale_ == 0, 1.0, scaler.scale_)
    raw_coef = coef / scale
    raw_intercept = float(clf.intercept_[0] - np.sum(coef * scaler.mean_ / scale))
    rows = [{
        "feature": f, "coef_estandarizado": float(coef[i]),
        "media_entrenamiento": float(scaler.mean_[i]), "desv_entrenamiento": float(scale[i]),
        "coef_escala_original": float(raw_coef[i]), "intercepto_escala_original": raw_intercept,
    } for i, f in enumerate(FEATURES)]
    return pd.DataFrame(rows)


def _gb_importances(model: dict) -> pd.DataFrame:
    if not model.get("trained") or model.get("gb") is None:
        return pd.DataFrame()
    from kyo.forecasting.application.service import FEATURES
    return pd.DataFrame({"feature": FEATURES, "importancia": model["gb"].feature_importances_}).sort_values("importancia", ascending=False)


def _spread_model_metadata(model: dict) -> pd.DataFrame:
    rows = []
    for k, v in model.items():
        if k in {"model", "client_median_lookup"}:
            continue
        if k == "diagnostics" and isinstance(v, dict):
            rows.extend({"parametro": f"diagnostico.{dk}", "valor": _scalar(dv)} for dk, dv in v.items())
        else:
            rows.append({"parametro": k, "valor": _scalar(v)})
    return pd.DataFrame(rows)


def _records_frame(records: list[dict]) -> pd.DataFrame:
    if not records:
        return pd.DataFrame()
    return pd.json_normalize(records, sep=".")


def _frame(value) -> pd.DataFrame:
    return value.copy() if isinstance(value, pd.DataFrame) else pd.DataFrame()


def _finite(value) -> float:
    try:
        value = float(value)
        return value if math.isfinite(value) else 0.0
    except (TypeError, ValueError):
        return 0.0


def _scalar(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool, datetime, date)) or value is None:
        return value
    if isinstance(value, (list, tuple, set, dict)):
        return json.dumps(value, ensure_ascii=False, default=str)
    return str(value)


def _excel_safe(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_datetime64tz_dtype(out[col].dtype):
            out[col] = out[col].dt.tz_localize(None)
        elif out[col].dtype == "object":
            out[col] = out[col].map(_scalar)
    return out.replace([np.inf, -np.inf], np.nan)


def _format_sheet(ws, rows: int, cols: int) -> None:
    fill = PatternFill("solid", fgColor="173D34")
    for cell in ws[1]:
        cell.fill = fill
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(vertical="center")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(max(cols, 1))}{max(rows + 1, 1)}"
    for idx in range(1, cols + 1):
        values = [ws.cell(row=r, column=idx).value for r in range(1, min(rows + 1, 250) + 1)]
        width = min(max((len(str(v)) for v in values if v is not None), default=10) + 2, 42)
        ws.column_dimensions[get_column_letter(idx)].width = width

