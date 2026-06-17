# KYO — Web Runtime

This is the active KYO frontend served by `../web_server.py` on port **8502**.
It keeps the Interbank-green desktop style, wired to Python APIs for data upload,
pricing, MarketPulse, TradeSense, leads and the scenario chat.

> Arquitectura completa en `../CLAUDE.md`. Este README cubre solo el runtime web.

## Vistas

- **Inicio** (`home.jsx`) — dashboard: KPIs, resumen MarketPulse/TradeSense, bloque de accionables (leads unificados), seguimiento, top clientes y contexto de mercado
- **MarketPulse** (`marketpulse.jsx`) — noticias live + análisis IA + clientes sugeridos
- **Leads** (`leads.jsx`) — leads unificados (Market Pulse / TradeSense) + perfil por lead con timeline, notas y export
- **Clientes** (`client.jsx`) — roster + perfil conductual (editable, notas IA, zona de confort de spread) + Featured Hoy
- **Cotizador** (`simulator.jsx`) — deal-ticket → gauge de probabilidad, chip de decisión, spread en 3 tramos, revenue, contraoferta, riesgo de relación; reusa `ActivityHeatmap`/`AINotesSummary` de `client.jsx`
- **Cotizaciones** (`quotes.jsx`) — captura/seguimiento de cotizaciones con estados
- **Operaciones** (`operations.jsx`) — vista estilo Excel de transacciones ejecutadas (filtrable, paginada)
- **Escenarios IA** (`chat.jsx`) — copiloto de pricing en lenguaje natural sobre `/api/scenario-chat` (IA local si está, fallback a reglas)
- **Datos / Configuración / Cuenta** (`datasources.jsx` / `settings.jsx` / `account.jsx`) — fuentes de datos, ajustes, cuenta
- Shell (`shell.jsx`) con ticker FX en vivo, panel de mercado y selector de cartera + ejecutivo

Es una app React con React + Babel vendorizados bajo `vendor/` (sin paso de build:
los `.jsx` se transpilan en el navegador). El estado, el filtrado por cartera, los
cachés y los clientes `fetch` viven en `data.js`; la ruta de producción llama a
rutas internas como `/api/data/upload`, `/api/pricing/simulate`,
`/api/marketpulse/refresh`, `/api/tradesense/refresh`, `/api/leads/*` y
`/api/scenario-chat`.

## Cómo correrlo

Debe servirse por HTTP (Babel no transpila `.jsx` desde `file://`):

```bash
python ../web_server.py
# luego abre http://localhost:8502/KYO.html
```

En Windows: `../run.bat` (arranca `launcher.py` y abre el navegador). El diseño usa
Google Fonts (Schibsted Grotesk + JetBrains Mono), que cargan desde el navegador.

## Archivos

| File | What it is |
|------|-----------|
| `KYO.html` | entry point — carga scripts, router por hash, onboarding, pantalla de carga |
| `index.html` | redirect a `KYO.html` |
| `styles.css` | design tokens + base (paleta Interbank) |
| `data.js` | store + SDK del cliente: clientes demo, filtrado por cartera, estado de upload, clientes API |
| `market-data.js` | helpers de datos de mercado del lado cliente |
| `ui.jsx` | primitivos compartidos (Icon, DecisionChip, ProbGauge, ScoreBar, Sparkline, Avatar, Markdown, gráficos) |
| `shell.jsx` | Sidebar, Topbar, Ticker, selector de cartera + ejecutivo |
| `market.jsx` | panel de mercado |
| `home.jsx` / `marketpulse.jsx` / `leads.jsx` / `client.jsx` / `simulator.jsx` / `quotes.jsx` / `operations.jsx` / `chat.jsx` / `account.jsx` / `datasources.jsx` / `settings.jsx` | vistas |
| `tweaks-panel.jsx` | toggle flotante de acento/densidad (verde/azul, compacto/balanceado) |
| `vendor/` | React, ReactDOM, Babel (vendorizados para correr offline) |

## Orden de carga

`market-data.js` → `data.js` → React vendorizado → `tweaks-panel` → `ui` →
`shell` → `market` → vistas. Una vista solo puede usar componentes de otra si
carga **después** (p. ej. `client.jsx` antes que `simulator.jsx`). Para exponer un
componente nuevo: añadirlo a `Object.assign(window, {...})` y respetar este orden.
