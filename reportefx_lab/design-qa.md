# Design QA — Reportes FX Lab

- Source visual truth: five dashboard screenshots supplied by the user in the conversation on 2026-07-13.
- Implementation: `http://127.0.0.1:8510/` from `reportefx_lab/web/`.
- Reference viewport: desktop, approximately 1497 × 836 per primary screenshot.
- Intended states:
  - Banca Negocio selected, full monthly CSV loaded and all result sections visible.
  - Banca Empresa selected, group-progress Excel loaded and group sections visible.
  - ROF chart showing the 2026 target line through December, even when future actuals are blank.
  - Interactive tooltip visible over a chart mark and one chart download menu open.
  - Banca Empresa selected with its Excel-specific input instructions.
- Implementation screenshot: unavailable because the in-app browser reported no available browser instances.

## Full-view comparison evidence

Blocked. The reference screenshots are available in the conversation, but a browser-rendered
implementation screenshot could not be captured. Source-code inspection and HTTP 200 responses
are not treated as visual comparison evidence.

## Focused region comparison evidence

Blocked for the same reason. The intended focused regions were:

- ROF / Volumen / Spread / Clientes cards and chart labels.
- Banca Negocio / Banca Empresa source selector and its file-input state.
- Target-line continuity from January through December while future actuals remain pending.
- Hover and keyboard-focus tooltips on SVG chart marks.
- Download menu open state.
- Channel treemap and Top 10 horizontal bars.
- Top 3 stacked chart and its detail table.
- Monthly progress and monthly summary tables.

## Findings

- [P1] Browser-rendered visual fidelity is unverified.
  - Location: complete generated-report state.
  - Evidence: the implementation could not be opened or captured in the required browser surface.
  - Impact: spacing, label collision, responsive behavior and export-menu positioning cannot be certified.
  - Fix: open the local URL in an available in-app browser, generate the sample report, capture the
    reference viewport, and compare it with the supplied screenshots.

## Structural checks completed

- The result layout contains the four monthly comparison cards, channel treemap, Top 10 clients,
  stacked Top 3 chart, Top 3 table, progress table and monthly summary table.
- Every primary chart is rendered as SVG and receives PNG, SVG and CSV download actions.
- Monthly bars, line points, donut segments, treemap blocks and ranking bars expose contextual
  tooltips on hover and keyboard focus.
- The existing full-workbook Excel export remains available.
- The local HTTP health, HTML, JavaScript and CSS assets return 200.
- The API accepts an explicit `banca_negocio_mensual` or `corporativa_grupos` schema and rejects
  a file loaded with the wrong mode using a layout-specific message.
- Eight engine tests pass for Banca Negocio and Banca Empresa, including the HE-facing
  `banca_empresa` schema alias.
- The complete example CSV preserves all 12 target rows: August has target `306966` and December
  has target `319124`; both keep `rof_2026` blank because no actual result was supplied.

## Comparison history

- Pass 1: blocked before visual comparison because no in-app browser instance was available.
- Pass 2: implementation and data checks completed after adding the explicit source modes,
  interactive marks and twelve-month target line; rendered comparison remains blocked.
- No P0/P1/P2 visual fixes can be certified without a rendered implementation capture.

## Follow-up polish

- Confirm chart-label density with portfolios containing more than ten executives.
- Confirm PNG text sharpness at 2× export scale.

final result: blocked
