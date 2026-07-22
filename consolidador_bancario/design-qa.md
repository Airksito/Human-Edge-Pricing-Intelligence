# Design QA — Consolidador Bancario

- Source visual truth: captura de referencia proporcionada por el usuario en la conversación (1272 × 750; pantalla “Fuentes de datos / Export Calendar Model”).
- Implementation: `http://127.0.0.1:8765/`.
- Implementation screenshot: no disponible; el navegador integrado `iab` no está expuesto en esta sesión.
- Intended comparison viewport: 1272 × 750.
- Intended state: pantalla inicial de carga, sin archivos seleccionados.

**Full-view comparison evidence**

- Blocked. Browser discovery returned an empty list, so the implementation could not be opened or captured in the required in-app browser.

**Focused region comparison evidence**

- Blocked for the same reason. The intended focused regions were the header/step navigation, upload card and right-hand “Cómo consolida” card.

**Findings**

- [P1] Required browser-rendered visual comparison is missing.
  - Location: complete initial screen at 1272 × 750.
  - Evidence: the source screenshot is present in the conversation, but there is no browser-rendered implementation screenshot.
  - Impact: fonts, spacing, layout rhythm, colors, icon rendering, copy wrapping and responsive behavior cannot be certified visually.
  - Fix: open the running app in the approved browser, capture the initial state at 1272 × 750, place it beside the source reference, correct any P0/P1/P2 differences, then repeat the comparison.

**Functional evidence completed**

- Five automated unit/integration tests pass.
- Health endpoint and HTML route respond successfully through FastAPI TestClient.
- Primary API journey tested: inspect two heterogeneous CSV files, consolidate them and open the returned Excel.
- Workbook verified with sheets `Consolidado` and `Resumen`.
- Browser drag-and-drop, selection controls, download click and browser console errors: not tested because browser rendering is unavailable.

**Required fidelity surfaces**

- Fonts and typography: implementation specifies Schibsted Grotesk and JetBrains Mono to match the source; browser-rendered fidelity remains blocked.
- Spacing and layout rhythm: implementation targets the 1110 px content frame and two-column source composition; visual confirmation remains blocked.
- Colors and visual tokens: source palette is represented in CSS tokens; rendered comparison remains blocked.
- Image quality and asset fidelity: the source contains no raster imagery; UI icons use the Material Symbols icon library. Browser rendering remains blocked.
- Copy and content: core app copy is implemented for the requested consolidation workflow; visual wrapping and truncation remain blocked.

**Comparison history**

- Iteration 1: source target identified; implementation built; API and workbook tests passed; browser capture blocked because no in-app browser is available.

**Implementation checklist**

- Enable or approve a browser surface for local visual verification.
- Capture the initial state at 1272 × 750.
- Exercise drag/drop, file removal, cartera/format selects and successful download.
- Check browser console errors.
- Compare source and implementation together and resolve any P0/P1/P2 findings.

**Follow-up polish**

- None assessed until browser-rendered evidence is available.

final result: blocked
