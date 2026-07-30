"""Cruce cliente a cliente entre Detalles de Operaciones y el VPC mensual."""

from __future__ import annotations

from calendar import monthrange
from datetime import date
from io import BytesIO
import math
import re
from typing import Callable
import unicodedata

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


VPC_ALIASES = {
    "codunicocli": "CU",
    "cod unico cli": "CU",
    "codigo unico": "CU",
    "cu": "CU",
    "codsbs": "CODSBS",
    "ruc": "RUC",
    "nombre completo": "NOMBRE COMPLETO",
    "grupo economico": "GRUPO ECONOMICO",
    "banca": "BANCA",
    "banca ibk": "BANCA",
    "banca market": "BANCA_MARKET",
    "cartera": "CARTERA",
    "zonal": "ZONAL",
    "zonal desc": "ZONAL",
    "jefe zonal": "JEFE ZONAL",
    "nombre jefe": "JEFE ZONAL",
    "encargado": "EJECUTIVO",
    "ejecutivo": "EJECUTIVO",
    "sectorista": "EJECUTIVO",
    "segmentacion": "SEGMENTACION",
    "segmentacion 2": "SEGMENTACION",
    "flg borrower": "FLG_BORROWER",
    "tiene cta": "TIENE_CTA",
    "tiene cuenta": "TIENE_CTA",
    "es empresa china": "ES_EMPRESA_CHINA",
    "moneda deuda rcc": "MONEDA_DEUDA",
    "moneda deuda sf": "MONEDA_DEUDA",
    "deuda sf": "DEUDA_SF",
    "deuda ibk": "DEUDA_IBK",
    "deuda bcp": "DEUDA_BCP",
    "deuda bbva": "DEUDA_BBVA",
    "deuda scotia": "DEUDA_SCOTIA",
    "sow ibk": "SOW_IBK",
    "directas sf": "DIRECTAS SF",
    "directas ibk": "DIRECTAS IBK",
    "sow directas": "SOW DIRECTAS",
    "sow dir ibk": "SOW DIRECTAS",
    "comex sf": "COMEX SF",
    "comex ibk": "COMEX IBK",
    "dsctos sf": "DSCTOS SF",
    "dsctos ibk": "DSCTOS IBK",
    "fact sf": "FACT SF",
    "fact ibk": "FACT IBK",
    "leasing sf": "LEASING SF",
    "leasing ibk": "LEASING IBK",
    "prestamos sf": "PRESTAMOS SF",
    "prestamos ibk": "PRESTAMOS IBK",
    "indirectas sf": "INDIRECTAS SF",
    "indirectas ibk": "INDIRECTAS IBK",
    "sow indirectas": "SOW INDIRECTAS",
    "sow indir ibk": "SOW INDIRECTAS",
    "imp": "IMP_ANTERIOR",
    "imp 2025": "IMP_2025",
    "imp a abr 26": "IMP_2026",
    "imp africa": "IMP_AFRICA",
    "imp america norte": "IMP_AMERICA_NORTE",
    "imp america central": "IMP_AMERICA_CENTRAL",
    "imp america sur": "IMP_AMERICA_SUR",
    "imp asia": "IMP_ASIA",
    "imp europa": "IMP_EUROPA",
    "imp oceania": "IMP_OCEANIA",
    "exp": "EXP_ANTERIOR",
    "exp 2025": "EXP_2025",
    "exp a abr 26": "EXP_2026",
    "rof 2024": "ROF_VPC_2024",
    "rof 2025": "ROF_VPC_2025",
    "rof a jun26": "ROF_VPC_2026_REF",
    "rof a jun 26": "ROF_VPC_2026_REF",
    "izi ibk 2025": "IZI_IBK_2025",
    "izi ob 2025": "IZI_OB_2025",
    "izi ibk 2026": "IZI_IBK_2026",
    "izi ob 2026": "IZI_OB_2026",
    "ibk": "IZI_IBK_2025",
    "otros bancos": "IZI_OB_2025",
    "flg principal": "FLG_PRINCIPAL",
    "es principal": "FLG_PRINCIPAL",
    "total prod core": "TOTAL_PROD_CORE",
    "nro productos principales": "TOTAL_PROD_CORE",
    "tiene producto des": "TIENE PRODUCTOS",
    "tiene productos": "TIENE PRODUCTOS",
    "no tiene producto des": "NO TIENE PRODUCTOS",
    "notiene producto des": "NO TIENE PRODUCTOS",
    "no tiene productos": "NO TIENE PRODUCTOS",
    "cash in 2024": "CASH_IN_2024",
    "cash in 2025": "CASH_IN_2025",
    "cash in 2026": "CASH_IN_2026",
    "cash out 2024": "CASH_OUT_2024",
    "cash out 2025": "CASH_OUT_2025",
    "cash out 2026": "CASH_OUT_2026",
    "cash in transf ext 2024": "CASH_IN_TRANSF_EXT_2024",
    "cash in transf ext 2025": "CASH_IN_TRANSF_EXT_2025",
    "cash out transf ext 2024": "CASH_OUT_TRANSF_EXT_2024",
    "cash out transf ext 2025": "CASH_OUT_TRANSF_EXT_2025",
    "egp ventas total 202512": "VENTAS_2025",
    "egp ventas total 202412": "VENTAS_2024",
    "fact top 10k 2024": "FACT_TOP10K_2024",
    "cef 2025": "CEF_2025",
    "cef 2024": "CEF_2024",
    "egp imprenta total 202512": "IMP_RENTA_2025",
    "egp imprenta total 202412": "IMP_RENTA_2024",
}

PERCENT_COLUMNS = {"SOW_IBK", "SOW DIRECTAS", "SOW INDIRECTAS"}
YEAR_MAIN = 2026
YEAR_BASE = 2025
NUMERIC_VPC_COLUMNS = {
    value for value in VPC_ALIASES.values()
    if value not in {
        "CU", "CODSBS", "RUC", "NOMBRE COMPLETO", "GRUPO ECONOMICO",
        "BANCA", "BANCA_MARKET", "CARTERA", "ZONAL", "JEFE ZONAL",
        "EJECUTIVO", "SEGMENTACION", "FLG_BORROWER", "TIENE_CTA",
        "ES_EMPRESA_CHINA", "MONEDA_DEUDA", "FLG_PRINCIPAL",
        "TIENE PRODUCTOS", "NO TIENE PRODUCTOS",
    }
}

FINAL_COLUMNS = [
    "CU", "TRADER", "BANCA", "CARTERA", "EJECUTIVO", "JEFE ZONAL",
    "SEGMENTACION", "FLG_BORROWER", "¿TIENE CTA?", "ACTIVIDAD CAMBIOS",
    "CUENTAS", "FACTURACIÓN", "IMPORTA o EXPORTA", "IMP_TOTAL",
    "IMP_AFRICA", "IMP_AMERICA_NORTE", "IMP_AMERICA_CENTRAL",
    "IMP_AMERICA_SUR", "IMP_ASIA", "IMP_EUROPA", "IMP_OCEANIA",
    "EXP_TOTAL", "VERITRADE TOTAL", "ULTIMA_FECHA_OPERACION",
    "MESES_INACTIVOS", "DIRECTAS SF", "DIRECTAS IBK", "SOW DIRECTAS",
    "COMEX SF", "COMEX IBK", "DSCTOS SF", "DSCTOS IBK", "FACT SF",
    "FACT IBK", "LEASING SF", "LEASING IBK", "PRESTAMOS SF",
    "PRESTAMOS IBK", "INDIRECTAS SF", "INDIRECTAS IBK",
    "SOW INDIRECTAS", "¿Es empresa China?", "Moneda_Deuda RCC",
    "CASH_IN_2024", "CASH_IN_2025", "CASH_OUT_2024", "CASH_OUT_2025",
    "CASH_IN_TRANSF_EXT_2024", "CASH_IN_TRANSF_EXT_2025",
    "CASH_OUT_TRANSF_EXT_2024", "CASH_OUT_TRANSF_EXT_2025",
    "TIENE PRODUCTOS", "NO TIENE PRODUCTOS", "Es_Empresa_RUC20",
    "DATA_AS_OF", "DATA_AS_OF_BASE", "ROF_2026", "VOLUMEN_USD_2026",
    "N_OPERACIONES_2026", "ROF_PROM_2026", "VOLUMEN_USD_PROM_2026",
    "SPREAD_PROM_2026", "SPREAD_PROM_COMPRA_2026",
    "SPREAD_PROM_VENTA_2026", "ROF_COMPRA_2026", "ROF_VENTA_2026",
    "VOLUMEN_USD_COMPRA_2026", "VOLUMEN_USD_VENTA_2026", "ROF_2025",
    "VOLUMEN_USD_2025", "N_OPERACIONES_2025", "ROF_2025_YTD",
    "VOLUMEN_USD_2025_YTD", "N_OPERACIONES_2025_YTD",
    "CREC_ROF_26_VS_25_YTD", "CREC_VOL_26_VS_25_YTD",
    "CREC_NOPS_26_VS_25_YTD", "MESES_ACTIVOS_2026",
    "FRECUENCIA_MENSUAL_2026",
    # Contexto externo que no debe confundirse con el ROF transaccional.
    "ROF_VPC_2024", "ROF_VPC_2025", "ROF_VPC_2026_REF",
    "IZI_IBK_2025", "IZI_OB_2025", "IZI_IBK_2026", "IZI_OB_2026",
    "BANCA_MARKET",
]


def key(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode(
        "ascii", "ignore"
    ).decode("ascii")
    text = re.sub(r"[^A-Za-z0-9]+", " ", text).strip().lower()
    return re.sub(r"\s+", " ", text)


def format_cu(value: object) -> str | None:
    if pd.isna(value):
        return None
    text = str(value).strip()
    if text.endswith(".0"):
        text = text[:-2]
    return text.zfill(10)[-10:] if text.isdigit() else text or None


def parse_number(values: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(values):
        return pd.to_numeric(values, errors="coerce")
    text = values.astype(str).str.strip()
    text = text.str.replace(r"[^0-9,.\-%]", "", regex=True)
    european = text.str.match(r"^-?\d{1,3}(?:\.\d{3})+(?:,\d+)?%?$", na=False)
    text.loc[european] = (
        text.loc[european].str.replace(".", "", regex=False)
        .str.replace(",", ".", regex=False)
    )
    text.loc[~european] = text.loc[~european].str.replace(",", "", regex=False)
    return pd.to_numeric(text.str.replace("%", "", regex=False), errors="coerce")


def _header_row(preview: pd.DataFrame) -> tuple[int, int]:
    best_row, best_score = 0, -1
    known = set(VPC_ALIASES)
    for index, row in preview.iterrows():
        score = len({key(value) for value in row if pd.notna(value)} & known)
        if score > best_score:
            best_row, best_score = int(index), score
    return best_row, best_score


def load_vpc(content: bytes, filename: str) -> tuple[pd.DataFrame, str, int]:
    lower = filename.lower()
    if lower.endswith(".csv"):
        for encoding in ("utf-8-sig", "latin-1", "cp1252"):
            for separator in (",", ";", "\t", "|"):
                try:
                    preview = pd.read_csv(
                        BytesIO(content), sep=separator, encoding=encoding,
                        header=None, nrows=20, dtype=str,
                    )
                    if preview.shape[1] < 3:
                        continue
                    row, score = _header_row(preview)
                    if score < 2:
                        continue
                    frame = pd.read_csv(
                        BytesIO(content), sep=separator, encoding=encoding,
                        header=row,
                    )
                    return frame, "CSV", row
                except Exception:
                    continue
        raise ValueError(f"{filename}: no se pudo interpretar el VPC.")

    try:
        book = pd.ExcelFile(BytesIO(content))
    except Exception as exc:
        raise ValueError(f"{filename}: no se pudo abrir el VPC ({exc}).") from exc
    best = None
    for sheet in book.sheet_names:
        try:
            preview = book.parse(sheet_name=sheet, header=None, nrows=20)
            row, score = _header_row(preview)
            if best is None or score > best[0]:
                best = (score, str(sheet), row)
        except Exception:
            continue
    if best is None or best[0] < 2:
        raise ValueError(f"{filename}: no se encontró el encabezado del VPC.")
    _, sheet, row = best
    return book.parse(sheet_name=sheet, header=row), sheet, row


def normalize_vpc(content: bytes, filename: str) -> tuple[pd.DataFrame, dict]:
    raw, sheet, header_row = load_vpc(content, filename)
    source_rows = len(raw)
    frame = raw.dropna(axis=0, how="all").dropna(axis=1, how="all")
    frame = frame.rename(
        columns={column: VPC_ALIASES.get(key(column), column) for column in frame}
    )
    if frame.columns.duplicated().any():
        combined = {}
        for column in dict.fromkeys(frame.columns):
            matches = frame.loc[:, frame.columns == column]
            series = matches.iloc[:, 0]
            for position in range(1, matches.shape[1]):
                series = series.combine_first(matches.iloc[:, position])
            combined[column] = series
        frame = pd.DataFrame(combined)
    relevant = list(dict.fromkeys(VPC_ALIASES.values()))
    frame = frame[[column for column in relevant if column in frame]].copy()
    if "CU" not in frame:
        raise ValueError(
            f"{filename}: el VPC necesita CODUNICOCLI, Código Único o CU."
        )
    frame["CU"] = frame["CU"].map(format_cu)
    frame = frame[frame["CU"].notna()].copy()
    for column in frame.columns:
        if column in NUMERIC_VPC_COLUMNS:
            frame[column] = parse_number(frame[column])
        elif pd.api.types.is_object_dtype(frame[column]):
            frame[column] = (
                frame[column].astype("string").str.strip().replace({"": pd.NA})
            )
    for column in PERCENT_COLUMNS & set(frame.columns):
        numeric = pd.to_numeric(frame[column], errors="coerce")
        frame[column] = np.where(numeric.abs() > 1, numeric / 100.0, numeric)
    frame = frame.drop_duplicates("CU", keep="last").reset_index(drop=True)
    return frame, {
        "archivo": filename,
        "hoja": sheet,
        "fila_encabezado": header_row + 1,
        "filas_origen": source_rows,
        "filas_consolidadas": len(frame),
        "formato_detectado": (
            "VPC Mayo (fila 5)" if header_row == 4 else "VPC adaptable"
        ),
        "advertencias": "",
    }


def _first(frame: pd.DataFrame, names: list[str], default=np.nan) -> pd.Series:
    result = pd.Series(default, index=frame.index)
    for name in names:
        if name in frame:
            result = result.where(result.notna(), frame[name])
    return result


def _metrics(frame: pd.DataFrame, suffix: str) -> pd.DataFrame:
    columns = [
        f"ROF_{suffix}", f"VOLUMEN_USD_{suffix}", f"N_OPERACIONES_{suffix}",
        f"ROF_PROM_{suffix}", f"VOLUMEN_USD_PROM_{suffix}",
        f"SPREAD_PROM_{suffix}", f"SPREAD_PROM_COMPRA_{suffix}",
        f"SPREAD_PROM_VENTA_{suffix}", f"ROF_COMPRA_{suffix}",
        f"ROF_VENTA_{suffix}", f"VOLUMEN_USD_COMPRA_{suffix}",
        f"VOLUMEN_USD_VENTA_{suffix}",
    ]
    if frame.empty:
        return pd.DataFrame(columns=["CU", *columns])
    work = frame.copy()
    direction = work.get("tipo_ope", "").astype("string").str.upper().str.strip()
    work["_rof_compra"] = work["rof"].where(direction == "COMPRA", 0)
    work["_rof_venta"] = work["rof"].where(direction == "VENTA", 0)
    work["_vol_compra"] = work["volumen_usd"].where(direction == "COMPRA", 0)
    work["_vol_venta"] = work["volumen_usd"].where(direction == "VENTA", 0)
    out = work.groupby("cu", as_index=False).agg(
        rof=("rof", "sum"),
        volumen=("volumen_usd", "sum"),
        operaciones=("cu", "size"),
        rof_compra=("_rof_compra", "sum"),
        rof_venta=("_rof_venta", "sum"),
        vol_compra=("_vol_compra", "sum"),
        vol_venta=("_vol_venta", "sum"),
    )
    out[f"ROF_{suffix}"] = out["rof"]
    out[f"VOLUMEN_USD_{suffix}"] = out["volumen"]
    out[f"N_OPERACIONES_{suffix}"] = out["operaciones"]
    out[f"ROF_PROM_{suffix}"] = out["rof"] / out["operaciones"].replace(0, np.nan)
    out[f"VOLUMEN_USD_PROM_{suffix}"] = (
        out["volumen"] / out["operaciones"].replace(0, np.nan)
    )
    out[f"SPREAD_PROM_{suffix}"] = (
        out["rof"] / out["volumen"].replace(0, np.nan) * 10000
    )
    out[f"SPREAD_PROM_COMPRA_{suffix}"] = (
        out["rof_compra"] / out["vol_compra"].replace(0, np.nan) * 10000
    )
    out[f"SPREAD_PROM_VENTA_{suffix}"] = (
        out["rof_venta"] / out["vol_venta"].replace(0, np.nan) * 10000
    )
    out[f"ROF_COMPRA_{suffix}"] = out["rof_compra"]
    out[f"ROF_VENTA_{suffix}"] = out["rof_venta"]
    out[f"VOLUMEN_USD_COMPRA_{suffix}"] = out["vol_compra"]
    out[f"VOLUMEN_USD_VENTA_{suffix}"] = out["vol_venta"]
    return out.rename(columns={"cu": "CU"})[["CU", *columns]]


def _growth(current: pd.Series, previous: pd.Series) -> pd.Series:
    current = pd.to_numeric(current, errors="coerce").fillna(0)
    previous = pd.to_numeric(previous, errors="coerce").fillna(0)
    return pd.Series(
        np.where(previous != 0, current / previous - 1, np.where(current == 0, 0, np.nan)),
        index=current.index,
    )


def build_client_consolidated(
    operations: pd.DataFrame, vpc: pd.DataFrame
) -> tuple[pd.DataFrame, date, date]:
    ops = operations.copy()
    ops["fecha_laboral"] = pd.to_datetime(ops["fecha_laboral"], errors="coerce")
    for column in ("rof", "volumen_usd"):
        if column not in ops:
            ops[column] = 0.0
        ops[column] = pd.to_numeric(ops[column], errors="coerce").fillna(0)
    main_year = YEAR_MAIN
    base_year = YEAR_BASE
    main = ops[ops["fecha_laboral"].dt.year == main_year]
    cutoff = main["fecha_laboral"].max()
    if pd.isna(cutoff):
        raise ValueError(
            f"No hay operaciones válidas de {YEAR_MAIN} para determinar DATA_AS_OF."
        )
    base_day = min(int(cutoff.day), monthrange(base_year, int(cutoff.month))[1])
    cutoff_base = date(base_year, int(cutoff.month), base_day)

    base = ops[ops["fecha_laboral"].dt.year == base_year]
    base_ytd = base[
        (base["fecha_laboral"].dt.date <= cutoff_base)
    ]
    metric_main = _metrics(main, "2026")
    metric_base = _metrics(base, "2025")
    metric_base_ytd = _metrics(base_ytd, "2025_YTD")

    last = (
        ops.sort_values("fecha_laboral").drop_duplicates("cu", keep="last")
        .rename(columns={
            "cu": "CU", "trader": "_TRADER_OP", "tipo_cartera": "_BANCA_OP",
            "cartera": "_CARTERA_OP", "ejecutivo": "_EJECUTIVO_OP",
            "fecha_laboral": "ULTIMA_FECHA_OPERACION",
        })
    )
    last_columns = [
        column for column in (
            "CU", "_TRADER_OP", "_BANCA_OP", "_CARTERA_OP", "_EJECUTIVO_OP",
            "ULTIMA_FECHA_OPERACION",
        ) if column in last
    ]
    universe = pd.DataFrame({
        "CU": pd.unique(pd.concat([
            vpc["CU"], ops["cu"].map(format_cu)
        ], ignore_index=True).dropna())
    })
    final = universe.merge(vpc, on="CU", how="left")
    for table in (last[last_columns], metric_main, metric_base, metric_base_ytd):
        final = final.merge(table, on="CU", how="left")
    # Los VPC extensos pueden traer decenas de columnas. Consolidar los bloques
    # antes de añadir derivados evita la fragmentación que degrada pandas.
    final = final.copy()

    final["TRADER"] = _first(final, ["_TRADER_OP"])
    final["BANCA"] = _first(final, ["BANCA", "_BANCA_OP"])
    final["CARTERA"] = _first(final, ["CARTERA", "_CARTERA_OP"])
    final["EJECUTIVO"] = _first(final, ["EJECUTIVO", "_EJECUTIVO_OP"])
    final["¿TIENE CTA?"] = _first(final, ["TIENE_CTA"])
    account = final["¿TIENE CTA?"].astype("string").str.upper()
    final["CUENTAS"] = np.select(
        [
            account.str.contains("BIMONEDA", na=False),
            account.str.contains("USD", na=False),
            account.str.contains("PEN", na=False),
        ],
        ["BIMONEDA", "USD", "PEN"],
        default=None,
    )
    final["FACTURACIÓN"] = _first(
        final, ["VENTAS_2025", "FACT_TOP10K_2024", "CEF_2025"]
    )
    final["IMP_TOTAL"] = _first(final, ["IMP_2026", "IMP_ANTERIOR", "IMP_2025"])
    final["EXP_TOTAL"] = _first(final, ["EXP_2026", "EXP_ANTERIOR", "EXP_2025"])
    for column in (
        "IMP_AFRICA", "IMP_AMERICA_NORTE", "IMP_AMERICA_CENTRAL",
        "IMP_AMERICA_SUR", "IMP_ASIA", "IMP_EUROPA", "IMP_OCEANIA",
    ):
        if column not in final:
            final[column] = np.nan
    final["VERITRADE TOTAL"] = (
        pd.to_numeric(final["IMP_TOTAL"], errors="coerce").fillna(0)
        + pd.to_numeric(final["EXP_TOTAL"], errors="coerce").fillna(0)
    )
    imp = pd.to_numeric(final["IMP_TOTAL"], errors="coerce").fillna(0)
    exp = pd.to_numeric(final["EXP_TOTAL"], errors="coerce").fillna(0)
    final["IMPORTA o EXPORTA"] = np.select(
        [(imp > 0) & (exp > 0), imp > 0, exp > 0],
        ["IMPORTA Y EXPORTA", "IMPORTA", "EXPORTA"],
        default="NO REGISTRA",
    )
    final["¿Es empresa China?"] = _first(final, ["ES_EMPRESA_CHINA"])
    final["Moneda_Deuda RCC"] = _first(final, ["MONEDA_DEUDA"])
    ruc = _first(final, ["RUC"]).astype("string").str.replace(r"\.0$", "", regex=True)
    final["Es_Empresa_RUC20"] = np.where(ruc.str.startswith("20", na=False), "SI", "NO")
    nops = pd.to_numeric(final.get("N_OPERACIONES_2026"), errors="coerce").fillna(0)
    final["ACTIVIDAD CAMBIOS"] = np.where(
        (nops > 0) | final["TRADER"].notna(), "SI", "NO"
    )
    last_date = pd.to_datetime(final["ULTIMA_FECHA_OPERACION"], errors="coerce")
    final["MESES_INACTIVOS"] = np.where(
        last_date.notna(),
        (cutoff.year - last_date.dt.year) * 12 + cutoff.month - last_date.dt.month,
        np.nan,
    )
    active_months = (
        main.assign(_month=main["fecha_laboral"].dt.to_period("M"))
        .groupby("cu")["_month"].nunique()
    )
    final["MESES_ACTIVOS_2026"] = final["CU"].map(active_months).fillna(0)
    final["FRECUENCIA_MENSUAL_2026"] = (
        nops / final["MESES_ACTIVOS_2026"].replace(0, np.nan)
    )
    final["CREC_ROF_26_VS_25_YTD"] = _growth(
        final.get("ROF_2026"), final.get("ROF_2025_YTD")
    )
    final["CREC_VOL_26_VS_25_YTD"] = _growth(
        final.get("VOLUMEN_USD_2026"), final.get("VOLUMEN_USD_2025_YTD")
    )
    final["CREC_NOPS_26_VS_25_YTD"] = _growth(
        final.get("N_OPERACIONES_2026"), final.get("N_OPERACIONES_2025_YTD")
    )
    final["DATA_AS_OF"] = cutoff.date()
    final["DATA_AS_OF_BASE"] = cutoff_base

    missing_final = [
        column for column in FINAL_COLUMNS if column not in final
    ]
    if missing_final:
        final = pd.concat(
            [
                final,
                pd.DataFrame(np.nan, index=final.index, columns=missing_final),
            ],
            axis=1,
        )
    operation_metric_prefixes = (
        "ROF_2026", "VOLUMEN_USD_2026", "N_OPERACIONES_2026",
        "ROF_PROM_2026", "VOLUMEN_USD_PROM_2026", "SPREAD_PROM_2026",
        "ROF_COMPRA_2026", "ROF_VENTA_2026", "VOLUMEN_USD_COMPRA_2026",
        "VOLUMEN_USD_VENTA_2026", "ROF_2025", "VOLUMEN_USD_2025",
        "N_OPERACIONES_2025", "ROF_2025_YTD", "VOLUMEN_USD_2025_YTD",
        "N_OPERACIONES_2025_YTD", "MESES_ACTIVOS_2026",
    )
    for column in operation_metric_prefixes:
        if column in final:
            final[column] = pd.to_numeric(final[column], errors="coerce").fillna(0)
    return final[FINAL_COLUMNS], cutoff.date(), cutoff_base


def build_portfolio_workbook(
    consolidated: pd.DataFrame,
    operations: pd.DataFrame,
    vpc: pd.DataFrame,
    summaries: list[dict],
    totals: dict,
    progress_callback: Callable[[str, int], None] | None = None,
) -> bytes:
    output = BytesIO()
    workbook = Workbook(write_only=True)
    sheets = (
        ("Consolidado", consolidated),
        ("Operaciones_Unificadas", operations),
        ("VPC_Limpia", vpc),
        ("Resumen", pd.DataFrame(summaries)),
    )
    total_rows = max(1, sum(len(frame) for _, frame in sheets))
    written_rows = 0
    for name, frame in sheets:
        if progress_callback:
            progress_callback(f"Escribiendo hoja {name}", 50 + int(45 * written_rows / total_rows))
        sheet = workbook.create_sheet(name)
        sheet.freeze_panes = "A2"
        _append_header(sheet, list(frame.columns))
        for row_index, row in enumerate(
            frame.itertuples(index=False, name=None), start=1
        ):
            sheet.append([_excel_value(value) for value in row])
            if (
                progress_callback
                and (row_index % 2000 == 0 or row_index == len(frame))
            ):
                progress_callback(
                    f"Escribiendo hoja {name}",
                    50 + int(45 * (written_rows + row_index) / total_rows),
                )
        _set_widths(sheet, frame)
        if len(frame.columns):
            sheet.auto_filter.ref = (
                f"A1:{get_column_letter(len(frame.columns))}{len(frame) + 1}"
            )
        if name == "Resumen":
            sheet.append([])
            _append_header(sheet, list(totals))
            sheet.append([_excel_value(value) for value in totals.values()])
        written_rows += len(frame)
    workbook.save(output)
    return output.getvalue()


def _append_header(sheet, headers: list[str]) -> None:
    cells = []
    for header in headers:
        cell = WriteOnlyCell(sheet, value=header)
        cell.fill = PatternFill("solid", fgColor="038539")
        cell.font = Font(color="FFFFFF", bold=True, size=9)
        cell.alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=True
        )
        cells.append(cell)
    sheet.append(cells)


def _set_widths(sheet, frame: pd.DataFrame) -> None:
    for position, column in enumerate(frame.columns, 1):
        sample = [str(column), *frame[column].head(150).dropna().astype(str).tolist()]
        width = min(max(max(map(len, sample), default=10) + 2, 12), 42)
        sheet.column_dimensions[get_column_letter(position)].width = width


def _excel_value(value):
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if hasattr(value, "to_pydatetime"):
        return value.to_pydatetime()
    if hasattr(value, "item"):
        try:
            return value.item()
        except (TypeError, ValueError):
            return value
    return value
