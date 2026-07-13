# Reportes FX Lab → Human Edge native integration

- Date: 2026-07-13
- Status: approved, ready for implementation plan
- Origin: `reportefx_lab/design-qa.md` flagged the standalone tool's visual QA as permanently
  blocked (no browser-capture surface available, reference screenshots live only in a past
  conversation). Rather than chase an unreproducible visual comparison for a tool that lives
  outside HE's design system, the fix is to stop maintaining a second visual language: fold
  Reportes FX Lab into Human Edge natively so it inherits HE's design tokens, layout, and nav —
  eliminating the class of drift the QA doc was trying to catch.

## Goal

Retire the standalone `reportefx_lab` FastAPI service (port 8510, bespoke vanilla-JS/SVG UI) and
reimplement it as a first-class Human Edge view: a `kyo/reports` bounded context on the main
server (port 8502) plus a `web/reports.jsx` React view sharing HE's shell, nav, and design system.

**Out of scope:** deleting `reportefx_lab/` from disk. The user will do that manually once they've
verified the new view works. This plan only *ports* — it never removes the source folder.

## Backend: `kyo/reports/`

Follows the same domain/application/presentation layering as `kyo/pricing/` (the closest existing
precedent for a bounded context with real business logic, not just CRUD):

- `kyo/reports/domain/engine.py` — ported near-verbatim from `reportefx_lab/reportefx/engine.py`.
  Already pure pandas/stdlib (no FastAPI import), so it satisfies
  `tests/test_architecture.py::test_domain_does_not_depend_on_outer_layers` unchanged. Keeps its
  public surface: `AnalysisResult`, `analyze_files`, `export_workbook`, `normalize_group_progress`,
  `normalize_target_source` (plus the private helpers they use).
- `kyo/reports/application/service.py` — thin orchestration: owns the in-memory `SESSIONS: dict[str,
  AnalysisResult]` token store (same ephemeral, no-persistence design as today — this is a
  file-in/file-out analysis tool, not part of the app's data model), wraps `analyze_files` /
  `export_workbook` with token generation/lookup.
- `kyo/reports/presentation/api.py` — `APIRouter` with:
  - `POST /api/reports/analyze` — multipart form (`operations_file`, `targets_file`, `cutoff`,
    `executive`, `target_schema`), mirrors the original handler's `ValueError` → `HTTPException(400,
    ...)` mapping. Returns `{**result.payload, "token": ...}`.
  - `GET /api/reports/export/{token}` — returns the Excel workbook
    (`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`), 404 if the token is
    unknown/expired.

  Routes move from bare `/api/analyze` + `/api/export/{token}` to `/api/reports/...` to avoid
  colliding with the 7 routers already mounted in `bootstrap.py`.
- Registered in `kyo/bootstrap.py`: `from kyo.reports.presentation import api as reports_api` +
  `app.include_router(reports_api.router)`, alongside the existing 7.

No dependency-manifest changes: the repo has no root `requirements.txt`/`pyproject.toml` (deps are
installed directly into `.venv`), and `pandas`, `openpyxl`, `python-calamine`, `fastapi` are already
installed there at versions that satisfy `reportefx_lab/requirements.txt`'s floors.

## Frontend: `web/reports.jsx`

New view module, structured like `datasources.jsx` (closest existing precedent — also a
file-upload → processed-result flow):

1. **Bank/schema step.** Banca Negocio / Banca Empresa selector. Auto-preselected from
   `window.KYO.user.team` the same way `datasources.jsx`'s `TX_SCHEMA_OPTIONS` infers Empresa vs
   Negocio; user can override. Maps to the engine's `target_schema` param
   (`banca_negocio_mensual` / `corporativa_grupos`, with the `banca_empresa` alias HE already
   expects).
2. **Upload step.** Two dropzones (operations file, targets file) reusing `datasources.jsx`'s
   drag-over visual treatment (`var(--green-tint)` background, dashed `var(--green)` border on
   drag), plus a cutoff-date input and an optional executive filter text input. "Generar reporte"
   submits to `/api/reports/analyze`.
3. **Results step.** Renders the dashboard payload:
   - KPI cards (ROF / Volumen / Spread / Clientes, current vs. prior year, progress %) styled as
     `.card` blocks matching HomeView's KPI grid.
   - Monthly grouped-bar chart (ROF/volume/spread/clients, current vs. prior year, optional target
     line spanning all 12 months even when future actuals are blank).
   - Donut charts for operation-type and product distribution.
   - Treemap for channel distribution.
   - Horizontal bar for top-10 clients.
   - Stacked bar + detail table for top-3-by-executive concentration.
   - Progress table, monthly summary table, reconciliation table (when non-empty), and — in
     corporate mode — group avance/detail tables.
   - Excel export button → `GET /api/reports/export/{token}`.

   Charts are **rewritten as React SVG components** using HE's actual design tokens (`.card`,
   `.pill`, `.eyebrow`, `var(--green)` / `var(--line)` / `var(--ink)` / `var(--surface-2)`) instead
   of the lab's own `report-dashboard.css`/`group.css`. This is the concrete fix for the QA doc's
   underlying concern: one visual language instead of two. Interactive hover/focus tooltips on
   chart marks and the PNG/SVG/CSV per-chart download menu are preserved from `app.js`'s existing
   behavior, ported into React event handlers.

**Wiring:**
- `web/HE.html`: add `<script type="text/babel" src="reports.jsx">` (after `datasources.jsx`,
  before `settings.jsx` — grouped with the other config-ish views), add `case "reports": return
  <ReportsView navigate={navigate} />;` to `renderView`.
- `web/shell.jsx`: add `{ id: "reports", icon: "compare", label: "Reportes" }` to the `sec` array
  (secondary nav, next to `data`/`settings` — confirmed placement, since this is a periodic
  analysis tool like Datos, not a daily-workflow view). `compare` is an existing Icon-registry
  glyph (two vertical comparison bars) not currently used elsewhere in the sidebar, and reads
  naturally for "official target vs. actual operations."

## Tests & fixtures

- `reportefx_lab/tests/test_engine.py` → `tests/test_reports_engine.py`. Import changes from
  `reportefx.engine import (...)` to `kyo.reports.domain.engine import (...)`; test bodies
  unchanged.
- `reportefx_lab/sample/metas_fiorella.csv` and `operaciones_fiorella.csv` → `tests/fixtures/reports/`.
  Update the one path reference in the ported test
  (`Path(__file__).parents[1] / "sample" / "metas_fiorella.csv"` →
  `Path(__file__).parent / "fixtures" / "reports" / "metas_fiorella.csv"`).
- New: a lightweight smoke test for `kyo/reports/presentation/api.py` (analyze → export round trip
  through the FastAPI test client), following `tests/test_smoke.py`'s existing pattern for other
  routers.
- `tests/test_architecture.py` requires no changes — the new context follows the existing
  domain/application/presentation contract.

## Manual verification (since no browser-screenshot tool is available this session either)

After implementation, run the app (`python main.py` / `run.bat`), open Reportes from the sidebar,
and manually drive: schema auto-detect on login, both upload flows (CSV monthly + corporate Excel),
chart tooltips, download-menu open state, target-line continuity across all 12 months, and the
Excel export. This is the same verification design-qa.md's blocked P1 finding called for — now
performed against the real HE shell instead of an isolated port-8510 instance.

## Non-goals

- No changes to the reconciliation math/logic in `engine.py` beyond the import path.
- No deletion of `reportefx_lab/` (user-owned manual step).
- No new shared/reusable dropzone component extraction — `reports.jsx` inlines its own dropzones
  matching `datasources.jsx`'s pattern, consistent with how the rest of the codebase duplicates
  small view-local UI rather than prematurely abstracting.
