# Reportes FX → Human Edge native integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Retire the standalone `reportefx_lab` FastAPI service and turn it into a native Human Edge
page (`web/reports.jsx` + `kyo/reports/`) that reads the operations HE already has loaded
(`app_state.clean`) instead of asking the user to re-upload them — only the targets/metas file is
uploaded.

**Architecture:** New `kyo/reports/` bounded context (domain/application/presentation, matching
`kyo/pricing/`) wraps the reconciliation engine ported from `reportefx_lab/reportefx/engine.py`. The
domain engine takes an already-normalized operations `DataFrame` instead of raw file bytes; the
application layer adapts `app_state.clean`'s HE column names into the engine's canonical schema and
owns an ephemeral in-memory session-token store (same as the lab's current design — no persistence).
A new `web/reports.jsx` view, wired into the existing shell/nav, renders the dashboard with HE's own
design tokens instead of the lab's bespoke CSS.

**Tech Stack:** FastAPI + pandas (backend, matches the rest of `kyo/`), React (no build step, Babel
in-browser transpilation, matches every other `web/*.jsx` view), `unittest` (matches the existing
test suite — no pytest in this repo).

**Spec:** `docs/superpowers/specs/2026-07-13-reportefx-he-integration-design.md` (v2). This plan
covers sub-project 1 only (see that spec's "Scope" section) — it is purely additive and does not
touch MarketPulse.

---

### Task 1: `kyo/reports` package skeleton

**Files:**
- Create: `kyo/reports/__init__.py`
- Create: `kyo/reports/domain/__init__.py`
- Create: `kyo/reports/application/__init__.py`
- Create: `kyo/reports/presentation/__init__.py`

- [ ] **Step 1: Create the four `__init__.py` files**

`kyo/reports/__init__.py`:
```python
"""Contexto delimitado de Reportes FX."""
```

`kyo/reports/domain/__init__.py`:
```python
"""Motor puro de reconciliación de Reportes FX."""
```

`kyo/reports/application/__init__.py`:
```python
"""Adaptador de app_state y orquestación de sesiones de Reportes FX."""
```

`kyo/reports/presentation/__init__.py`:
```python
"""Adaptadores HTTP del contexto de Reportes FX."""
```

- [ ] **Step 2: Verify the package imports cleanly**

Run: `.venv/bin/python -c "import kyo.reports, kyo.reports.domain, kyo.reports.application, kyo.reports.presentation; print('ok')"`
Expected: `ok`

- [ ] **Step 3: Commit**

```bash
git add kyo/reports/__init__.py kyo/reports/domain/__init__.py kyo/reports/application/__init__.py kyo/reports/presentation/__init__.py
git commit -m "kyo/reports: scaffold bounded-context package"
```

---

### Task 2: Domain engine — port + operations entry-point refactor

**Files:**
- Create: `kyo/reports/domain/engine.py`
- Test: `tests/test_reports_engine.py`
- Create (fixture): `tests/fixtures/reports/metas_fiorella.csv` (copied from
  `reportefx_lab/sample/metas_fiorella.csv`)

This ports `reportefx_lab/reportefx/engine.py` almost verbatim. The one structural change: the
lab's `normalize_operations(bytes, filename)` (which parsed raw CSV/Excel bytes for the operations
side) is replaced by `finalize_operations(frame)`, which takes an **already column-renamed**
DataFrame — because the new caller (`kyo/reports/application/service.py`, Task 3) supplies
`app_state.clean` pre-renamed to the engine's canonical schema, not raw file bytes. Everything past
the old function's renaming step (`_rename_best(raw, OPS_MAP)`) is preserved byte-for-byte.
`analyze_files` becomes `analyze_operations`, taking `operations: pd.DataFrame` +
`operations_label: str` instead of `operations_content: bytes` + `operations_filename: str`.

Targets-file handling (`normalize_targets`, `normalize_group_progress`, `normalize_target_source`,
`_read_table`, `_rename_best`) is completely unchanged — the metas/resultados file is still uploaded
as bytes.

- [ ] **Step 1: Copy the fixture sample file**

```bash
mkdir -p tests/fixtures/reports
cp reportefx_lab/sample/metas_fiorella.csv tests/fixtures/reports/metas_fiorella.csv
```

- [ ] **Step 2: Write the failing tests**

Create `tests/test_reports_engine.py`:

```python
"""Cobertura del motor de Reportes FX portado a kyo.reports."""

from __future__ import annotations

import io
import unittest
from pathlib import Path

import pandas as pd

from kyo.reports.domain.engine import (
    analyze_operations,
    export_workbook,
    finalize_operations,
    normalize_group_progress,
    normalize_target_source,
    normalize_targets,
)


OPS_COLUMNS = ["date", "client", "cu", "operation_type", "channel", "spread", "volume", "rof", "executive", "product"]

OPS_ROWS = [
    ["2025-01-10", "Cliente A", "1", "Compra", "MD", 10, 1000, 100, "FIORELLA MATOS PACHECO", "TRADING"],
    ["2026-01-10", "Cliente A", "1", "Compra", "MD", 12, 1200, 130, "FIORELLA MATOS PACHECO", "TRADING"],
    ["2026-01-11", "Cliente B", "2", "Venta", "MD", 14, 1800, 170, "FIORELLA MATOS PACHECO", "FORWARD"],
]

CORP_OPS_ROWS = [
    ["2025-01-10", "Cliente A", "1", "Compra", "MD", 10, 1000, 90, "ANDREA STEPHANIE DUPEYRAT DIAZ", "TRADING"],
    ["2026-01-10", "Cliente A", "1", "Compra", "MD", 12, 1200, 100, "ANDREA STEPHANIE DUPEYRAT DIAZ", "TRADING"],
    ["2026-01-11", "Cliente B", "2", "Venta", "MD", 14, 1800, 200, "GONZALES HERNANDEZ ANGIE KATHERINE", "FORWARD"],
]

TARGETS = """AÑO,Mes,Meta,ROF,MONTO USD (formateado),Avance,nombres
2025,ENERO,,243447,5368920,,FIORELLA MATOS PACHECO
2026,ENERO,279613,290984,5433377,104 %,FIORELLA MATOS PACHECO
2026,JULIO,306966,,,,FIORELLA MATOS PACHECO
""".encode("utf-8")


def _operations_frame(rows):
    return pd.DataFrame(rows, columns=OPS_COLUMNS)


def corporate_progress_xlsx() -> bytes:
    frame = pd.DataFrame([
        ["GRUPO 1", "Total", "10,000", "4,000", "40 %"],
        ["GRUPO 1", "ANDREA STEPHANIE DUPEYRAT DIAZ", "6,000", "2,500", "42 %"],
        ["GRUPO 1", "GONZALES HERNANDEZ ANGIE KATHERINE", "4,000", "1,500", "38 %"],
        ["Total", "", "10,000", "4,000", "40 %"],
    ], columns=["Level1", "Level2", "Meta", "ROF", "Avance"])
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False)
    return output.getvalue()


class ReportsEngineTest(unittest.TestCase):
    def test_finalize_operations_normalizes_canonical_frame(self):
        frame, _ = finalize_operations(_operations_frame(OPS_ROWS))
        self.assertEqual(3, len(frame))
        self.assertEqual("Spot", frame.iloc[0]["product"])
        self.assertEqual("FIORELLA MATOS PACHECO", frame.iloc[0]["executive_key"])

    def test_finalize_operations_drops_rows_with_zero_volume(self):
        rows = OPS_ROWS + [["2026-02-01", "Cliente C", "3", "Compra", "MD", 5, 0, 0, "FIORELLA MATOS PACHECO", "TRADING"]]
        frame, warnings = finalize_operations(_operations_frame(rows))
        self.assertEqual(3, len(frame))
        self.assertEqual(1, len(warnings))

    def test_reads_target_csv_and_recalculates_progress(self):
        frame, _ = normalize_targets(TARGETS, "metas.csv")
        january = frame[(frame.year == 2026) & (frame.month == 1)].iloc[0]
        july = frame[(frame.year == 2026) & (frame.month == 7)].iloc[0]
        self.assertEqual(279613, january.target)
        self.assertEqual(290984, january.official_rof)
        self.assertTrue(pd.isna(july.official_rof))
        self.assertTrue(pd.isna(july.official_volume))

    def test_official_targets_drive_rof_and_detail_drives_breakdown(self):
        operations, _ = finalize_operations(_operations_frame(OPS_ROWS))
        result = analyze_operations(operations, "operaciones activas", TARGETS, "metas.csv", cutoff="2026-01-31")
        dashboard = result.payload["dashboard"]
        january = dashboard["charts"]["rof"]["rows"][0]
        self.assertEqual(290984, january["rof_2026"])
        self.assertEqual(2, dashboard["summary"]["current_clients"])
        self.assertAlmostEqual(13.0, dashboard["summary"]["current_spread"])
        progress = dashboard["tables"]["progress"][0]["progress"]
        self.assertAlmostEqual(290984 / 279613 * 100, progress)
        self.assertEqual(290984 - 300, result.reconciliation.iloc[1]["rof_difference"] * -1)
        self.assertEqual("operaciones activas", result.payload["files"]["operations"])

    def test_full_monthly_csv_keeps_future_2026_targets(self):
        content = (Path(__file__).parent / "fixtures" / "reports" / "metas_fiorella.csv").read_bytes()
        operations, _ = finalize_operations(_operations_frame(OPS_ROWS))
        result = analyze_operations(
            operations, "operaciones activas", content, "metas_fiorella.csv",
            cutoff="2026-06-30", target_schema="banca_negocio_mensual",
        )
        rows = result.payload["dashboard"]["charts"]["rof"]["rows"]
        self.assertEqual(12, len(rows))
        self.assertEqual(306966, rows[7]["target"])
        self.assertIsNone(rows[7]["rof_2026"])
        self.assertEqual(319124, rows[11]["target"])
        self.assertIsNone(rows[11]["rof_2026"])

    def test_explicit_schema_rejects_the_other_layout(self):
        with self.assertRaisesRegex(ValueError, "no corresponde a Banca Empresa"):
            normalize_target_source(TARGETS, "metas.csv", schema="corporativa_grupos")

    def test_banca_empresa_alias_selects_group_layout(self):
        schema, frame, warnings = normalize_target_source(
            corporate_progress_xlsx(), "avance_grupos.xlsx", schema="banca_empresa",
        )
        self.assertEqual("corporativa_grupos", schema)
        self.assertEqual(4, len(frame))
        self.assertEqual([], warnings)

    def test_detects_corporate_group_excel_and_separates_totals(self):
        content = corporate_progress_xlsx()
        schema, frame, warnings = normalize_target_source(content, "avance_grupos.xlsx")
        self.assertEqual("corporativa_grupos", schema)
        self.assertEqual(2, len(frame[frame.row_type == "executive"]))
        self.assertEqual(1, len(frame[frame.row_type == "group_total"]))
        self.assertEqual(1, len(frame[frame.row_type == "grand_total"]))
        self.assertEqual(10000, frame[frame.row_type == "grand_total"].iloc[0].target)
        self.assertEqual([], warnings)

    def test_corporate_excel_replaces_personal_targets(self):
        operations, _ = finalize_operations(_operations_frame(CORP_OPS_ROWS))
        result = analyze_operations(
            operations, "operaciones activas", corporate_progress_xlsx(), "avance_grupos.xlsx",
            cutoff="2026-01-31",
        )
        dashboard = result.payload["dashboard"]
        self.assertEqual("corporativa_grupos", result.payload["source_schema"])
        self.assertEqual(10000, dashboard["summary"]["current_target"])
        self.assertEqual(4000, dashboard["summary"]["current_rof"])
        self.assertEqual(40, dashboard["summary"]["current_progress"])
        self.assertEqual(2, len(dashboard["group_progress"]["executives"]))
        self.assertEqual(300, dashboard["charts"]["rof"]["rows"][0]["rof_2026"])
        self.assertEqual(-2400, result.group_reconciliation.iloc[0]["rof_difference"])
        self.assertTrue(result.reconciliation.empty)

        workbook = pd.ExcelFile(io.BytesIO(export_workbook(result)))
        self.assertIn("Avance por grupo", workbook.sheet_names)
        self.assertIn("Conciliacion grupos", workbook.sheet_names)
        self.assertNotIn("Metas normalizadas", workbook.sheet_names)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `.venv/bin/python -m unittest tests.test_reports_engine -v`
Expected: `ModuleNotFoundError: No module named 'kyo.reports.domain.engine'`

- [ ] **Step 4: Write `kyo/reports/domain/engine.py`**

```python
"""kyo/reports/domain/engine.py — motor de reconciliación de Reportes FX.

Puro pandas/stdlib: sin FastAPI, sin conocimiento de HE. Recibe operaciones ya
normalizadas a su esquema canónico — kyo.reports.application.service adapta
app_state.clean (columnas de HE) a este esquema antes de llamar aquí."""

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
    text = str(value).strip().replace(" ", "").replace(" ", "")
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


def finalize_operations(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """frame ya tiene columnas canónicas: date, cu, client, product, currency,
    operation_type, channel, volume, rof, trader, portfolio, executive."""
    frame = frame.copy()
    required = {"date", "volume", "rof", "executive"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError("El detalle de operaciones no contiene columnas requeridas: " + ", ".join(missing))

    source_rows = len(frame)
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
    if len(frame) < source_rows:
        warnings.append(f"{source_rows - len(frame)} filas del detalle fueron descartadas por fecha, ejecutivo o volumen inválido.")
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
            "El archivo no corresponde a Banca Empresa. Debe contener: "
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
        raise ValueError("Formato de metas no reconocido. Selecciona Banca Negocio o Banca Empresa.")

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


def analyze_operations(
    operations: pd.DataFrame,
    operations_label: str,
    targets_content: bytes,
    targets_filename: str,
    cutoff: str | None = None,
    executive: str | None = None,
    target_schema: str | None = None,
) -> AnalysisResult:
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
    warnings = list(target_warnings)
    if unmatched_targets:
        warnings.append(f"{len(unmatched_targets)} ejecutivos de metas no tienen operaciones asociadas.")
    if unmatched_operations:
        warnings.append(f"{len(unmatched_operations)} ejecutivos del detalle no aparecen en metas.")

    payload = {
        "privacy": "Procesado localmente · archivos no persistidos",
        "files": {"operations": operations_label, "targets": targets_filename},
        "source_schema": source_schema,
        "warnings": warnings,
        "matching": {"unmatched_targets": unmatched_targets, "unmatched_operations": unmatched_operations},
        "dashboard": {
            "period": {"current": current_year, "previous": previous_year, "years": [previous_year, current_year], "cutoff": cutoff_date.date().isoformat(), "comparison": "vs. mes anterior"},
            "summary": summary,
            "filters": {"executives": executive_options, "selected_executive": executive or ""},
            "source_labels": {
                "official": "Excel Banca Empresa por grupos" if source_schema == "corporativa_grupos" else "CSV mensual",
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
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `.venv/bin/python -m unittest tests.test_reports_engine -v`
Expected: `OK` (9 tests)

- [ ] **Step 6: Run the architecture test to confirm the domain layer stays pure**

Run: `.venv/bin/python -m unittest tests.test_architecture -v`
Expected: `OK`

- [ ] **Step 7: Commit**

```bash
git add kyo/reports/domain/engine.py tests/test_reports_engine.py tests/fixtures/reports/metas_fiorella.csv
git commit -m "kyo/reports: port reconciliation engine, take operations as a DataFrame"
```

---

### Task 3: Application service — `app_state.clean` adapter + session store

**Files:**
- Create: `kyo/reports/application/service.py`
- Test: `tests/test_reports_service.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_reports_service.py`:

```python
"""Cobertura del adaptador app_state.clean -> Reportes FX."""

from __future__ import annotations

import unittest

import pandas as pd

from kyo.reports.application import service
from kyo.shared.application.state import DataStatus, app_state


TARGETS = ("AÑO,Mes,Meta,ROF,MONTO USD (formateado),Avance,nombres\n"
           "2026,ENERO,1000,300,20000,30 %,FIORELLA MATOS PACHECO\n").encode()


def _clean_frame():
    return pd.DataFrame([
        {"fecha_laboral": pd.Timestamp("2026-01-10"), "cu": "0000001", "nombre_cliente": "Cliente A",
         "producto": "Spot", "moneda": "USD", "tipo_ope": "Compra", "canal": "MD",
         "volumen_usd": 1200.0, "spread": 12.0, "rof": 130, "trader": "Trader A",
         "cartera": "Cartera A", "ejecutivo": "FIORELLA MATOS PACHECO"},
        {"fecha_laboral": pd.Timestamp("2026-01-11"), "cu": "0000002", "nombre_cliente": "Cliente B",
         "producto": "Forward", "moneda": "USD", "tipo_ope": "Venta", "canal": "MD",
         "volumen_usd": 1800.0, "spread": 14.0, "rof": 170, "trader": "Trader A",
         "cartera": "Cartera A", "ejecutivo": "FIORELLA MATOS PACHECO"},
    ])


class ReportsServiceTest(unittest.TestCase):
    def tearDown(self):
        app_state.reset()
        service.SESSIONS.clear()

    def test_get_context_reports_not_ready_without_clean_data(self):
        app_state.reset()
        context = service.get_context()
        self.assertFalse(context["ready"])
        self.assertIsNone(context["filename"])

    def test_get_context_reports_active_dataset(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        app_state.filename = "operaciones.xlsx"
        context = service.get_context()
        self.assertTrue(context["ready"])
        self.assertEqual("operaciones.xlsx", context["filename"])
        self.assertEqual(2, context["rows"])
        self.assertEqual("2026-01-11", context["latest_date"])

    def test_get_context_filters_by_cartera(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        app_state.filename = "operaciones.xlsx"
        context = service.get_context(cartera="Otra cartera")
        self.assertFalse(context["ready"])
        self.assertEqual(0, context["rows"])

    def test_run_analysis_without_active_dataset_raises(self):
        app_state.reset()
        with self.assertRaisesRegex(ValueError, "Carga primero"):
            service.run_analysis(
                cartera="", executive="", cutoff="2026-01-31", target_schema="banca_negocio_mensual",
                targets_content=TARGETS, targets_filename="metas.csv",
            )

    def test_run_analysis_uses_active_dataset(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        app_state.filename = "operaciones.xlsx"
        payload = service.run_analysis(
            cartera="", executive="", cutoff="2026-01-31", target_schema="banca_negocio_mensual",
            targets_content=TARGETS, targets_filename="metas.csv",
        )
        self.assertIn("token", payload)
        self.assertEqual(2, payload["dashboard"]["summary"]["current_clients"])
        self.assertIn(payload["token"], service.SESSIONS)

    def test_run_analysis_cartera_filter_excludes_other_books(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        with self.assertRaises(ValueError):
            service.run_analysis(
                cartera="Otra cartera", executive="", cutoff="2026-01-31", target_schema="banca_negocio_mensual",
                targets_content=TARGETS, targets_filename="metas.csv",
            )

    def test_get_export_returns_none_for_unknown_token(self):
        self.assertIsNone(service.get_export("no-existe"))

    def test_get_export_returns_workbook_bytes_for_known_token(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        payload = service.run_analysis(
            cartera="", executive="", cutoff="2026-01-31", target_schema="banca_negocio_mensual",
            targets_content=TARGETS, targets_filename="metas.csv",
        )
        content = service.get_export(payload["token"])
        self.assertIsNotNone(content)
        self.assertGreater(len(content), 0)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv/bin/python -m unittest tests.test_reports_service -v`
Expected: `ModuleNotFoundError: No module named 'kyo.reports.application.service'`

- [ ] **Step 3: Write `kyo/reports/application/service.py`**

```python
"""kyo/reports/application/service.py — adapta app_state.clean al esquema del
motor de Reportes FX y orquesta las sesiones de análisis (token efímero en
memoria, sin persistencia — igual que el laboratorio original)."""

from __future__ import annotations

import secrets

import pandas as pd

from kyo.reports.domain.engine import AnalysisResult, analyze_operations, export_workbook, finalize_operations
from kyo.shared.application.state import app_state

HE_OPS_MAP = {
    "fecha_laboral": "date", "cu": "cu", "nombre_cliente": "client", "producto": "product",
    "moneda": "currency", "tipo_ope": "operation_type", "canal": "channel",
    "volumen_usd": "volume", "spread": "spread", "rof": "rof", "trader": "trader",
    "cartera": "portfolio", "ejecutivo": "executive",
}

SESSIONS: dict[str, AnalysisResult] = {}


def _snapshot(cartera: str) -> tuple[pd.DataFrame | None, str | None]:
    with app_state._lock:
        clean = app_state.clean.copy() if app_state.clean is not None else None
        filename = app_state.filename
    if clean is not None and cartera and "cartera" in clean.columns:
        clean = clean[clean["cartera"].astype(str) == cartera]
    return clean, filename


def get_context(cartera: str = "") -> dict:
    clean, filename = _snapshot(cartera)
    if clean is None or clean.empty:
        return {"ready": False, "filename": filename, "rows": 0, "latest_date": None}
    latest_date = None
    if "fecha_laboral" in clean.columns:
        max_date = clean["fecha_laboral"].max()
        if pd.notna(max_date):
            latest_date = str(pd.Timestamp(max_date).date())
    return {"ready": True, "filename": filename, "rows": int(len(clean)), "latest_date": latest_date}


def run_analysis(
    cartera: str,
    executive: str,
    cutoff: str | None,
    target_schema: str | None,
    targets_content: bytes,
    targets_filename: str,
) -> dict:
    clean, filename = _snapshot(cartera)
    if clean is None:
        raise ValueError("Carga primero el detalle de operaciones en Fuentes de datos.")
    renamed = clean.rename(columns=HE_OPS_MAP)
    operations, op_warnings = finalize_operations(renamed)
    label = filename or "Operaciones activas de Human Edge"
    result = analyze_operations(
        operations, label, targets_content, targets_filename,
        cutoff=cutoff, executive=executive or None, target_schema=target_schema,
    )
    if op_warnings:
        result.payload["warnings"] = op_warnings + result.payload["warnings"]
    token = secrets.token_urlsafe(12)
    SESSIONS[token] = result
    return {**result.payload, "token": token}


def get_export(token: str) -> bytes | None:
    result = SESSIONS.get(token)
    if result is None:
        return None
    return export_workbook(result)
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `.venv/bin/python -m unittest tests.test_reports_service -v`
Expected: `OK` (7 tests)

- [ ] **Step 5: Commit**

```bash
git add kyo/reports/application/service.py tests/test_reports_service.py
git commit -m "kyo/reports: adapt app_state.clean into the engine's canonical schema"
```

---

### Task 4: Presentation router + bootstrap registration

**Files:**
- Create: `kyo/reports/presentation/api.py`
- Modify: `kyo/bootstrap.py`
- Test: `tests/test_reports_api.py`
- Modify: `tests/test_smoke.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_reports_api.py`:

```python
"""Cobertura HTTP del router de Reportes FX."""

from __future__ import annotations

import io
import unittest

import pandas as pd
from fastapi.testclient import TestClient

from kyo.bootstrap import app
from kyo.shared.application.state import DataStatus, app_state


TARGETS = ("AÑO,Mes,Meta,ROF,MONTO USD (formateado),Avance,nombres\n"
           "2026,ENERO,1000,300,20000,30 %,FIORELLA MATOS PACHECO\n").encode()


def _clean_frame():
    return pd.DataFrame([
        {"fecha_laboral": pd.Timestamp("2026-01-10"), "cu": "0000001", "nombre_cliente": "Cliente A",
         "producto": "Spot", "moneda": "USD", "tipo_ope": "Compra", "canal": "MD",
         "volumen_usd": 1200.0, "spread": 12.0, "rof": 130, "trader": "Trader A",
         "cartera": "Cartera A", "ejecutivo": "FIORELLA MATOS PACHECO"},
    ])


class ReportsApiTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        app_state.reset()

    def test_context_reports_not_ready_without_active_dataset(self):
        app_state.reset()
        response = self.client.get("/api/reports/context")
        self.assertEqual(200, response.status_code)
        self.assertFalse(response.json()["ready"])

    def test_analyze_without_active_dataset_returns_400(self):
        app_state.reset()
        response = self.client.post(
            "/api/reports/analyze",
            files={"targets_file": ("metas.csv", TARGETS, "text/csv")},
            data={"cutoff": "2026-01-31", "target_schema": "banca_negocio_mensual"},
        )
        self.assertEqual(400, response.status_code)

    def test_analyze_and_export_round_trip(self):
        app_state.clean = _clean_frame()
        app_state.data_status = DataStatus.READY
        app_state.filename = "operaciones.xlsx"
        response = self.client.post(
            "/api/reports/analyze",
            files={"targets_file": ("metas.csv", TARGETS, "text/csv")},
            data={"cutoff": "2026-01-31", "target_schema": "banca_negocio_mensual"},
        )
        self.assertEqual(200, response.status_code, response.text)
        token = response.json()["token"]

        export_response = self.client.get(f"/api/reports/export/{token}")
        self.assertEqual(200, export_response.status_code)
        self.assertEqual(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            export_response.headers["content-type"],
        )
        workbook = pd.ExcelFile(io.BytesIO(export_response.content))
        self.assertIn("Resumen mensual", workbook.sheet_names)

    def test_export_with_unknown_token_returns_404(self):
        response = self.client.get("/api/reports/export/no-existe")
        self.assertEqual(404, response.status_code)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv/bin/python -m unittest tests.test_reports_api -v`
Expected: `ModuleNotFoundError: No module named 'kyo.reports.presentation.api'`

- [ ] **Step 3: Write `kyo/reports/presentation/api.py`**

```python
"""kyo/reports/presentation/api.py — /api/reports/*"""

from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from kyo.reports.application import service

router = APIRouter()


@router.get("/api/reports/context")
async def context(cartera: str = ""):
    return service.get_context(cartera)


@router.post("/api/reports/analyze")
async def analyze(
    targets_file: UploadFile = File(...),
    cutoff: str = Form(""),
    executive: str = Form(""),
    target_schema: str = Form("banca_negocio_mensual"),
    cartera: str = Form(""),
):
    try:
        payload = service.run_analysis(
            cartera=cartera,
            executive=executive,
            cutoff=cutoff or None,
            target_schema=target_schema or None,
            targets_content=await targets_file.read(),
            targets_filename=targets_file.filename or "metas.csv",
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return payload


@router.get("/api/reports/export/{token}")
async def export(token: str):
    content = service.get_export(token)
    if content is None:
        raise HTTPException(404, "Reporte no encontrado; vuelve a generarlo.")
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="reporte_fx.xlsx"'},
    )
```

- [ ] **Step 4: Register the router in `kyo/bootstrap.py`**

In `kyo/bootstrap.py`, add the import next to the other presentation imports (after the `quotes_api` line, `kyo/bootstrap.py:30`):

```python
from kyo.quotes.presentation import api as quotes_api
from kyo.reports.presentation import api as reports_api
```

And register it next to the other `include_router` calls (after `kyo/bootstrap.py:81`'s `app.include_router(quotes_api.router)`):

```python
app.include_router(quotes_api.router)
app.include_router(reports_api.router)
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `.venv/bin/python -m unittest tests.test_reports_api -v`
Expected: `OK` (4 tests)

- [ ] **Step 6: Update `tests/test_smoke.py`'s expected registered-paths set**

In `tests/test_smoke.py`, the `expected` set inside `test_public_api_contract_is_registered` (around line 14-22):

```python
        expected = {
            "/api/health",
            "/api/data/state",
            "/api/pricing/simulate",
            "/api/quotes",
            "/api/market/context",
            "/api/marketpulse/insights",
            "/api/featured",
            "/api/reports/context",
            "/api/reports/analyze",
        }
```

- [ ] **Step 7: Run the full smoke test**

Run: `.venv/bin/python -m unittest tests.test_smoke -v`
Expected: `OK`

- [ ] **Step 8: Commit**

```bash
git add kyo/reports/presentation/api.py kyo/bootstrap.py tests/test_reports_api.py tests/test_smoke.py
git commit -m "kyo/reports: register /api/reports/* router in bootstrap"
```

---

### Task 5: Full backend regression pass

**Files:** none (verification only)

- [ ] **Step 1: Run the entire test suite**

Run: `.venv/bin/python -m unittest discover -s tests -v`
Expected: `OK`, all tests pass (existing suite + the three new `test_reports_*` files), no
`reportefx_lab` references anywhere in `tests/` or `kyo/`.

- [ ] **Step 2: Confirm no leftover references to the old `reportefx` package**

Run: `grep -rn "from reportefx\|import reportefx" kyo/ tests/ --include="*.py"`
Expected: no output (empty).

---

### Task 6: Frontend — `web/reports.jsx`

**Files:**
- Create: `web/reports.jsx`

This is one new view file, matching the codebase's existing convention of large, self-contained
view modules (`client.jsx` is 2117 lines, `quotes.jsx` 1040, `calendar.jsx` 1079) that define their
own chart primitives inline rather than extracting a shared chart library. `Rp` is the per-file hook
alias suffix (every view picks a unique one — `Sh` for shell.jsx, `Cl` for client.jsx, `DS` for
datasources.jsx, etc. — because all `.jsx` files share one global script scope, so a bare `const {
useState } = React` in two files would collide).

- [ ] **Step 1: Write `web/reports.jsx`**

```jsx
// reports.jsx — Reportes FX: reconciliation dashboard (official targets vs. active operations)
const { useState: useStateRp, useRef: useRefRp, useEffect: useEffectRp } = React;

/* ---------------- formatting ---------------- */
const rpFmt = (value, digits = 0) => value == null || Number.isNaN(Number(value))
  ? "—"
  : new Intl.NumberFormat("es-PE", { maximumFractionDigits: digits }).format(value);
const rpUsd = value => value == null ? "—" : `$ ${rpFmt(value, 0)}`;
const rpThousands = value => value == null ? "—" : rpFmt(Number(value) / 1000, Math.abs(Number(value)) < 10000 ? 1 : 0);
const RP_COLORS = ["#0039A6", "#05BE50", "#E89B2E", "#6B5BD2", "#0E7C86", "#D64550", "#8A97AB"];

/* ---------------- bank auto-detect from the trader's HE profile ---------------- */
function rpNormalizeBank(value) {
  const key = String(value || "").normalize("NFD").replace(/[̀-ͯ]/g, "")
    .toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  if (key.includes("negocio")) return "banca_negocio_mensual";
  if (key.includes("empresa") || key.includes("corporativa") || key.includes("corporativo")) return "corporativa_grupos";
  return null;
}
function rpBankLabel(mode) { return mode === "corporativa_grupos" ? "Banca Empresa" : "Banca Negocio"; }

/* ---------------- shared chart tooltip ---------------- */
function useChartTip() {
  const [tip, setTip] = useStateRp(null);
  const showTip = (event, content) => setTip({ content, x: event.clientX, y: event.clientY });
  const hideTip = () => setTip(null);
  return [tip, showTip, hideTip];
}
function ChartTooltip({ tip }) {
  if (!tip) return null;
  return (
    <div style={{
      position: "fixed", left: Math.min(window.innerWidth - 220, Math.max(12, tip.x + 12)), top: Math.max(12, tip.y - 46),
      background: "var(--ink)", color: "#fff", padding: "6px 10px", borderRadius: 8, fontSize: 11.5, fontWeight: 600,
      pointerEvents: "none", zIndex: 60, whiteSpace: "nowrap", boxShadow: "var(--sh-2)",
    }}>{tip.content}</div>
  );
}
function rpMark(showTip, hideTip, content) {
  return {
    tabIndex: 0, role: "img", "aria-label": content,
    onMouseMove: e => showTip(e, content), onMouseLeave: hideTip,
    onFocus: e => showTip(e, content), onBlur: hideTip,
  };
}

/* ---------------- chart: grouped bars (ROF / volumen), optional target line ---------------- */
function GroupedBarChart({ rows, years, field, showTarget, showTip, hideTip }) {
  const box = { l: 48, r: 705, t: 18, b: 238 };
  const values = rows.flatMap(row => [row[`${field}_${years[0]}`], row[`${field}_${years[1]}`], showTarget ? row.target : null]).filter(v => v != null).map(Number);
  const max = Math.max(...values, 1) * 1.14;
  const groupWidth = (box.r - box.l) / rows.length;
  const barWidth = Math.min(17, groupWidth * 0.28);
  const yPos = v => box.b - Number(v) / max * (box.b - box.t);
  const targetPoints = showTarget ? rows.map((row, i) => row.target == null ? null : [box.l + (i + 0.5) * groupWidth, yPos(row.target)]).filter(Boolean) : [];
  return (
    <svg viewBox="0 0 720 280" style={{ width: "100%", height: "auto", display: "block" }}>
      {[0, 1, 2, 3, 4].map(i => {
        const y = box.t + (box.b - box.t) * i / 4;
        return (
          <g key={i}>
            <line x1={box.l} x2={box.r} y1={y} y2={y} stroke="var(--line)" strokeWidth="1" />
            <text x={box.l - 9} y={y + 3} textAnchor="end" fontSize="9" fill="var(--muted-2)" fontFamily="var(--mono)">{rpThousands(max * (4 - i) / 4)}</text>
          </g>
        );
      })}
      {rows.map((row, index) => {
        const x = box.l + (index + 0.5) * groupWidth;
        return (
          <g key={index}>
            {[[years[0], "var(--muted-2)", -barWidth], [years[1], "var(--green)", 2]].map(([year, color, offset]) => {
              const value = row[`${field}_${year}`];
              if (value == null) return null;
              const top = yPos(value);
              const label = `${row.label} · ${year}: ${rpThousands(value)} mil`;
              return (
                <g key={year}>
                  <rect x={x + offset} y={top} width={barWidth - 2} height={box.b - top} rx="2" fill={color} {...rpMark(showTip, hideTip, label)} />
                  <text x={x + offset + (barWidth - 2) / 2} y={Math.max(box.t + 8, top - 5)} textAnchor="middle" fontSize="9" fontWeight="800" fill="var(--ink)">{rpThousands(value)}</text>
                </g>
              );
            })}
            <text x={x} y="259" textAnchor="middle" fontSize="9" fill="var(--muted-2)">{row.label.slice(0, 3)}</text>
          </g>
        );
      })}
      {showTarget && targetPoints.length > 0 && (
        <polyline points={targetPoints.map(p => p.join(",")).join(" ")} fill="none" stroke="var(--blue)" strokeWidth="2.6" />
      )}
      {showTarget && rows.map((row, index) => {
        if (row.target == null) return null;
        const x = box.l + (index + 0.5) * groupWidth;
        const y = yPos(row.target);
        const label = `${row.label} · Meta ${years[1]}: ${rpThousands(row.target)} mil`;
        return (
          <g key={"t" + index}>
            <circle cx={x} cy={y} r="4.5" fill="var(--blue)" {...rpMark(showTip, hideTip, label)} />
            <text x={x} y={Math.max(box.t + 8, y - 8)} textAnchor="middle" fontSize="9" fontWeight="800" fill="var(--blue)">{rpThousands(row.target)}</text>
          </g>
        );
      })}
    </svg>
  );
}

/* ---------------- chart: line series (spread / clientes) ---------------- */
function LineSeriesChart({ rows, years, digits, showTip, hideTip }) {
  const box = { l: 48, r: 705, t: 18, b: 238 };
  const values = rows.flatMap(row => years.map(year => row[String(year)])).filter(v => v != null).map(Number);
  const max = Math.max(...values, 1) * 1.12;
  const groupWidth = (box.r - box.l) / rows.length;
  const yPos = v => box.b - Number(v) / max * (box.b - box.t);
  return (
    <svg viewBox="0 0 720 280" style={{ width: "100%", height: "auto", display: "block" }}>
      {[0, 1, 2, 3, 4].map(i => {
        const y = box.t + (box.b - box.t) * i / 4;
        return (
          <g key={i}>
            <line x1={box.l} x2={box.r} y1={y} y2={y} stroke="var(--line)" strokeWidth="1" />
            <text x={box.l - 9} y={y + 3} textAnchor="end" fontSize="9" fill="var(--muted-2)" fontFamily="var(--mono)">{rpFmt(max * (4 - i) / 4, digits)}</text>
          </g>
        );
      })}
      {years.map((year, seriesIndex) => {
        const points = rows.map((row, index) => {
          const value = row[String(year)];
          if (value == null) return null;
          return [box.l + (index + 0.5) * groupWidth, yPos(value), value, row.label];
        }).filter(Boolean);
        const color = seriesIndex ? "var(--green)" : "var(--muted-2)";
        return (
          <g key={year}>
            {points.length > 0 && <polyline points={points.map(p => `${p[0]},${p[1]}`).join(" ")} fill="none" stroke={color} strokeWidth="2.4" />}
            {points.map(([x, y, value, label], i) => {
              const content = `${label} · ${year}: ${rpFmt(value, digits)}`;
              return (
                <g key={i}>
                  <circle cx={x} cy={y} r="4.5" fill={color} {...rpMark(showTip, hideTip, content)} />
                  <text x={x} y={seriesIndex ? y + 16 : y - 8} textAnchor="middle" fontSize="9" fontWeight="800" fill="var(--ink)">{rpFmt(value, digits)}</text>
                </g>
              );
            })}
          </g>
        );
      })}
      {rows.map((row, index) => (
        <text key={index} x={box.l + (index + 0.5) * groupWidth} y="259" textAnchor="middle" fontSize="9" fill="var(--muted-2)">{row.label.slice(0, 3)}</text>
      ))}
    </svg>
  );
}

/* ---------------- chart: donut (tipo de operación / producto) ---------------- */
function DonutChart({ rows, showTip, hideTip }) {
  if (!rows.length) return <div style={{ padding: 18, fontSize: 12.5, color: "var(--muted)", textAlign: "center" }}>Sin datos</div>;
  const radius = 64;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;
  return (
    <svg viewBox="0 0 430 235" style={{ width: "100%", height: "auto", display: "block" }}>
      <circle cx="105" cy="116" r={radius} fill="none" stroke="var(--surface-3)" strokeWidth="28" />
      {rows.map((row, index) => {
        const length = Number(row.value) / 100 * circumference;
        const dashOffset = -offset;
        offset += length;
        const label = `${row.label}: ${rpFmt(row.value, 1)}%`;
        return (
          <g key={index}>
            <circle cx="105" cy="116" r={radius} fill="none" stroke={RP_COLORS[index % RP_COLORS.length]} strokeWidth="28"
              strokeDasharray={`${length} ${circumference - length}`} strokeDashoffset={dashOffset} transform="rotate(-90 105 116)"
              {...rpMark(showTip, hideTip, label)} />
            <rect x="210" y={50 + index * 34} width="10" height="10" rx="2" fill={RP_COLORS[index % RP_COLORS.length]} />
            <text x="230" y={59 + index * 34} textAnchor="start" fontSize="11" fill="var(--ink-2)">{row.label}</text>
            <text x="405" y={59 + index * 34} textAnchor="end" fontSize="9" fontWeight="800" fill="var(--ink)">{rpFmt(row.value, 1)}%</text>
          </g>
        );
      })}
    </svg>
  );
}

/* ---------------- chart: channel treemap ---------------- */
function ChannelTreemap({ rows, showTip, hideTip }) {
  if (!rows.length) return <div style={{ padding: 18, fontSize: 12.5, color: "var(--muted)", textAlign: "center" }}>Sin datos</div>;
  const treeColors = ["#00ad55", "#06477d", "#66c58c", "#6B5BD2", "#E89B2E"];
  let cursor = 0;
  const blocks = rows.map((row, index) => {
    const width = Math.max(34, Number(row.value) / 100 * 1200);
    const block = { x: cursor, width, row, index };
    cursor += width;
    return block;
  });
  return (
    <svg viewBox="0 0 1200 240" style={{ width: "100%", height: "auto", display: "block" }}>
      {blocks.map(({ x, width, row, index }) => {
        const label = `${row.label}: ${rpFmt(row.value, 1)}% · Volumen ${rpUsd(row.amount)}`;
        return (
          <g key={index}>
            <rect x={x} y="0" width={Math.max(0, width - 5)} height="240" rx={index === 0 || index === rows.length - 1 ? 9 : 0} fill={treeColors[index % treeColors.length]} {...rpMark(showTip, hideTip, label)} />
            {width > 70 && (
              <>
                <text x={x + 15} y="202" textAnchor="start" fontSize="22" fontWeight="800" fill="#fff">{rpFmt(row.value, 1)}%</text>
                <text x={x + 15} y="221" textAnchor="start" fontSize="11" fill="#fff">{row.label}</text>
              </>
            )}
          </g>
        );
      })}
    </svg>
  );
}

/* ---------------- chart: top 10 clients (horizontal bars) ---------------- */
function TopClientsBars({ rows, showTip, hideTip }) {
  if (!rows.length) return <div style={{ padding: 18, fontSize: 12.5, color: "var(--muted)", textAlign: "center" }}>Sin datos</div>;
  const max = Math.max(...rows.map(row => Number(row.value || 0)), 1);
  const start = 520, maxWidth = 430;
  const items = rows.slice(0, 10);
  return (
    <svg viewBox="0 0 1200 340" style={{ width: "100%", height: "auto", display: "block" }}>
      <line x1={start - 10} x2={start - 10} y1="5" y2="329" stroke="var(--line)" />
      {items.map((row, index) => {
        const y = 15 + index * 31;
        const width = Number(row.value || 0) / max * maxWidth;
        const label = `${row.label}: ${rpThousands(row.value)} mil USD`;
        return (
          <g key={index}>
            <text x={start - 22} y={y + 15} textAnchor="end" fontSize="10.5" fill="var(--ink-2)">{row.label}</text>
            <rect x={start} y={y} width={width} height="21" fill="var(--green)" {...rpMark(showTip, hideTip, label)} />
            <text x={start + Math.max(28, width / 2)} y={y + 15} textAnchor="middle" fontSize="10" fontWeight="700" fill="#08283d">{rpThousands(row.value)}</text>
          </g>
        );
      })}
    </svg>
  );
}

/* ---------------- chart: top 3 por ejecutivo (stacked bars) ---------------- */
function Top3StackedChart({ rows, showTip, hideTip }) {
  if (!rows.length) return <div style={{ padding: 18, fontSize: 12.5, color: "var(--muted)", textAlign: "center" }}>Sin datos</div>;
  const items = rows.slice(0, 10);
  const top = 35, bottom = 310, plotHeight = bottom - top;
  const width = Math.min(58, 500 / items.length);
  const step = 590 / items.length;
  return (
    <svg viewBox="0 0 720 390" style={{ width: "100%", height: "auto", display: "block" }}>
      <line x1="55" x2="680" y1={bottom} y2={bottom} stroke="var(--line)" />
      {items.map((row, index) => {
        const x = 65 + index * step + (step - width) / 2;
        const top3Height = Number(row.top3 || 0) / 100 * plotHeight;
        const othersHeight = plotHeight - top3Height;
        const othersLabel = `${row.label} · Otros: ${rpFmt(row.others, 1)}%`;
        const top3Label = `${row.label} · Top 3: ${rpFmt(row.top3, 1)}% · ${row.clients}`;
        const shortName = String(row.label).split(" ").slice(0, 2).join(" ");
        return (
          <g key={index}>
            <rect x={x} y={top} width={width} height={othersHeight} fill="var(--blue-700)" {...rpMark(showTip, hideTip, othersLabel)} />
            <rect x={x} y={top + othersHeight} width={width} height={top3Height} fill="var(--green)" {...rpMark(showTip, hideTip, top3Label)} />
            <text x={x + width / 2} y={top + othersHeight / 2 + 3} textAnchor="middle" fontSize="10" fontWeight="700" fill="#fff">{rpFmt(row.others, 0)}%</text>
            <text x={x + width / 2} y={top + othersHeight + top3Height / 2 + 3} textAnchor="middle" fontSize="10" fontWeight="700" fill="#fff">{rpFmt(row.top3, 0)}%</text>
            <text x={x + width / 2} y="330" textAnchor="middle" fontSize="9" fill="var(--muted-2)">{shortName}</text>
          </g>
        );
      })}
      <rect x="290" y="365" width="10" height="10" fill="var(--green)" />
      <text x="307" y="374" textAnchor="start" fontSize="9" fill="var(--muted-2)">Top 3</text>
      <rect x="365" y="365" width="16" height="4" rx="2" fill="var(--blue-700)" />
      <text x="389" y="374" textAnchor="start" fontSize="9" fill="var(--muted-2)">Otros</text>
    </svg>
  );
}

/* ---------------- Banca Empresa: avance por grupo (horizontal progress bars) ---------------- */
function GroupProgressBars({ rows, showTip, hideTip }) {
  if (!rows.length) return <div style={{ padding: 18, fontSize: 12.5, color: "var(--muted)", textAlign: "center" }}>Sin datos</div>;
  const max = Math.max(...rows.map(r => Number(r.calculated_progress || 0)), 100);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {rows.map((row, index) => {
        const value = Number(row.calculated_progress || 0);
        const label = `${row.group}: ${rpFmt(value, 1)}%`;
        return (
          <div key={index} style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span style={{ width: 160, fontSize: 12.5, color: "var(--ink-2)", flexShrink: 0 }} title={row.group}>{row.group}</span>
            <div style={{ flex: 1, height: 10, borderRadius: 99, background: "var(--surface-3)", overflow: "hidden" }} {...rpMark(showTip, hideTip, label)}>
              <div style={{ width: `${Math.max(1, value / max * 100)}%`, height: "100%", background: RP_COLORS[index % RP_COLORS.length] }} />
            </div>
            <span className="mono" style={{ width: 56, textAlign: "right", fontSize: 12, fontWeight: 700 }}>{rpFmt(value, 1)}%</span>
          </div>
        );
      })}
    </div>
  );
}

/* ---------------- PNG / SVG / CSV download menu ---------------- */
function rpCsvCell(value) {
  const text = value == null ? "" : String(value);
  return `"${text.replace(/"/g, '""')}"`;
}
function rpDownloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url; link.download = filename;
  document.body.appendChild(link); link.click(); link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function rpDownloadCsv(spec) {
  const lines = [spec.columns.map(c => rpCsvCell(c.label)).join(",")];
  spec.rows.forEach(row => lines.push(spec.columns.map(c => rpCsvCell(row[c.key])).join(",")));
  rpDownloadBlob(new Blob(["﻿", lines.join("\r\n")], { type: "text/csv;charset=utf-8" }), `${spec.filename}.csv`);
}
function rpSerializeSvg(node) {
  if (!node) throw new Error("El gráfico no está disponible para exportar.");
  const clone = node.cloneNode(true);
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  clone.setAttribute("width", "1440");
  clone.setAttribute("height", "700");
  const style = document.createElementNS("http://www.w3.org/2000/svg", "style");
  style.textContent = "text{font-family:'Schibsted Grotesk',Arial,sans-serif}";
  clone.insertBefore(style, clone.firstChild);
  return new XMLSerializer().serializeToString(clone);
}
function rpDownloadSvg(node, filename) {
  rpDownloadBlob(new Blob([rpSerializeSvg(node)], { type: "image/svg+xml;charset=utf-8" }), `${filename}.svg`);
}
function rpDownloadPng(node, filename) {
  const markup = rpSerializeSvg(node);
  const sourceUrl = URL.createObjectURL(new Blob([markup], { type: "image/svg+xml;charset=utf-8" }));
  const image = new Image();
  image.onload = () => {
    const canvas = document.createElement("canvas");
    canvas.width = 2400; canvas.height = 1200;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(blob => { if (blob) rpDownloadBlob(blob, `${filename}.png`); URL.revokeObjectURL(sourceUrl); }, "image/png");
  };
  image.src = sourceUrl;
}
function ChartDownloadMenu({ hostRef, filename, columns, rows }) {
  const [open, setOpen] = useStateRp(false);
  useEffectRp(() => {
    if (!open) return;
    const close = () => setOpen(false);
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, [open]);
  const run = action => {
    const svg = hostRef.current?.querySelector("svg");
    if (action === "csv") rpDownloadCsv({ filename, columns, rows });
    if (action === "svg") rpDownloadSvg(svg, filename);
    if (action === "png") rpDownloadPng(svg, filename);
    setOpen(false);
  };
  return (
    <span style={{ position: "relative" }} onClick={e => e.stopPropagation()}>
      <button type="button" onClick={() => setOpen(v => !v)} aria-haspopup="menu" aria-expanded={open}
        className="pill" style={{ background: "var(--surface-2)", color: "var(--ink-2)", border: "1px solid var(--line)", cursor: "pointer" }}>
        Descargar <Icon name="chevronD" size={12} strokeWidth={2} />
      </button>
      {open && (
        <div role="menu" style={{ position: "absolute", right: 0, top: "calc(100% + 6px)", background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 10, boxShadow: "var(--sh-2)", zIndex: 20, minWidth: 168, overflow: "hidden" }}>
          {[["Descargar PNG", "png"], ["Descargar SVG", "svg"], ["Descargar datos CSV", "csv"]].map(([label, action]) => (
            <button key={action} type="button" role="menuitem" onClick={() => run(action)}
              style={{ display: "block", width: "100%", textAlign: "left", padding: "9px 14px", fontSize: 12.5, fontWeight: 600, color: "var(--ink-2)", background: "none", border: "none", cursor: "pointer" }}
              onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"} onMouseLeave={e => e.currentTarget.style.background = "none"}>
              {label}
            </button>
          ))}
        </div>
      )}
    </span>
  );
}

/* ---------------- chart card shell (title + delta + download menu) ---------------- */
function ChartCard({ title, subtitle, delta, full, downloadSpec, children }) {
  const hostRef = useRefRp(null);
  return (
    <article className="card" style={{ padding: 18, gridColumn: full ? "1 / -1" : undefined }}>
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 10, marginBottom: 12 }}>
        <div>
          <h3 style={{ margin: 0, fontSize: 15, fontWeight: 700 }}>{title}</h3>
          {subtitle && <p style={{ margin: "3px 0 0", fontSize: 12, color: "var(--muted)" }}>{subtitle}</p>}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          {delta && (
            <span className="pill" style={{
              background: delta.direction === "up" ? "var(--green-soft)" : delta.direction === "down" ? "var(--reject-soft)" : "var(--surface-2)",
              color: delta.direction === "up" ? "var(--green-700)" : delta.direction === "down" ? "var(--reject)" : "var(--muted)",
            }}>{delta.label}</span>
          )}
          {downloadSpec && <ChartDownloadMenu hostRef={hostRef} {...downloadSpec} />}
        </div>
      </div>
      <div ref={hostRef}>{children}</div>
    </article>
  );
}

/* ---------------- KPI row (reuses ui.jsx's Stat) ---------------- */
function ReportKpis({ items }) {
  return (
    <div className="card" style={{ display: "grid", gridTemplateColumns: `repeat(${items.length},1fr)`, gap: 18, padding: "20px 24px" }}>
      {items.map((item, i) => <Stat key={i} label={item.label} value={item.value} sub={item.sub} />)}
    </div>
  );
}

/* ---------------- generic table ---------------- */
function ReportTable({ columns, rows }) {
  if (!rows.length) return <div style={{ padding: "20px", textAlign: "center", fontSize: 12.5, color: "var(--muted)" }}>Sin datos</div>;
  return (
    <div style={{ overflowX: "auto" }}>
      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
        <thead>
          <tr>{columns.map(c => <th key={c.key} style={{ textAlign: "left", padding: "8px 12px", borderBottom: "1px solid var(--line)", color: "var(--muted)", fontWeight: 700, fontSize: 11, textTransform: "uppercase", letterSpacing: ".04em" }}>{c.label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {columns.map(c => {
                const value = row[c.key];
                const rendered = c.format ? c.format(value) : (value ?? "—");
                const tone = c.tone ? c.tone(value) : null;
                return (
                  <td key={c.key} style={{
                    padding: "8px 12px", borderBottom: "1px solid var(--line-2)",
                    color: tone === "positive" ? "var(--green-700)" : tone === "negative" ? "var(--reject)" : "var(--ink-2)",
                    fontWeight: tone ? 700 : 500,
                  }}>{rendered}</td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/* ---------------- main view ---------------- */
function ReportsView({ navigate }) {
  const [context, setContext] = useStateRp(null);
  const [contextLoading, setContextLoading] = useStateRp(true);
  const [bank, setBank] = useStateRp("banca_negocio_mensual");
  const [bankLocked, setBankLocked] = useStateRp(false);
  const [bankSource, setBankSource] = useStateRp("");
  const [targetsFile, setTargetsFile] = useStateRp(null);
  const [cutoff, setCutoff] = useStateRp(() => new Date().toISOString().slice(0, 10));
  const [dragOver, setDragOver] = useStateRp(false);
  const [loading, setLoading] = useStateRp(false);
  const [error, setError] = useStateRp("");
  const [payload, setPayload] = useStateRp(null);
  const [executive, setExecutive] = useStateRp("");
  const [tip, showTip, hideTip] = useChartTip();
  const fileRef = useRefRp(null);

  useEffectRp(() => {
    const detected = rpNormalizeBank(window.KYO?.user?.team || window.KYO?.user?.desk);
    if (detected) { setBank(detected); setBankLocked(true); setBankSource("tu perfil de Human Edge"); }
  }, []);

  useEffectRp(() => {
    const cartera = window.KYO.currentTraderName ? window.KYO.currentTraderName() : "";
    fetch(`/api/reports/context?cartera=${encodeURIComponent(cartera)}`)
      .then(r => r.json())
      .then(data => setContext(data))
      .catch(() => setContext({ ready: false }))
      .finally(() => setContextLoading(false));
  }, []);

  const generate = overrideExecutive => {
    if (!targetsFile) { setError("Selecciona el archivo de metas/resultados."); return; }
    setLoading(true); setError("");
    const form = new FormData();
    form.set("targets_file", targetsFile);
    form.set("cutoff", cutoff || "");
    form.set("target_schema", bank);
    form.set("cartera", window.KYO.currentTraderName ? window.KYO.currentTraderName() : "");
    form.set("executive", overrideExecutive !== undefined ? overrideExecutive : (window.KYO.currentEjecutivoName ? window.KYO.currentEjecutivoName() : ""));
    fetch("/api/reports/analyze", { method: "POST", body: form })
      .then(async r => { const data = await r.json(); if (!r.ok) throw new Error(data.detail || "No se pudo generar el reporte"); return data; })
      .then(data => { setPayload(data); setExecutive(data.dashboard.filters.selected_executive || ""); })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false));
  };

  const onSubmit = e => { e.preventDefault(); generate(); };
  const onExecutiveChange = value => { setExecutive(value); generate(value); };

  if (contextLoading) {
    return <div className="fade-up" style={{ maxWidth: 1180, margin: "0 auto", padding: "60px 0", textAlign: "center", color: "var(--muted)" }}>Cargando…</div>;
  }

  if (!context?.ready) {
    return (
      <div className="fade-up" style={{ maxWidth: 640, margin: "80px auto", textAlign: "center" }}>
        <div style={{ width: 56, height: 56, borderRadius: 16, background: "var(--surface-3)", display: "grid", placeItems: "center", margin: "0 auto 16px" }}>
          <Icon name="compare" size={24} strokeWidth={1.7} style={{ color: "var(--muted)" }} />
        </div>
        <h2 style={{ margin: "0 0 8px", fontSize: 19, fontWeight: 800 }}>Carga primero el detalle de operaciones</h2>
        <p style={{ margin: "0 0 20px", fontSize: 13.5, color: "var(--muted)" }}>Reportes FX cruza tus operaciones activas con el archivo oficial de metas. Sube el detalle en Fuentes de datos para continuar.</p>
        <button onClick={() => navigate("data")} className="pill" style={{ background: "var(--green)", color: "#fff", padding: "10px 18px", fontSize: 13.5, fontWeight: 700, cursor: "pointer", border: "none" }}>Ir a Fuentes de datos</button>
      </div>
    );
  }

  const corporate = bank === "corporativa_grupos";
  const dashboard = payload?.dashboard;
  const years = dashboard?.period?.years || [];

  return (
    <div className="fade-up" style={{ maxWidth: 1180, margin: "0 auto" }}>
      <ChartTooltip tip={tip} />
      <div style={{ marginBottom: 22 }}>
        <div className="eyebrow">Control comercial</div>
        <h1 style={{ margin: "6px 0 4px", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em" }}>Reporte de avances FX</h1>
        <p style={{ margin: 0, fontSize: 14.5, color: "var(--muted)" }}>Cruza las cifras oficiales de metas con tus operaciones activas para explicar ROF, volumen y comportamiento comercial.</p>
      </div>

      <div className="card" style={{ padding: 20, marginBottom: 20, display: "flex", alignItems: "center", justifyContent: "space-between", gap: 14, flexWrap: "wrap" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <Icon name="database" size={18} strokeWidth={1.8} style={{ color: "var(--green-700)" }} />
          <div>
            <div style={{ fontSize: 13.5, fontWeight: 700 }}>{context.filename || "Operaciones activas"}</div>
            <div style={{ fontSize: 12, color: "var(--muted)" }}>{(context.rows || 0).toLocaleString()} filas · fuente de solo lectura</div>
          </div>
        </div>
        <span className="pill" style={{ background: "var(--green-soft)", color: "var(--green-700)" }}>Datos ya cargados en HE</span>
      </div>

      <form onSubmit={onSubmit} className="card" style={{ padding: 20, marginBottom: 20 }}>
        <fieldset style={{ border: "none", padding: 0, margin: "0 0 16px" }} disabled={bankLocked}>
          <legend className="eyebrow" style={{ marginBottom: 8 }}>Banca de origen</legend>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            {[
              ["banca_negocio_mensual", "Banca Negocio", "CSV mensual por ejecutivo · AÑO, Mes, Meta, ROF, Monto USD"],
              ["corporativa_grupos", "Banca Empresa", "Excel acumulado por grupo · Level1, Level2, Meta, ROF, Avance"],
            ].map(([value, label, hint]) => (
              <label key={value} style={{
                flex: "1 1 220px", display: "block", padding: "12px 14px", borderRadius: 12, cursor: bankLocked ? "default" : "pointer",
                border: bank === value ? "2px solid var(--green)" : "1px solid var(--line)",
                background: bank === value ? "var(--green-tint)" : "var(--surface)",
              }}>
                <input type="radio" name="bank" value={value} checked={bank === value} onChange={() => setBank(value)} style={{ display: "none" }} />
                <div style={{ fontSize: 13.5, fontWeight: 700 }}>{label}</div>
                <div style={{ fontSize: 11.5, color: "var(--muted)", marginTop: 2 }}>{hint}</div>
              </label>
            ))}
          </div>
          {bankLocked && <p style={{ fontSize: 12, color: "var(--muted)", margin: "8px 0 0" }}>Selección automática desde {bankSource}: {rpBankLabel(bank)}.</p>}
        </fieldset>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 220px", gap: 16, alignItems: "start" }}>
          <div className="card" style={{ padding: 0, overflow: "hidden" }}
            onDragOver={e => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={e => { e.preventDefault(); setDragOver(false); const f = e.dataTransfer.files?.[0]; if (f) setTargetsFile(f); }}>
            <div style={{
              padding: "28px 20px", textAlign: "center", cursor: "pointer",
              background: dragOver ? "var(--green-tint)" : "var(--surface-2)",
              border: dragOver ? "2px dashed var(--green)" : "2px dashed var(--line)",
              borderRadius: 14, margin: 10,
            }} onClick={() => fileRef.current?.click()}>
              <input ref={fileRef} type="file" accept={corporate ? ".xlsx,.xlsm,.xls" : ".csv"} style={{ display: "none" }}
                onChange={e => setTargetsFile(e.target.files?.[0] || null)} />
              <Icon name="upload" size={22} strokeWidth={1.7} style={{ color: dragOver ? "var(--green-700)" : "var(--muted)", marginBottom: 8 }} />
              <div style={{ fontSize: 13.5, fontWeight: 700, marginBottom: 4 }}>
                {targetsFile ? targetsFile.name : (dragOver ? "Suelta el archivo aquí" : "Metas y resultados: arrastra o haz clic")}
              </div>
              <div style={{ fontSize: 11.5, color: "var(--muted)" }}>
                {corporate ? "Excel: Level1, Level2, Meta, ROF, Avance" : "CSV: AÑO, Mes, Meta, ROF, Monto USD, Avance, nombres"}
              </div>
            </div>
          </div>
          <div>
            <label style={{ display: "block", fontSize: 11.5, fontWeight: 700, color: "var(--muted)", marginBottom: 6 }}>Fecha de corte</label>
            <input type="date" value={cutoff} onChange={e => setCutoff(e.target.value)} style={{ width: "100%", height: 38, padding: "0 12px", borderRadius: 10, border: "1px solid var(--line)", fontSize: 13 }} />
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginTop: 16 }}>
          <span style={{ fontSize: 12.5, color: error ? "var(--reject)" : "var(--muted)" }}>{error || "Listo para procesar. El archivo no se guarda."}</span>
          <button type="submit" disabled={loading || !targetsFile} className="pill" style={{
            background: loading || !targetsFile ? "var(--muted-2)" : "var(--green)", color: "#fff", padding: "10px 20px", fontSize: 13.5, fontWeight: 700,
            cursor: loading || !targetsFile ? "default" : "pointer", border: "none",
          }}>{loading ? "Procesando…" : "Generar reporte"}</button>
        </div>
      </form>

      {dashboard && (
        <div>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14, flexWrap: "wrap", gap: 10 }}>
            <div>
              <div className="eyebrow">Resultados</div>
              <p style={{ margin: "4px 0 0", fontSize: 13, color: "var(--muted)" }}>{dashboard.period.current} vs. {dashboard.period.previous} · corte {dashboard.period.cutoff}</p>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              {dashboard.filters.executives.length > 0 && (
                <select value={executive} onChange={e => onExecutiveChange(e.target.value)} style={{ height: 36, padding: "0 10px", borderRadius: 9, border: "1px solid var(--line)", fontSize: 12.5 }}>
                  <option value="">Todos los ejecutivos</option>
                  {dashboard.filters.executives.map(name => <option key={name} value={name}>{name}</option>)}
                </select>
              )}
              <a href={`/api/reports/export/${payload.token}`} className="pill" style={{ background: "var(--surface-2)", border: "1px solid var(--line)", color: "var(--ink-2)", fontWeight: 700 }}>Descargar Excel</a>
            </div>
          </div>

          {(payload.warnings?.length > 0 || payload.matching?.unmatched_targets?.length > 0) && (
            <div className="card" style={{ padding: 14, marginBottom: 16, background: "var(--gold-soft)", border: "1px solid var(--gold)" }}>
              {[...(payload.warnings || []), ...(payload.matching.unmatched_targets.length ? [`Sin match en detalle: ${payload.matching.unmatched_targets.join(", ")}`] : [])].map((w, i) => (
                <div key={i} style={{ fontSize: 12.5, color: "var(--ink-2)" }}>{w}</div>
              ))}
            </div>
          )}

          <ReportKpis items={[
            { label: "ROF acumulado", value: rpUsd(dashboard.summary.current_rof), sub: corporate ? "Excel Banca Empresa por grupos" : "cifra oficial CSV" },
            { label: "Volumen acumulado", value: rpUsd(dashboard.summary.current_volume), sub: corporate ? "detalle de operaciones" : "cifra oficial CSV" },
            { label: "Spread promedio", value: rpFmt(dashboard.summary.current_spread, 1), sub: "detalle de operaciones" },
            { label: "Clientes únicos", value: rpFmt(dashboard.summary.current_clients, 0), sub: "detalle de operaciones" },
          ]} />

          {corporate && dashboard.group_progress.available && (
            <div style={{ marginTop: 20 }}>
              <div className="eyebrow" style={{ marginBottom: 4 }}>Banca Empresa</div>
              <h3 style={{ margin: "0 0 12px", fontSize: 17, fontWeight: 800 }}>Avance acumulado por grupo</h3>
              <ReportKpis items={[
                { label: "Meta acumulada", value: rpUsd(dashboard.group_progress.summary.target), sub: "fuente oficial Banca Empresa" },
                { label: "ROF acumulado", value: rpUsd(dashboard.group_progress.summary.official_rof), sub: "fuente oficial Banca Empresa" },
                { label: "Avance", value: dashboard.group_progress.summary.progress == null ? "—" : `${rpFmt(dashboard.group_progress.summary.progress, 1)}%`, sub: "ROF / Meta" },
              ]} />
              <div style={{ marginTop: 16 }}>
                <ChartCard title="Avance por grupo" subtitle="ROF acumulado como porcentaje de la meta oficial" full>
                  <GroupProgressBars rows={dashboard.group_progress.groups} showTip={showTip} hideTip={hideTip} />
                </ChartCard>
              </div>
              <div className="card" style={{ padding: 18, marginTop: 16 }}>
                <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Detalle oficial por ejecutivo</h3>
                <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>Las filas "Total" se separan para evitar doble conteo</p>
                <ReportTable columns={[
                  { key: "group", label: "Grupo" }, { key: "executive", label: "Ejecutivo" },
                  { key: "target", label: "Meta", format: rpUsd }, { key: "official_rof", label: "ROF", format: rpUsd },
                  { key: "calculated_progress", label: "Avance", format: v => v == null ? "—" : `${rpFmt(v, 1)}%` },
                  { key: "reported_progress", label: "Avance informado", format: v => v == null ? "—" : `${rpFmt(v, 1)}%` },
                ]} rows={dashboard.group_progress.executives} />
              </div>
              <div className="card" style={{ padding: 18, marginTop: 16 }}>
                <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Conciliación Excel Banca Empresa vs. operaciones</h3>
                <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>Compara el ROF acumulado oficial con el detalle al mismo corte</p>
                <ReportTable columns={[
                  { key: "group", label: "Grupo" }, { key: "executive", label: "Ejecutivo" },
                  { key: "official_rof", label: "ROF Excel", format: rpUsd }, { key: "detail_rof", label: "ROF detalle", format: rpUsd },
                  { key: "rof_difference", label: "Diferencia", format: rpUsd, tone: v => Math.abs(v || 0) <= 1 ? "positive" : "negative" },
                  { key: "detail_volume", label: "Volumen detalle", format: rpUsd }, { key: "operations", label: "Operaciones" },
                ]} rows={dashboard.tables.group_reconciliation} />
              </div>
            </div>
          )}

          <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: 16, marginTop: 20 }}>
            <ChartCard title="ROF mensual" subtitle={corporate ? "Comparativo mensual desde el detalle · miles" : "Comparativo mensual y meta oficial · miles"} delta={dashboard.charts.rof.variation}
              downloadSpec={{ filename: `rof_${dashboard.period.current}`, rows: dashboard.charts.rof.rows, columns: [{ label: "Mes", key: "label" }, { label: `ROF ${years[0]}`, key: `rof_${years[0]}` }, { label: `ROF ${years[1]}`, key: `rof_${years[1]}` }, { label: "Meta", key: "target" }] }}>
              <GroupedBarChart rows={dashboard.charts.rof.rows} years={years} field="rof" showTarget={!corporate} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Volumen mensual" subtitle={corporate ? "Comparativo mensual desde el detalle · miles" : "Comparativo mensual oficial · miles"} delta={dashboard.charts.volume.variation}
              downloadSpec={{ filename: `volumen_${dashboard.period.current}`, rows: dashboard.charts.volume.rows, columns: [{ label: "Mes", key: "label" }, { label: `Volumen ${years[0]}`, key: `volume_${years[0]}` }, { label: `Volumen ${years[1]}`, key: `volume_${years[1]}` }] }}>
              <GroupedBarChart rows={dashboard.charts.volume.rows} years={years} field="volume" showTarget={false} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Spread promedio" subtitle="Calculado desde el detalle" delta={dashboard.charts.spread.variation}
              downloadSpec={{ filename: `spread_${dashboard.period.current}`, rows: dashboard.charts.spread.rows, columns: [{ label: "Mes", key: "label" }, { label: String(years[0]), key: String(years[0]) }, { label: String(years[1]), key: String(years[1]) }] }}>
              <LineSeriesChart rows={dashboard.charts.spread.rows} years={years} digits={1} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Clientes únicos" subtitle="Calculado desde el detalle" delta={dashboard.charts.clients.variation}
              downloadSpec={{ filename: `clientes_${dashboard.period.current}`, rows: dashboard.charts.clients.rows, columns: [{ label: "Mes", key: "label" }, { label: String(years[0]), key: String(years[0]) }, { label: String(years[1]), key: String(years[1]) }] }}>
              <LineSeriesChart rows={dashboard.charts.clients.rows} years={years} digits={0} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Tipo de operación" subtitle="Participación por volumen"
              downloadSpec={{ filename: "tipo_operacion", rows: dashboard.charts.operation_types, columns: [{ label: "Tipo", key: "label" }, { label: "Participación", key: "value" }, { label: "Volumen", key: "amount" }] }}>
              <DonutChart rows={dashboard.charts.operation_types} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Producto" subtitle="Participación por volumen"
              downloadSpec={{ filename: "productos", rows: dashboard.charts.products, columns: [{ label: "Producto", key: "label" }, { label: "Participación", key: "value" }, { label: "Volumen", key: "amount" }] }}>
              <DonutChart rows={dashboard.charts.products} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Canales" subtitle="Distribución porcentual por canal" full
              downloadSpec={{ filename: "canales", rows: dashboard.charts.channels, columns: [{ label: "Canal", key: "label" }, { label: "Participación", key: "value" }, { label: "Volumen", key: "amount" }] }}>
              <ChannelTreemap rows={dashboard.charts.channels} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Top 10 clientes por volumen" subtitle="Aporte de Volumen USD en el periodo · miles" full
              downloadSpec={{ filename: "top_10_clientes_volumen", rows: dashboard.charts.top_clients_volume, columns: [{ label: "Cliente", key: "label" }, { label: "Volumen", key: "value" }] }}>
              <TopClientsBars rows={dashboard.charts.top_clients_volume} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Top 3 por ejecutivo" subtitle="Participación del ROF actual · Top 3 vs. Otros" full
              downloadSpec={{ filename: "top_3_por_ejecutivo", rows: dashboard.charts.top3_by_executive, columns: [{ label: "Ejecutivo", key: "label" }, { label: "Top 3 %", key: "top3" }, { label: "Otros %", key: "others" }, { label: "ROF Top 3", key: "top3_value" }, { label: "ROF total", key: "total_value" }, { label: "Clientes Top 3", key: "clients" }] }}>
              <Top3StackedChart rows={dashboard.charts.top3_by_executive} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
          </div>

          <div className="card" style={{ padding: 18, marginTop: 16 }}>
            <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Top 3 clientes por ejecutivo · {dashboard.period.current}</h3>
            <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>Participación del Top 3 frente a los demás clientes</p>
            <ReportTable columns={[
              { key: "label", label: "Ejecutivo" }, { key: "top3", label: "Top 3", format: v => `${rpFmt(v, 1)}%` },
              { key: "others", label: "Otros", format: v => `${rpFmt(v, 1)}%` }, { key: "top3_value", label: "ROF Top 3 (miles)", format: rpThousands },
              { key: "total_value", label: "ROF total (miles)", format: rpThousands }, { key: "clients", label: "Clientes Top 3" },
            ]} rows={dashboard.charts.top3_by_executive} />
          </div>

          {!corporate && (
            <div className="card" style={{ padding: 18, marginTop: 16 }}>
              <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Avance mensual y acumulado</h3>
              <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>El avance se recalcula como ROF oficial / Meta</p>
              <ReportTable columns={[
                { key: "label", label: "Mes" }, { key: "target", label: "Meta", format: rpThousands }, { key: "rof", label: "ROF", format: rpThousands },
                { key: "gap", label: "Gap", format: rpThousands, tone: v => v >= 0 ? "positive" : "negative" },
                { key: "progress", label: "Avance", format: v => v == null ? "—" : `${rpFmt(v, 1)}%` },
                { key: "target_cumulative", label: "Meta acum.", format: rpThousands }, { key: "rof_cumulative", label: "ROF acum.", format: rpThousands },
                { key: "gap_cumulative", label: "Gap acum.", format: rpThousands, tone: v => v >= 0 ? "positive" : "negative" },
                { key: "progress_cumulative", label: "Avance acum.", format: v => v == null ? "—" : `${rpFmt(v, 1)}%` },
              ]} rows={dashboard.tables.progress} />
            </div>
          )}

          <div className="card" style={{ padding: 18, marginTop: 16 }}>
            <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Tabla mensual</h3>
            <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>Base resumida para revisión y exportación</p>
            <ReportTable columns={[
              { key: "label", label: "Mes" },
              { key: `rof_${years[0]}`, label: `ROF ${years[0]}`, format: rpThousands }, { key: `rof_${years[1]}`, label: `ROF ${years[1]}`, format: rpThousands },
              { key: "target", label: "Meta", format: rpThousands },
              { key: `volume_${years[0]}`, label: `Vol. ${years[0]}`, format: rpThousands }, { key: `volume_${years[1]}`, label: `Vol. ${years[1]}`, format: rpThousands },
            ]} rows={dashboard.charts.rof.rows.map((row, index) => ({
              label: row.label,
              [`rof_${years[0]}`]: row[`rof_${years[0]}`], [`rof_${years[1]}`]: row[`rof_${years[1]}`], target: row.target,
              [`volume_${years[0]}`]: dashboard.charts.volume.rows[index]?.[`volume_${years[0]}`], [`volume_${years[1]}`]: dashboard.charts.volume.rows[index]?.[`volume_${years[1]}`],
            }))} />
          </div>

          {!corporate && (
            <div className="card" style={{ padding: 18, margin: "16px 0 40px" }}>
              <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Conciliación CSV vs. detalle</h3>
              <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>Las diferencias no reemplazan la cifra oficial; sirven para revisión</p>
              <ReportTable columns={[
                { key: "year", label: "Año" }, { key: "month", label: "Mes" }, { key: "executive", label: "Ejecutivo" },
                { key: "official_rof", label: "ROF CSV", format: v => rpFmt(v, 1) }, { key: "detail_rof", label: "ROF detalle", format: v => rpFmt(v, 1) },
                { key: "rof_difference", label: "Diferencia ROF", format: v => rpFmt(v, 1), tone: v => Math.abs(v || 0) < 0.01 ? "positive" : "negative" },
                { key: "official_volume", label: "Volumen CSV", format: v => rpFmt(v, 1) }, { key: "detail_volume", label: "Volumen detalle", format: v => rpFmt(v, 1) },
                { key: "volume_difference", label: "Diferencia vol.", format: v => rpFmt(v, 1), tone: v => Math.abs(v || 0) < 0.01 ? "positive" : "negative" },
                { key: "operations", label: "Operaciones" },
              ]} rows={dashboard.tables.reconciliation} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}

Object.assign(window, { ReportsView });
```

- [ ] **Step 2: Verify the file has no obvious JSX/syntax errors**

Run: `node -e "require('@babel/core')" 2>/dev/null || echo "no local babel — will verify via browser in Task 8"`
This repo transpiles JSX in-browser (no build step), so the authoritative check is loading it in
the app in Task 8's manual verification. This step is just a sanity check if a local Babel happens
to be available; it's fine if it isn't.

- [ ] **Step 3: Commit**

```bash
git add web/reports.jsx
git commit -m "web: add Reportes FX native view (reports.jsx)"
```

---

### Task 7: Wire the view into the shell

**Files:**
- Modify: `web/HE.html`
- Modify: `web/shell.jsx`

- [ ] **Step 1: Add the script tag in `web/HE.html`**

After `web/HE.html:46` (`<script type="text/babel" src="datasources.jsx?v=20260710-banca-negocio"></script>`):

```html
  <script type="text/babel" src="datasources.jsx?v=20260710-banca-negocio"></script>
  <script type="text/babel" src="reports.jsx"></script>
  <script type="text/babel" src="settings.jsx"></script>
```

- [ ] **Step 2: Add the `case` in `renderView`**

In `web/HE.html`, after the `"data"` case (`web/HE.html:696-697`):

```javascript
          case "data":
            return <DataSourcesView navigate={navigate} />;
          case "reports":
            return <ReportsView navigate={navigate} />;
          case "settings":
            return <SettingsView navigate={navigate} />;
```

- [ ] **Step 3: Add the nav item in `web/shell.jsx`**

In `web/shell.jsx`, the `sec` array (`web/shell.jsx:88-91`):

```javascript
  const sec = [
    { id: "data", icon: "database", label: "Datos" },
    { id: "reports", icon: "compare", label: "Reportes" },
    { id: "settings", icon: "settings", label: "Configuración", badge: pendingNeg > 0 ? pendingNeg : undefined },
  ];
```

- [ ] **Step 4: Commit**

```bash
git add web/HE.html web/shell.jsx
git commit -m "web: wire Reportes FX into HE's shell navigation"
```

---

### Task 8: Manual verification

**Files:** none (verification only)

This is the visual/functional check design-qa.md's blocked P1 finding called for, now performed
against the real HE shell.

- [ ] **Step 1: Start the app**

Run: `.venv/bin/python main.py`
Expected: server starts on the configured port (see console output), no import errors from
`kyo.reports.*`.

- [ ] **Step 2: Drive the empty state**

Open the app in a browser without having uploaded any operations file (fresh `HE_data/` or after
`app_state.reset()`). Click "Reportes" in the sidebar (secondary nav, next to "Datos").
Expected: the "Carga primero el detalle de operaciones" empty state renders, with a working
"Ir a Fuentes de datos" button that navigates to the Datos view.

- [ ] **Step 3: Upload a real operations file, then drive the full flow**

In Datos, upload a real Banca Negocio or Empresa/Corporativa operations file. Once processing
completes, go back to Reportes.
Expected: the read-only "operaciones activas" reference card shows the uploaded filename and row
count; the bank/schema selector is either auto-locked (if the trader profile has a team set) or
manually selectable; only one dropzone (targets/metas) is present — no operations upload field.

- [ ] **Step 4: Generate a Banca Negocio report**

Upload a monthly CSV (AÑO, Mes, Meta, ROF, Monto USD, Avance, nombres), set a cutoff date, click
"Generar reporte".
Expected: KPI cards populate; the ROF chart shows a continuous blue target line across all 12
months even where future months have no actual ROF yet; every chart responds to hover and
keyboard-focus with a tooltip; each chart's "Descargar" menu opens and offers PNG/SVG/CSV; the
executive filter dropdown re-submits and updates the dashboard; "Descargar Excel" downloads a
workbook that opens cleanly.

- [ ] **Step 5: Generate a Banca Empresa report**

Switch (or use a profile whose team is Banca Empresa) and upload a Level1/Level2 group-progress
Excel.
Expected: the "Avance acumulado por grupo" section renders with group KPIs, the group progress
bars, and both group tables; the monthly progress/reconciliation tables (Banca Negocio-only) are
hidden; the ROF chart does not show a target line (corporate mode has no monthly target series).

- [ ] **Step 6: Confirm cartera filtering**

If the loaded book has more than one `cartera`, switch the active cartera/ejecutivo via the
Sidebar's portfolio selector and regenerate the report.
Expected: the KPI figures change to reflect only the active cartera's operations, matching what
`getVisibleOperations()` shows elsewhere in HE for the same filter.

- [ ] **Step 7: Confirm no regressions in the rest of the app**

Click through Inicio, MarketPulse, Clientes, Calendario, Cotizaciones, Cotizador, Cuenta,
Configuración.
Expected: all existing views behave exactly as before — this task only added a new view and two
router registrations, nothing else was touched.
