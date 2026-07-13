# Reportes FX Lab → Human Edge native integration (v2)

- Date: 2026-07-13
- Status: approved, ready for implementation plan
- Supersedes: v1 of this same file (two-file upload, no `app_state.clean` reuse). Revised after
  discovering `docs/REPORTE_FX_INTEGRATION_PLAN.md` — a more detailed plan committed alongside
  `reportefx_lab` itself — which correctly identifies that operations shouldn't be re-uploaded when
  HE already has them loaded.
- Origin: `reportefx_lab/design-qa.md` flagged the standalone tool's visual QA as permanently
  blocked (no browser-capture surface available, reference screenshots live only in a past
  conversation). Rather than chase an unreproducible visual comparison for a tool that lives
  outside HE's design system, the fix is to stop maintaining a second visual language: fold
  Reportes FX Lab into Human Edge natively so it inherits HE's design tokens, layout, and nav.

## Scope: this is sub-project 1 of 2

`docs/REPORTE_FX_INTEGRATION_PLAN.md` bundles two independent initiatives: (1) making Reportes FX
a native HE page fed by already-loaded operations, and (2) fully retiring MarketPulse (nav slot,
home-dashboard panel, client-profile signals, simulator block, backend router, TradeSense
recalibration, leads cleanup) to hand its screen space to Reportes FX. Both are approved, but they
are sequenced:

- **This spec covers sub-project 1 only.** It is purely additive: a new secondary-nav page, reading
  data that already exists, touching no other feature. Nothing here modifies MarketPulse.
- **Sub-project 2 (MarketPulse retirement) is deferred** to its own brainstorm → spec → plan cycle,
  started only after sub-project 1 is implemented and verified working. It's a separate, riskier,
  partially-destructive change (deleting a live feature, recalibrating TradeSense's scoring with new
  tests, a leads-table migration) that shouldn't be coupled to getting Reportes FX working. When it
  ships, it will move Reportes FX from the secondary nav into MarketPulse's old main-nav slot and add
  the home-dashboard panel described in the old doc's §10 — neither of which sub-project 1 builds.

**Out of scope (both sub-projects):** deleting `reportefx_lab/` from disk. The user does that
manually once they've verified the new view works.

## Data flow change from v1

v1 had the new view re-implement the lab's two-file upload (operations + targets), matching the
standalone tool exactly. That's redundant: HE already parses and holds the trader's operations book
server-side after they upload it once via Datos (`kyo/shared/application/state.py`'s
`app_state.clean`, a cleaned `pd.DataFrame` populated by `kyo/operations/application/clean.py`).

**v2: Reportes FX reads `app_state.clean` directly. The user uploads only the targets/metas file.**

This only works in **uploaded data mode** — `app_state.clean` is `None` in demo mode (demo data is
synthetic and lives client-side only, per `kyo/shared/application/state.py`). The page must handle
that as an explicit empty state, not a crash.

## Backend: `kyo/reports/`

Domain/application/presentation layering, matching `kyo/pricing/`:

### `kyo/reports/domain/engine.py`

Ported from `reportefx_lab/reportefx/engine.py` with one structural change: the operations side no
longer parses raw file bytes (`normalize_operations`, `OPS_MAP`, the operations branch of
`_read_table` usage are dropped — nothing calls them once the lab's dual-upload UI is retired).
Everything downstream of the rename step is preserved verbatim by splitting the old
`normalize_operations` into:

```python
def finalize_operations(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """frame already has canonical columns: date, cu, client, product, currency,
    operation_type, channel, volume, rof, trader, portfolio, executive.
    This is normalize_operations()'s body (engine.py:159-190 today) unchanged, operating
    on a pre-renamed frame instead of _rename_best(raw, OPS_MAP)."""
```

`_mixed_dates` and `_number` are safe to run unconditionally even though `app_state.clean`'s
`fecha_laboral`/`volumen_usd`/`spread` are already typed by HE's own `clean.py` — `_mixed_dates`
round-trips cleanly through `astype(str)` on an already-datetime series, and `_number` already
branches on numeric vs. string input. No dtype-detection branching needed.

`analyze_files` (bytes-in, bytes-in) becomes:

```python
def analyze_operations(
    operations: pd.DataFrame,
    operations_label: str,
    targets_content: bytes,
    targets_filename: str,
    cutoff: str | None = None,
    executive: str | None = None,
    target_schema: str | None = None,
) -> AnalysisResult:
    """Same body as today's analyze_files, minus the normalize_operations(bytes, filename)
    call at the top (operations arrives already finalized). operations_label replaces
    operations_filename in payload["files"]["operations"]."""
```

`TARGET_MAP`, `GROUP_PROGRESS_MAP`, `normalize_targets`, `normalize_group_progress`,
`normalize_target_source`, `export_workbook`, `_read_table` (still needed for the targets file),
`_rename_best`, `_key`, `_name_key`, `_safe`, `_records`, `_distribution`, `_variation` are all
unchanged. This keeps the domain layer pure pandas/stdlib — satisfies
`tests/test_architecture.py::test_domain_does_not_depend_on_outer_layers` unchanged.

### `kyo/reports/application/service.py`

- `HE_OPS_MAP`: maps `app_state.clean`'s canonical columns (from
  `kyo/operations/domain/catalog.py::COLUMN_MAP`) to the engine's internal names:
  `fecha_laboral→date, cu→cu, nombre_cliente→client, producto→product, moneda→currency,
  tipo_ope→operation_type, canal→channel, volumen_usd→volume, spread→spread, rof→rof,
  trader→trader, cartera→portfolio, ejecutivo→executive`.
- `get_context(cartera: str = "") -> dict`: snapshots `app_state` under `app_state._lock` (same
  pattern `kyo/operations/application/orchestrator.py:86` already uses), returns
  `{"ready": bool, "filename": str | None, "rows": int, "latest_date": str | None}`. `ready=False`
  when `app_state.clean is None` — the frontend renders the "upload operations first" empty state
  in that case.
- `run_analysis(cartera, executive, cutoff, target_schema, targets_content, targets_filename) ->
  dict`: snapshots + copies `app_state.clean` under the lock (never mutates it), filters by
  `cartera` first if non-empty (same convention as
  `kyo/operations/presentation/api.py:221-222`: `df[df["cartera"].astype(str) == cartera]`), renames
  via `HE_OPS_MAP`, calls `finalize_operations`, then `analyze_operations`. Raises `ValueError` if
  `app_state.clean is None` ("Carga primero el detalle de operaciones en Fuentes de datos."). Owns
  the in-memory `SESSIONS: dict[str, AnalysisResult]` token store (ephemeral, no persistence —
  matches the tool's existing "not part of the app's durable data model" design; sub-project 2 can
  add persistence if the home-panel work ends up needing it).
- `get_export(token) -> bytes | None`: unchanged from v1.

### `kyo/reports/presentation/api.py`

- `GET /api/reports/context?cartera=` — returns `service.get_context(cartera)`. Called on page load
  so the view knows whether to show the upload form or the empty state, and to display the active
  operations filename/row count as a read-only reference line.
- `POST /api/reports/analyze` — multipart form: `targets_file`, `cutoff`, `executive`,
  `target_schema`, `cartera`. **No `operations_file` field** — this is the concrete difference from
  v1/the standalone lab. `ValueError` → `HTTPException(400, ...)`.
- `GET /api/reports/export/{token}` — unchanged from v1.

Registered in `kyo/bootstrap.py` alongside the existing 7 routers, same as v1.

No dependency-manifest changes (unchanged from v1's finding: no root requirements file, and
`pandas`/`openpyxl`/`python-calamine`/`fastapi` are already installed in `.venv`).

## Frontend: `web/reports.jsx`

Single-form flow (matches the lab's actual UX — schema selection and upload were always one form,
not separate steps; v1's spec had incorrectly split them into 3 steps):

1. **On mount:** fetch `/api/reports/context?cartera=<currentTraderName()>`. If `ready: false`,
   render an empty state ("Carga primero el detalle de operaciones en Fuentes de datos", linking to
   `navigate("data")`) and stop — no form, no misleading upload UI.
2. **Upload card** (when ready): read-only reference line showing the active operations file
   (`context.filename`, `context.rows` filas, `context.latest_date`) so it's clear which dataset is
   being analyzed. Below it: bank/schema selector (Banca Negocio / Banca Empresa), auto-preselected
   from `window.KYO.user.team` the same way `datasources.jsx`'s `TX_SCHEMA_OPTIONS` does; **one**
   dropzone (targets/metas file only) reusing `datasources.jsx`'s drag-over visual treatment; a
   cutoff-date input. "Generar reporte" posts to `/api/reports/analyze` with `cartera:
   currentTraderName()` and `executive: currentEjecutivoName()` auto-attached (both already exposed
   on `window.KYO` per `web/data.js`) — this is what makes the report respect the same
   cartera/ejecutivo filter every other HE view honors, not a manual field.
3. **Results section**, rendered from the response payload:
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
   - Executive filter dropdown (from `payload.dashboard.filters.executives`) that re-submits the
     analysis, matching the lab's existing behavior.

   Charts are **rewritten as React SVG components** using HE's actual design tokens (`.card`,
   `.pill`, `.eyebrow`, `var(--green)` / `var(--line)` / `var(--ink)` / `var(--surface-2)`) instead
   of the lab's own `report-dashboard.css`/`group.css`. This is the concrete fix for the QA doc's
   underlying visual-consistency concern. Interactive hover/focus tooltips on chart marks (ported to
   React state instead of the lab's single global tooltip DOM node) and the PNG/SVG/CSV per-chart
   download menu are preserved from `app.js`'s existing behavior.

**Wiring:**
- `web/HE.html`: add `<script type="text/babel" src="reports.jsx">` (after `datasources.jsx`,
  before `settings.jsx`), add `case "reports": return <ReportsView navigate={navigate} />;` to
  `renderView`.
- `web/shell.jsx`: add `{ id: "reports", icon: "compare", label: "Reportes" }` to the `sec` array
  (secondary nav, next to `data`/`settings`). `compare` is an existing, currently-unused
  Icon-registry glyph (two vertical comparison bars).

## Tests & fixtures

- `reportefx_lab/tests/test_engine.py` → `tests/test_reports_engine.py`. Tests that exercised
  `normalize_operations`/`analyze_files` with raw operations CSV bytes are rewritten to build a
  small `pd.DataFrame` with HE-canonical columns (`fecha_laboral`, `cu`, `nombre_cliente`, ...) and
  call `finalize_operations` / `analyze_operations` instead — same assertions, adapted entry point.
  Targets-file tests (`normalize_targets`, `normalize_group_progress`, `normalize_target_source`)
  are unchanged beyond the import path (`kyo.reports.domain.engine`).
- `reportefx_lab/sample/metas_fiorella.csv` → `tests/fixtures/reports/metas_fiorella.csv` (the
  operations sample file is no longer needed as a fixture — operations are built inline as
  DataFrames in tests, matching how `tests/test_banca_negocio_upload.py` already builds its fixture
  DataFrames inline rather than reading files).
- New: `tests/test_reports_api.py` — `fastapi.testclient.TestClient` round trip: seed `app_state`
  with a small `clean` DataFrame directly, `POST /api/reports/analyze` with a targets file, assert
  200 and a `token`, then `GET /api/reports/export/{token}` and assert the Excel content-type;
  separately assert `GET /api/reports/context` returns `ready: false` when `app_state.clean is
  None`, and that `analyze` without an active dataset returns 400.
- `tests/test_smoke.py`: add `/api/reports/context` and `/api/reports/analyze` to the expected
  registered-paths set.
- `tests/test_architecture.py` requires no changes.

## Manual verification (since no browser-screenshot tool is available this session either)

After implementation, run the app, upload a real operations file via Datos, then open Reportes from
the sidebar and manually drive: the empty state before any upload, the read-only operations
reference line after upload, schema auto-detect, the single targets-file upload (CSV monthly and
corporate Excel), chart tooltips, download-menu open state, target-line continuity across all 12
months, the executive filter re-submitting, cartera filtering matching what's shown elsewhere in
HE, and the Excel export. This is the same verification design-qa.md's blocked P1 finding called
for — now performed against the real HE shell instead of an isolated port-8510 instance.

## Non-goals (this sub-project)

- No changes to the reconciliation math itself — only the operations entry point changes shape
  (DataFrame instead of bytes); the calculation logic in `engine.py` is untouched.
- No deletion of `reportefx_lab/` (user-owned manual step).
- No MarketPulse changes of any kind (nav, home panel, client profile, simulator, backend,
  TradeSense) — all deferred to sub-project 2.
- No run persistence / `dataset_id` invalidation / background recompute — the report is computed
  on demand each time "Generar reporte" is clicked, against whatever `app_state.clean` holds at that
  moment. Sub-project 2 can revisit this if the home-dashboard panel it adds needs figures to
  survive a restart.
- No new shared/reusable dropzone component extraction — `reports.jsx` inlines its own dropzone
  matching `datasources.jsx`'s pattern, consistent with how the rest of the codebase duplicates
  small view-local UI rather than prematurely abstracting.
