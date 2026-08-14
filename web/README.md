# Human Edge — Web Runtime

This is the active Human Edge frontend served by the FastAPI app (`../main.py`, uvicorn)
on port **8502**. It keeps the Interbank-green desktop style, wired to Python APIs
for data upload, pricing, TradeSense, Reporte FX y el calendario predictivo.

> Arquitectura completa en `../CLAUDE.md`. Este README cubre solo el runtime web.

## Vistas

- **Inicio** (`home.jsx`) — dashboard: KPIs, clientes destacados, accesos rápidos, top clientes y contexto de mercado
- **Reporte FX** (`reports.jsx`) — análisis contra metas comerciales, historial local y exportación
- **Calendario** (`calendar.jsx`) — vista operativa Día/Semana/Mes: anticipa qué clientes operarán y cuándo (probabilidad por día, filtros con rangos, vistas guardadas, export Excel) + checklist de seguimiento por cliente y día (Contactado / Cotizado) con avance por día y KPI
- **Clientes** (`client.jsx`) — roster + perfil conductual (editable: nombre, sector, segmento y número de contacto; notas del equipo, zona de confort de spread) + pronóstico de operación por cliente
- **Cotizador** (`simulator.jsx`) — deal-ticket → gauge de probabilidad, chip de decisión, spread en 3 tramos, revenue, contraoferta, riesgo de relación; reusa `ActivityHeatmap` de `client.jsx`
- **Cotizaciones** (`quotes.jsx`) — captura/seguimiento de cotizaciones con estados
- **Operaciones** (`operations.jsx`) — vista estilo Excel de transacciones ejecutadas (filtrable, paginada)
- **Datos / Configuración / Cuenta** (`datasources.jsx` / `settings.jsx` / `account.jsx`) — fuentes de datos, ajustes, cuenta
- Shell (`shell.jsx`) con ticker FX en vivo, panel de mercado y selector de cartera + ejecutivo

Es una app React con React + Babel vendorizados bajo `vendor/` (sin paso de build:
los `.jsx` se transpilan en el navegador). El estado, el filtrado por cartera, los
cachés y los clientes `fetch` viven en `data.js`; la ruta de producción llama a
rutas internas como `/api/data/upload`, `/api/pricing/simulate`,
`/api/reports/*`, `/api/featured/*` y `/api/leads/note`.

## Cómo correrlo

Debe servirse por HTTP (Babel no transpila `.jsx` desde `file://`):

```bash
uvicorn main:app --port 8502
# luego abre http://localhost:8502/HE.html
```

En Windows: `../run.bat` (arranca uvicorn / `launcher.py` y abre el navegador). El diseño usa
Google Fonts (Schibsted Grotesk + JetBrains Mono), que cargan desde el navegador.

## Archivos

| File | What it is |
|------|-----------|
| `HE.html` | entry point — carga scripts, router por hash, onboarding, pantalla de carga |
| `KYO.html` | redirect de compatibilidad a `HE.html` |
| `index.html` | redirect a `HE.html` |
| `styles.css` | design tokens + base (paleta Interbank) |
| `data.js` | store + SDK del cliente: clientes demo, filtrado por cartera, estado de upload, clientes API |
| `market-data.js` | helpers de datos de mercado del lado cliente |
| `ui.jsx` | primitivos compartidos (Icon, DecisionChip, ProbGauge, ScoreBar, Sparkline, Avatar, Markdown, gráficos) |
| `shell.jsx` | Sidebar, Topbar, Ticker, selector de cartera + ejecutivo |
| `market.jsx` | panel de mercado |
| `home.jsx` / `reports.jsx` / `calendar.jsx` / `client.jsx` / `simulator.jsx` / `quotes.jsx` / `operations.jsx` / `account.jsx` / `datasources.jsx` / `settings.jsx` | vistas |
| `tweaks-panel.jsx` | toggle flotante de acento/densidad (verde/azul, compacto/balanceado) |
| `vendor/` | React, ReactDOM, Babel (vendorizados para correr offline) |

## Orden de carga

`market-data.js` → `data.js` → React vendorizado → `tweaks-panel` → `ui` →
`shell` → `market` → vistas. Una vista solo puede usar componentes de otra si
carga **después** (p. ej. `client.jsx` antes que `simulator.jsx`). Para exponer un
componente nuevo: añadirlo a `Object.assign(window, {...})` y respetar este orden.
