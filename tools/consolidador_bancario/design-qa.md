# Design QA — Consolidador Bancario

- Source visual truth: captura de referencia proporcionada por el usuario en la conversación (1272 × 750; pantalla “Fuentes de datos / Export Calendar Model”).
- Implementation: `http://127.0.0.1:8765/`.
- Implementation screenshot: no disponible; Chrome está instalado, pero su lanzamiento automatizado fue bloqueado por permisos del entorno.
- Intended comparison viewport: 1272 × 750.
- Intended state: pantalla inicial de carga, sin archivos seleccionados.

**Full-view comparison evidence**

- Blocked. La app local respondió en `127.0.0.1:8765`, pero el entorno denegó el lanzamiento automatizado de Chrome (`spawn EPERM`).

**Focused region comparison evidence**

- Blocked for the same reason. The intended focused regions were the header/step navigation, upload card and right-hand “Cómo consolida” card.

**Findings**

- [P1] Required browser-rendered visual comparison is missing.
  - Location: complete initial screen at 1272 × 750.
  - Evidence: the source screenshot is present in the conversation, but there is no browser-rendered implementation screenshot.
  - Impact: fonts, spacing, layout rhythm, colors, icon rendering, copy wrapping and responsive behavior cannot be certified visually.
  - Fix: open the running app in the approved browser, capture the initial state at 1272 × 750, place it beside the source reference, correct any P0/P1/P2 differences, then repeat the comparison.

**Functional evidence completed**

- Siete pruebas automatizadas del tool pasan.
- Health endpoint and HTML route respond successfully through FastAPI TestClient.
- Primary API journey tested: inspect two heterogeneous CSV files, consolidate them and open the returned Excel.
- Workbook verified with sheets `Consolidado` and `Resumen`.
- Calendario verificado con un detalle (`.xlsx`) y con dos detalles independientes (`.zip` con dos Excel).
- Los Excel de Calendario conservan las 27 columnas esperadas y una única hoja `Calendario`.
- Browser drag-and-drop, selection controls, download click and browser console errors: not tested because browser rendering is unavailable.

**Required fidelity surfaces**

- Fonts and typography: implementation specifies Schibsted Grotesk and JetBrains Mono to match the source; browser-rendered fidelity remains blocked.
- Spacing and layout rhythm: implementation targets the 1110 px content frame and two-column source composition; visual confirmation remains blocked.
- Colors and visual tokens: source palette is represented in CSS tokens; rendered comparison remains blocked.
- Image quality and asset fidelity: the source contains no raster imagery; UI icons use the Material Symbols icon library. Browser rendering remains blocked.
- Copy and content: se implementaron módulos separados para Consolidación y Calendario, cada uno con su propia lista de archivos; visual wrapping and truncation remain blocked.

**Comparison history**

- Iteration 1: source target identified; implementation built; API and workbook tests passed; browser capture blocked.
- Iteration 2: módulo Calendario separado, procesamiento uno-a-uno y descarga ZIP múltiple verificados; Chrome automatizado bloqueado por permisos.

**Implementation checklist**

- Enable or approve a browser surface for local visual verification.
- Capture the initial state at 1272 × 750.
- Exercise drag/drop, file removal, cartera/format selects and successful download.
- Check browser console errors.
- Compare source and implementation together and resolve any P0/P1/P2 findings.

**Follow-up polish**

- None assessed until browser-rendered evidence is available.

final result: blocked
