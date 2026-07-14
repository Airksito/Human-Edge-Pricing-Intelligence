from __future__ import annotations

import calendar
import io
import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from typing import Iterable

import pandas as pd


MONTHS = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]
MONTH_KEYS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}

OPS_MAP = {
    "fecha laboral": "date", "feclaboral": "date", "fecha": "date",
    "codigo unico": "cu", "codunico": "cu", "cu": "cu",
    "nombre cliente": "client", "nomcclie": "client", "cliente": "client",
    "producto": "product", "tipo transaccion": "product", "structure": "product",
    "moneda": "currency", "tipo ope": "operation_type", "tipo op": "operation_type",
    "tipo de operacion": "operation_type", "canal": "channel",
    "canal de atencion": "service_channel", "ticket": "ticket",
    "volumen usd": "volume", "monto usd": "volume", "spread": "spread", "rof": "rof",
    "trader": "trader", "cartera": "portfolio", "cartera actual": "portfolio",
    "trader cartera actual": "portfolio", "nivel 1": "portfolio",
    "ejecutivo": "executive", "sectorista": "executive",
    "usd pen": "usd_pen", "usd pentr": "usd_pen_tr", "tipo de cambio": "usd_pen",
    "doc ruc": "doc_ruc", "ruc": "doc_ruc", "num ope": "operation_number",
}

TARGET_MAP = {
    "ano": "year", "anio": "year", "mes": "month", "meta": "target",
    "rof": "official_rof", "monto usd": "official_volume",
    "monto usd formateado": "official_volume", "avance": "reported_progress",
    "nombres": "executive", "nombre": "executive", "ejecutivo": "executive",
}

GROUP_PROGRESS_MAP = {
    "level1": "group", "level 1": "group", "grupo": "group",
    "level2": "executive", "level 2": "executive", "ejecutivo": "executive",
    "meta": "target", "rof": "official_rof", "avance": "reported_progress",
}


@dataclass
class AnalysisResult:
    payload: dict
    operations: pd.DataFrame
    targets: pd.DataFrame
    reconciliation: pd.DataFrame
    group_progress: pd.DataFrame
    group_reconciliation: pd.DataFrame


def _key(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-zA-Z0-9]+", " ", text).strip().lower()
    return re.sub(r"\s+", " ", text)


def _name_key(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    return _key(value).upper()


def _read_table(content: bytes, filename: str) -> pd.DataFrame:
    lower = filename.lower()
    if lower.endswith((".xlsx", ".xlsm", ".xls")):
        buf = io.BytesIO(content)
        for engine in ("calamine", "openpyxl", None):
            try:
                kwargs = {"engine": engine} if engine else {}
                return pd.read_excel(buf, **kwargs)
            except Exception:
                buf.seek(0)
        raise ValueError(f"No se pudo leer el Excel {filename}.")

    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        for sep in (",", ";", "\t", "|"):
            try:
                frame = pd.read_csv(io.BytesIO(content), encoding=encoding, sep=sep, dtype=object)
                if len(frame.columns) >= 3:
                    return frame
            except Exception:
                continue
    raise ValueError(f"No se pudo leer el CSV {filename}; verifica separador y codificación.")


def _rename_best(frame: pd.DataFrame, aliases: dict[str, str]) -> pd.DataFrame:
    groups: dict[str, list[tuple[int, str]]] = {}
    for idx, column in enumerate(frame.columns):
        canonical = aliases.get(_key(column))
        if canonical:
            groups.setdefault(canonical, []).append((idx, column))

    chosen: dict[str, str] = {}
    for canonical, candidates in groups.items():
        _, best = max(candidates, key=lambda pair: int(frame.iloc[:, pair[0]].notna().sum()))
        chosen[best] = canonical

    keep = [column for column in frame.columns if column in chosen]
    return frame[keep].rename(columns=chosen).copy()


def _number(value: object, percent: bool = False) -> float | None:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        out = float(value)
        return out * 100 if percent and abs(out) <= 1 else out
    text = str(value).strip().replace("\u00a0", "").replace(" ", "")
    if not text or text.lower() in {"nan", "none", "null", "-", "—"}:
        return None
    text = text.replace("%", "").replace("S/", "").replace("$", "")
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        tail = text.rsplit(",", 1)[-1]
        text = text.replace(",", ".") if len(tail) <= 2 else text.replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def _mixed_dates(values: pd.Series) -> pd.Series:
    text = values.astype(str).str.strip()
    iso = text.str.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:\s|T|$)", na=False)
    out = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
    if iso.any():
        out.loc[iso] = pd.to_datetime(values.loc[iso], errors="coerce", dayfirst=False)
    if (~iso).any():
        out.loc[~iso] = pd.to_datetime(values.loc[~iso], errors="coerce", dayfirst=True)
    return out


def normalize_operations(content: bytes, filename: str) -> tuple[pd.DataFrame, list[str]]:
    raw = _read_table(content, filename)
    frame = _rename_best(raw, OPS_MAP)
    required = {"date", "volume", "rof", "executive"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError("El detalle no contiene columnas requeridas: " + ", ".join(missing))

    frame["date"] = _mixed_dates(frame["date"])
    for column in ("volume", "rof", "spread", "usd_pen", "usd_pen_tr"):
        if column not in frame:
            frame[column] = None
        frame[column] = frame[column].map(_number)

    defaults = {
        "cu": "", "client": "Sin cliente", "product": "Spot", "currency": "USD/PEN",
        "operation_type": "Sin dato", "channel": "Sin dato", "trader": "", "portfolio": "",
    }
    for column, default in defaults.items():
        if column not in frame:
            frame[column] = default
        frame[column] = frame[column].fillna(default).astype(str).str.strip()

    frame["executive"] = frame["executive"].fillna("").astype(str).str.strip()
    frame["executive_key"] = frame["executive"].map(_name_key)
    frame["year"] = frame["date"].dt.year.astype("Int64")
    frame["month"] = frame["date"].dt.month.astype("Int64")
    frame["product"] = frame["product"].map(lambda v: {
        "trading": "Spot", "spot": "Spot", "fx spot": "Spot",
        "forward": "Forward", "fx forward": "Forward", "swap": "Swap",
    }.get(_key(v), str(v).strip() or "Spot"))
    frame["operation_type"] = frame["operation_type"].map(
        lambda v: "Compra" if _key(v).startswith("comp") else "Venta" if _key(v).startswith("vent") else str(v)
    )
    frame = frame[frame["date"].notna() & frame["executive_key"].ne("")].copy()
    frame = frame[frame["volume"].fillna(0) > 0].reset_index(drop=True)
    warnings = []
    if len(frame) < len(raw):
        warnings.append(f"{len(raw) - len(frame)} filas del detalle fueron descartadas por fecha, ejecutivo o volumen inválido.")
    return frame, warnings


def normalize_targets(content: bytes, filename: str) -> tuple[pd.DataFrame, list[str]]:
    raw = _read_table(content, filename)
    frame = _rename_best(raw, TARGET_MAP)
    required = {"year", "month", "target", "official_rof", "official_volume", "executive"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(
            "El archivo no corresponde a Banca Negocio. Debe contener: "
            "AÑO, Mes, Meta, ROF, MONTO USD (formateado), Avance y nombres."
        )

    frame["year"] = frame["year"].map(_number).astype("Int64")
    frame["month"] = frame["month"].map(lambda v: int(v) if str(v).strip().isdigit() else MONTH_KEYS.get(_key(v)))
    for column in ("target", "official_rof", "official_volume"):
        frame[column] = frame[column].map(_number)
    if "reported_progress" not in frame:
        frame["reported_progress"] = None
    frame["reported_progress"] = frame["reported_progress"].map(lambda v: _number(v, percent=True))
    frame["executive"] = frame["executive"].fillna("").astype(str).str.strip()
    frame["executive_key"] = frame["executive"].map(_name_key)
    frame = frame[frame["year"].notna() & frame["month"].notna() & frame["executive_key"].ne("")].copy()
    frame["month"] = frame["month"].astype(int)
    frame = frame.groupby(["year", "month", "executive_key"], as_index=False).agg(
        executive=("executive", "first"), target=("target", lambda s: s.sum(min_count=1)),
        official_rof=("official_rof", lambda s: s.sum(min_count=1)),
        official_volume=("official_volume", lambda s: s.sum(min_count=1)),
        reported_progress=("reported_progress", "mean"),
    )
    return frame, []


def normalize_group_progress(content: bytes, filename: str) -> tuple[pd.DataFrame, list[str]]:
    raw = _read_table(content, filename)
    frame = _rename_best(raw, GROUP_PROGRESS_MAP)
    required = {"group", "executive", "target", "official_rof", "reported_progress"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(
            "El archivo no corresponde a Corporativa por grupos. Debe contener: "
            "Level1, Level2, Meta, ROF y Avance."
        )

    frame["group"] = frame["group"].fillna("").astype(str).str.strip()
    frame["executive"] = frame["executive"].fillna("").astype(str).str.strip()
    frame["group_key"] = frame["group"].map(_name_key)
    frame["executive_key"] = frame["executive"].map(_name_key)
    for column in ("target", "official_rof"):
        frame[column] = frame[column].map(_number)
    frame["reported_progress"] = frame["reported_progress"].map(lambda value: _number(value, percent=True))

    frame["row_type"] = "executive"
    frame.loc[frame["executive_key"].eq("TOTAL") & frame["group_key"].ne("TOTAL"), "row_type"] = "group_total"
    frame.loc[frame["group_key"].eq("TOTAL") & frame["executive_key"].isin(["", "TOTAL"]), "row_type"] = "grand_total"
    frame = frame[
        frame["group_key"].ne("")
        & frame["target"].notna()
        & frame["official_rof"].notna()
        & (
            frame["row_type"].ne("executive")
            | frame["executive_key"].ne("")
        )
    ].copy()
    frame["calculated_progress"] = frame["official_rof"] / frame["target"].where(frame["target"].ne(0)) * 100
    frame["progress_difference_pp"] = frame["reported_progress"] - frame["calculated_progress"]
    frame = frame.reset_index(drop=True)

    warnings: list[str] = []
    discarded = len(raw) - len(frame)
    if discarded:
        warnings.append(f"{discarded} filas del avance por grupo fueron descartadas por campos incompletos.")

    group_totals = frame[frame["row_type"].eq("group_total")]
    executive_rows = frame[frame["row_type"].eq("executive")]
    for group_key, total_rows in group_totals.groupby("group_key"):
        official_target = total_rows["target"].sum(min_count=1)
        official_rof = total_rows["official_rof"].sum(min_count=1)
        detail = executive_rows[executive_rows["group_key"].eq(group_key)]
        detail_target = detail["target"].sum(min_count=1)
        detail_rof = detail["official_rof"].sum(min_count=1)
        label = str(total_rows.iloc[0]["group"])
        if pd.notna(detail_target) and abs(float(detail_target - official_target)) > 1:
            warnings.append(f"{label}: la suma de metas por ejecutivo difiere del total del grupo.")
        if pd.notna(detail_rof) and abs(float(detail_rof - official_rof)) > 1:
            warnings.append(f"{label}: la suma de ROF por ejecutivo difiere del total del grupo.")

    grand = frame[frame["row_type"].eq("grand_total")]
    if not grand.empty and not group_totals.empty:
        grand_target = grand["target"].sum(min_count=1)
        grand_rof = grand["official_rof"].sum(min_count=1)
        groups_target = group_totals["target"].sum(min_count=1)
        groups_rof = group_totals["official_rof"].sum(min_count=1)
        if abs(float(groups_target - grand_target)) > 1:
            warnings.append("La suma de metas de los grupos difiere del total general.")
        if abs(float(groups_rof - grand_rof)) > 1:
            warnings.append("La suma de ROF de los grupos difiere del total general.")
    return frame, warnings


def normalize_target_source(
    content: bytes,
    filename: str,
    schema: str | None = None,
) -> tuple[str, pd.DataFrame, list[str]]:
    requested = (schema or "auto").strip().lower()
    if requested in {"banca_negocio_mensual", "negocio", "mensual"}:
        frame, warnings = normalize_targets(content, filename)
        return "banca_negocio_mensual", frame, warnings
    if requested in {
        "corporativa_grupos", "corporativa", "grupos",
        "banca_empresa", "empresa", "empresa_grupos",
    }:
        frame, warnings = normalize_group_progress(content, filename)
        return "corporativa_grupos", frame, warnings
    if requested != "auto":
        raise ValueError("Formato de metas no reconocido. Usa el CSV mensual o el Excel Corporativa por grupos.")

    raw = _read_table(content, filename)
    headers = {_key(column) for column in raw.columns}
    if {"level1", "level2", "meta", "rof"}.issubset(headers) or {
        "level 1", "level 2", "meta", "rof"
    }.issubset(headers):
        frame, warnings = normalize_group_progress(content, filename)
        return "corporativa_grupos", frame, warnings
    frame, warnings = normalize_targets(content, filename)
    return "banca_negocio_mensual", frame, warnings


def _safe(value: object) -> float | None:
    if value is None or pd.isna(value):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _records(frame: pd.DataFrame) -> list[dict]:
    records = []
    for raw in frame.to_dict("records"):
        row = {}
        for key, value in raw.items():
            if value is None or pd.isna(value):
                row[key] = None
            elif hasattr(value, "item"):
                row[key] = value.item()
            else:
                row[key] = value
        records.append(row)
    return records


def _distribution(frame: pd.DataFrame, column: str, value_column: str = "volume") -> list[dict]:
    if frame.empty or column not in frame:
        return []
    grouped = frame.groupby(column, dropna=False)[value_column].sum(min_count=1).fillna(0).sort_values(ascending=False)
    total = float(grouped.sum()) or 1.0
    return [{"label": str(label or "Sin dato"), "value": round(float(value) / total * 100, 2), "amount": _safe(value)} for label, value in grouped.items()]


def _variation(values: Iterable[float | None]) -> dict:
    valid = [float(v) for v in values if v is not None and not pd.isna(v)]
    if len(valid) < 2 or valid[-2] == 0:
        return {"value": None, "label": "Sin comparación", "direction": "neutral"}
    pct = (valid[-1] - valid[-2]) / abs(valid[-2]) * 100
    return {"value": round(pct, 1), "label": f"{pct:+.1f}%", "direction": "up" if pct >= 0 else "down"}


def analyze_files(
    operations_content: bytes,
    operations_filename: str,
    targets_content: bytes,
    targets_filename: str,
    cutoff: str | None = None,
    executive: str | None = None,
    target_schema: str | None = None,
) -> AnalysisResult:
    operations, op_warnings = normalize_operations(operations_content, operations_filename)
    source_schema, target_source, target_warnings = normalize_target_source(
        targets_content,
        targets_filename,
        schema=target_schema,
    )
    targets = target_source if source_schema == "banca_negocio_mensual" else pd.DataFrame()
    group_progress = target_source if source_schema == "corporativa_grupos" else pd.DataFrame()
    if operations.empty:
        raise ValueError("El detalle de operaciones no contiene filas utilizables.")
    if target_source.empty:
        raise ValueError("El archivo de metas y resultados no contiene filas utilizables.")

    source_executives = (
        targets
        if source_schema == "banca_negocio_mensual"
        else group_progress[group_progress["row_type"].eq("executive")]
    )
    target_keys = set(source_executives["executive_key"])
    operation_keys = set(operations["executive_key"])
    unmatched_targets = sorted(target_keys - operation_keys)
    unmatched_operations = sorted(operation_keys - target_keys)

    selected_key = _name_key(executive) if executive else ""
    detail = operations[operations["executive_key"].eq(selected_key)].copy() if selected_key else operations.copy()
    if cutoff:
        cutoff_date = pd.to_datetime(cutoff, errors="coerce")
    else:
        cutoff_date = detail["date"].max()
    if pd.isna(cutoff_date):
        cutoff_date = operations["date"].max()
    cutoff_date = pd.Timestamp(cutoff_date)

    if source_schema == "banca_negocio_mensual":
        current_year = int(targets["year"].max())
        official = targets[targets["executive_key"].eq(selected_key)].copy() if selected_key else targets.copy()
    else:
        current_year = int(cutoff_date.year)
        official = pd.DataFrame()
    previous_year = current_year - 1
    cutoff_date = pd.Timestamp(
        current_year,
        cutoff_date.month,
        min(cutoff_date.day, calendar.monthrange(current_year, cutoff_date.month)[1]),
    )

    period_detail = detail[detail["year"].isin([previous_year, current_year])].copy()
    current_cap = pd.Timestamp(
        current_year, cutoff_date.month,
        min(cutoff_date.day, calendar.monthrange(current_year, cutoff_date.month)[1]),
    )
    previous_cap = pd.Timestamp(
        previous_year, cutoff_date.month,
        min(cutoff_date.day, calendar.monthrange(previous_year, cutoff_date.month)[1]),
    )
    period_detail = period_detail[
        ((period_detail["year"] == current_year) & (period_detail["date"] <= current_cap))
        | ((period_detail["year"] == previous_year) & (period_detail["date"] <= previous_cap))
    ]

    if source_schema == "banca_negocio_mensual":
        official_monthly = official.groupby(["year", "month"], as_index=False).agg(
            target=("target", lambda s: s.sum(min_count=1)),
            official_rof=("official_rof", lambda s: s.sum(min_count=1)),
            official_volume=("official_volume", lambda s: s.sum(min_count=1)),
        )
    else:
        official_monthly = pd.DataFrame(columns=["year", "month", "target", "official_rof", "official_volume"])
    official_lookup = {(int(r.year), int(r.month)): r for r in official_monthly.itertuples()}

    detail_monthly = period_detail.groupby(["year", "month"], as_index=False).agg(
        detail_rof=("rof", "sum"), detail_volume=("volume", "sum"),
        spread=("spread", "mean"), clients=("cu", lambda s: s[s.astype(str).ne("")].nunique()),
    )
    detail_lookup = {(int(r.year), int(r.month)): r for r in detail_monthly.itertuples()}

    rof_rows, volume_rows, spread_rows, client_rows, progress_rows = [], [], [], [], []
    target_cum = rof_cum = 0.0
    for month in range(1, 13):
        prev_o = official_lookup.get((previous_year, month))
        curr_o = official_lookup.get((current_year, month))
        prev_d = detail_lookup.get((previous_year, month))
        curr_d = detail_lookup.get((current_year, month))
        target = _safe(getattr(curr_o, "target", None))
        current_rof = _safe(
            getattr(curr_o, "official_rof", None)
            if source_schema == "banca_negocio_mensual" else getattr(curr_d, "detail_rof", None)
        )
        current_volume = _safe(
            getattr(curr_o, "official_volume", None)
            if source_schema == "banca_negocio_mensual" else getattr(curr_d, "detail_volume", None)
        )
        previous_rof = _safe(
            getattr(prev_o, "official_rof", None)
            if source_schema == "banca_negocio_mensual" else getattr(prev_d, "detail_rof", None)
        )
        previous_volume = _safe(
            getattr(prev_o, "official_volume", None)
            if source_schema == "banca_negocio_mensual" else getattr(prev_d, "detail_volume", None)
        )
        rof_rows.append({"label": MONTHS[month - 1], f"rof_{previous_year}": previous_rof, f"rof_{current_year}": current_rof, "target": target})
        volume_rows.append({"label": MONTHS[month - 1], f"volume_{previous_year}": previous_volume, f"volume_{current_year}": current_volume})
        spread_rows.append({"label": MONTHS[month - 1], str(previous_year): _safe(getattr(prev_d, "spread", None)), str(current_year): _safe(getattr(curr_d, "spread", None))})
        client_rows.append({"label": MONTHS[month - 1], str(previous_year): _safe(getattr(prev_d, "clients", None)), str(current_year): _safe(getattr(curr_d, "clients", None))})
        if month <= cutoff_date.month:
            target_cum += target or 0.0
            rof_cum += current_rof or 0.0
        gap = None if target is None or current_rof is None else current_rof - target
        progress = None if not target or current_rof is None else current_rof / target * 100
        if source_schema == "banca_negocio_mensual":
            progress_rows.append({
                "label": MONTHS[month - 1], "target": target, "rof": current_rof, "gap": _safe(gap),
                "progress": _safe(progress), "target_cumulative": target_cum if month <= cutoff_date.month else None,
                "rof_cumulative": rof_cum if month <= cutoff_date.month else None,
                "gap_cumulative": (rof_cum - target_cum) if month <= cutoff_date.month and target_cum else None,
                "progress_cumulative": (rof_cum / target_cum * 100) if month <= cutoff_date.month and target_cum else None,
            })

    current_detail = period_detail[period_detail["year"].eq(current_year)].copy()
    current_official = official_monthly[
        official_monthly["year"].eq(current_year) & official_monthly["month"].le(cutoff_date.month)
    ]

    group_summary = {"target": None, "official_rof": None, "progress": None, "reported_progress": None}
    group_total_rows: list[dict] = []
    group_executive_rows: list[dict] = []
    group_reconciliation = pd.DataFrame()
    if source_schema == "corporativa_grupos":
        executives_source = group_progress[group_progress["row_type"].eq("executive")].copy()
        visible_executives = (
            executives_source[executives_source["executive_key"].eq(selected_key)].copy()
            if selected_key else executives_source.copy()
        )
        visible_group_keys = set(visible_executives["group_key"])
        totals = group_progress[group_progress["row_type"].eq("group_total")].copy()
        if selected_key:
            totals = totals[totals["group_key"].isin(visible_group_keys)]
        grand = group_progress[group_progress["row_type"].eq("grand_total")]
        if selected_key:
            summary_source = visible_executives
        elif not grand.empty:
            summary_source = grand
        elif not totals.empty:
            summary_source = totals
        else:
            summary_source = visible_executives
        summary_target = _safe(summary_source["target"].sum(min_count=1)) if not summary_source.empty else None
        summary_rof = _safe(summary_source["official_rof"].sum(min_count=1)) if not summary_source.empty else None
        summary_reported = _safe(summary_source["reported_progress"].mean()) if not summary_source.empty else None
        group_summary = {
            "target": summary_target,
            "official_rof": summary_rof,
            "progress": _safe(summary_rof / summary_target * 100) if summary_target else None,
            "reported_progress": summary_reported,
        }
        group_total_rows = _records(totals.sort_values("group"))
        group_executive_rows = _records(visible_executives.sort_values(["group", "official_rof"], ascending=[True, False]))

        detail_ytd = current_detail.groupby("executive_key", as_index=False).agg(
            detail_rof=("rof", "sum"), detail_volume=("volume", "sum"), operations=("date", "size")
        )
        group_reconciliation = visible_executives.merge(detail_ytd, on="executive_key", how="left")
        group_reconciliation["rof_difference"] = (
            group_reconciliation["detail_rof"] - group_reconciliation["official_rof"]
        )

    summary = {
        "current_rof": (
            _safe(current_official["official_rof"].sum(min_count=1))
            if source_schema == "banca_negocio_mensual" else group_summary["official_rof"]
        ),
        "current_volume": (
            _safe(current_official["official_volume"].sum(min_count=1))
            if source_schema == "banca_negocio_mensual" else _safe(current_detail["volume"].sum(min_count=1))
        ),
        "current_spread": _safe(current_detail["spread"].mean()),
        "current_clients": int(current_detail["cu"].replace("", pd.NA).nunique()),
        "current_target": group_summary["target"] if source_schema == "corporativa_grupos" else _safe(current_official["target"].sum(min_count=1)),
        "current_progress": group_summary["progress"] if source_schema == "corporativa_grupos" else (
            _safe(current_official["official_rof"].sum(min_count=1) / current_official["target"].sum(min_count=1) * 100)
            if not current_official.empty and current_official["target"].sum(min_count=1) else None
        ),
    }

    top_clients = current_detail.groupby("client", dropna=False)["volume"].sum().sort_values(ascending=False).head(10)
    top_clients_rows = [{"label": str(label), "value": _safe(value)} for label, value in top_clients.items()]

    top3_rows = []
    if not current_detail.empty:
        for exec_name, group in current_detail.groupby("executive"):
            by_client = group.groupby("client")["rof"].sum().sort_values(ascending=False)
            total = float(by_client.sum())
            top = by_client.head(3)
            top_value = float(top.sum())
            top3_rows.append({
                "label": str(exec_name), "top3": round(top_value / total * 100, 2) if total else 0,
                "others": round((total - top_value) / total * 100, 2) if total else 0,
                "top3_value": top_value, "total_value": total, "clients": ", ".join(map(str, top.index)),
            })
        top3_rows.sort(key=lambda row: row["total_value"], reverse=True)

    if source_schema == "banca_negocio_mensual":
        reconciliation = targets.merge(
            operations.groupby(["year", "month", "executive_key"], as_index=False).agg(
                detail_rof=("rof", "sum"), detail_volume=("volume", "sum"), operations=("date", "size")
            ), on=["year", "month", "executive_key"], how="left",
        )
        reconciliation["rof_difference"] = reconciliation["detail_rof"] - reconciliation["official_rof"]
        reconciliation["volume_difference"] = reconciliation["detail_volume"] - reconciliation["official_volume"]
    else:
        reconciliation = pd.DataFrame()

    executive_options = source_executives[["executive_key", "executive"]].drop_duplicates().sort_values("executive")["executive"].tolist()
    warnings = op_warnings + target_warnings
    if unmatched_targets:
        warnings.append(f"{len(unmatched_targets)} ejecutivos de metas no tienen operaciones asociadas.")
    if unmatched_operations:
        warnings.append(f"{len(unmatched_operations)} ejecutivos del detalle no aparecen en metas.")

    payload = {
        "privacy": "Procesado localmente · archivos no persistidos",
        "files": {"operations": operations_filename, "targets": targets_filename},
        "source_schema": source_schema,
        "warnings": warnings,
        "matching": {"unmatched_targets": unmatched_targets, "unmatched_operations": unmatched_operations},
        "dashboard": {
            "period": {"current": current_year, "previous": previous_year, "years": [previous_year, current_year], "cutoff": cutoff_date.date().isoformat(), "comparison": "vs. mes anterior"},
            "summary": summary,
            "filters": {"executives": executive_options, "selected_executive": executive or ""},
            "source_labels": {
                "official": "Excel Corporativa por grupos" if source_schema == "corporativa_grupos" else "CSV mensual",
                "monthly_charts": "detalle de operaciones" if source_schema == "corporativa_grupos" else "cifra oficial mensual",
            },
            "group_progress": {
                "available": source_schema == "corporativa_grupos",
                "summary": group_summary,
                "groups": group_total_rows,
                "executives": group_executive_rows,
            },
            "charts": {
                "rof": {"rows": rof_rows, "variation": _variation([r[f"rof_{current_year}"] for r in rof_rows])},
                "volume": {"rows": volume_rows, "variation": _variation([r[f"volume_{current_year}"] for r in volume_rows])},
                "spread": {"rows": spread_rows, "variation": _variation([r[str(current_year)] for r in spread_rows])},
                "clients": {"rows": client_rows, "variation": _variation([r[str(current_year)] for r in client_rows])},
                "operation_types": _distribution(current_detail, "operation_type"),
                "products": _distribution(current_detail, "product"),
                "channels": _distribution(current_detail, "channel"),
                "top_clients_volume": top_clients_rows,
                "top3_by_executive": top3_rows,
            },
            "tables": {
                "progress": progress_rows,
                "reconciliation": _records(reconciliation),
                "group_reconciliation": _records(group_reconciliation),
            },
        },
    }
    return AnalysisResult(
        payload=payload,
        operations=operations,
        targets=targets,
        reconciliation=reconciliation,
        group_progress=group_progress,
        group_reconciliation=group_reconciliation,
    )


def export_workbook(result: AnalysisResult) -> bytes:
    output = io.BytesIO()
    dashboard = result.payload["dashboard"]
    years = dashboard["period"]["years"]
    previous, current = years
    rof = pd.DataFrame(dashboard["charts"]["rof"]["rows"])
    volume = pd.DataFrame(dashboard["charts"]["volume"]["rows"])
    spread = pd.DataFrame(dashboard["charts"]["spread"]["rows"])
    clients = pd.DataFrame(dashboard["charts"]["clients"]["rows"])
    monthly = rof.merge(volume, on="label").merge(spread, on="label").merge(clients, on="label", suffixes=("_spread", "_clients"))
    monthly = monthly.rename(columns={
        "label": "Mes", f"rof_{previous}": f"ROF {previous}", f"rof_{current}": f"ROF {current}",
        "target": "Meta", f"volume_{previous}": f"Volumen {previous}", f"volume_{current}": f"Volumen {current}",
    })
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        monthly.to_excel(writer, sheet_name="Resumen mensual", index=False)
        if dashboard["tables"]["progress"]:
            pd.DataFrame(dashboard["tables"]["progress"]).to_excel(writer, sheet_name="Avance mensual", index=False)
        if not result.reconciliation.empty:
            result.reconciliation.to_excel(writer, sheet_name="Conciliacion mensual", index=False)
        if not result.group_progress.empty:
            result.group_progress.to_excel(writer, sheet_name="Avance por grupo", index=False)
        if not result.group_reconciliation.empty:
            result.group_reconciliation.to_excel(writer, sheet_name="Conciliacion grupos", index=False)
        result.operations.to_excel(writer, sheet_name="Detalle normalizado", index=False)
        if not result.targets.empty:
            result.targets.to_excel(writer, sheet_name="Metas normalizadas", index=False)
    return output.getvalue()
