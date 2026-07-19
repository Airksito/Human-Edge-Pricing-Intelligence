# Notebooks de documentación del backend de Human Edge

Serie de Jupyter notebooks que explican en profundidad cada componente mayor del backend
(`kyo/`): arquitectura, código, variables, fuentes de datos y uso, con celdas ejecutables
contra el código real del proyecto.

## Cómo usarlos

1. Abrir cualquier notebook con el kernel del entorno virtual del proyecto (`.venv`).
   En VS Code: seleccionar el intérprete `.venv/bin/python` como kernel.
2. Ejecutar las celdas en orden. La primera celda de cada notebook localiza la raíz del
   repo automáticamente — funciona sin configuración adicional.
3. Las demos usan `data/demo_operations.xlsx` (100 filas sintéticas); no tocan la base
   de datos real ni el estado de la app. Las celdas marcadas con ⚠️ hacen llamadas de red
   (APIs FX públicas) y fallan con gracia sin internet.

## Índice

| Notebook | Componente | Temas clave |
|---|---|---|
| [00](00_arquitectura_general.ipynb) | Arquitectura general | bootstrap, settings, `app_state`, SQLite con migraciones, flujo de datos completo, launcher |
| [01](01_operations_pipeline_datos.ipynb) | Operations | ingesta Excel/CSV, limpieza y esquemas, **feature engineering** (transacción + cliente), scores conductuales, payload |
| [02](02_pricing_cotizador.ipynb) | Pricing — el **Cotizador** | RandomForest benchmark de spread, probabilidad de aceptación por reglas, escenarios y recomendación |
| [03](03_forecasting_calendario.ipynb) | Forecasting — el **Calendario** | ensemble LogReg + GradientBoosting (sklearn, no XGBoost), 12 features causales, `cadence_due`, calendario vectorizado |
| [04](04_clients_actividad_leads.ipynb) | Clients | heatmap 12 meses, riesgo de churn por patrón propio, motor de leads con estados sugeridos |
| [05](05_market_fx_tradesense.ipynb) | Market | cascada de fuentes FX (Kambista/Twelve Data/CDN), volatilidad → prima de spread, TradeSense P1/P2/P3 |
| [06](06_quotes_ai.ipynb) | Quotes + AI | repositorio de cotizaciones, parser texto→campos (reglas + Ollama), contrato de IA local, retrain libro+capturadas |
| [07](07_reports_fx.ipynb) | Reports — Reporte FX | conciliación metas vs operaciones, cruce por ejecutivo, comparación interanual con corte equivalente |
| [08](08_volatilidad_quant.ipynb) | Volatilidad — modelo quant | vol realizada, EWMA RiskMetrics, GARCH(1,1), HAR-RV sobre Bloomberg intradía (BQuant 1-min), perfil horario, régimen → prima de spread |
| [bquant_export](bquant_export_usdpen.ipynb) | Export BQuant (⚠️ corre en Bloomberg, no acá) | loop de ventanas de 140 días hábiles → un CSV por ventana para el backfill histórico; se suben todos juntos en Fuentes de datos (ver [BQUANT_EXPORT_GUIDE](../BQUANT_EXPORT_GUIDE.md)) |

## Regenerar / mantener

Los notebooks son archivos `.ipynb` normales — editar directamente en Jupyter/VS Code.
Si el código del backend cambia (nombres de funciones, features, umbrales), actualizar el
notebook del dominio correspondiente para que la documentación no quede desfasada.
