# Guía: backfill intradía USD/PEN desde BQuant → Human Edge

Cómo traer **toda la historia disponible** de barras 1-min USD/PEN desde el terminal
Bloomberg y dejarla indexada en Human Edge para el modelo de volatilidad (HAR-RV).

## Qué necesitas

- Acceso a **BQuant** (el entorno Jupyter del terminal Bloomberg).
- Human Edge corriendo (dev con `run.bat` o el `HE.exe` empaquetado).
- El notebook [`docs/notebooks/bquant_export_usdpen.ipynb`](notebooks/bquant_export_usdpen.ipynb).

## Paso 1 — Correr el loop de export en BQuant

1. Sube `bquant_export_usdpen.ipynb` a tu entorno BQuant (o copia sus celdas a un
   notebook nuevo).
2. En la celda de configuración, deja `YEARS_BACK = 0.5` la **primera vez** — es una
   corrida de validación.
3. Ejecuta todas las celdas. El loop consulta ventanas de ~140 días hábiles hacia
   atrás y escribe un CSV por ventana en la carpeta `bquant_export/`:

   ```
   bquant_export/
   ├── bquant_usdpen_1min_2026-01-05_2026-07-17.csv
   ├── bquant_usdpen_1min_2025-06-23_2026-01-02.csv
   └── …
   ```

4. Revisa la celda de verificación: cada archivo debe tener **decenas de miles de
   barras** y precios entre 3 y 4 (rango USD/PEN). Si sale bien, sube `YEARS_BACK`
   (1, 2, 3…) y vuelve a correr.

### Si una ventana vieja vuelve vacía

Es normal: Bloomberg suele retener solo ~140–240 días hábiles de barras 1-min. El
loop salta esas ventanas y lo avisa. En ese caso el notebook sirve como **rutina
periódica**: córrelo cada 1–2 meses y la historia en Human Edge se acumula sola —
la base deduplica por timestamp, así que las ventanas que se solapan no duplican.

### Si BQL da error de sintaxis

La API de `bql` para intradía varía por versión/entitlement. Solo hay que ajustar la
línea de la request (está marcada con un comentario en la celda del loop); el formato
de salida no cambia. Mientras el CSV final tenga una columna de fecha-hora y una de
precio, el parser de Human Edge lo acepta (reconoce `datetime`/`DATE`+`TIME`,
`close`/`PX_LAST`/`value`, con o sin OHLC).

## Paso 2 — Descargar los CSV

Baja la carpeta `bquant_export/` completa del entorno BQuant a tu máquina
(BQuant permite descargar archivos desde el file browser del workspace).

## Paso 3 — Subir todo junto a Human Edge

1. Abre Human Edge → **Fuentes de datos** → pestaña **Intradía Bloomberg**.
2. Arrastra **todos los CSV a la vez** a la zona de carga (o haz clic y selecciónalos
   todos — el diálogo acepta selección múltiple). Límites: 50 archivos por envío,
   60 MB por archivo.
3. Se hace **un solo envío**: cada archivo se valida y queda registrado por separado
   en "Archivos cargados" (uno corrupto no frena a los demás), y todas las barras
   válidas se indexan en **una sola transacción** SQLite.
4. La card de estado se actualiza con la serie acumulada: barras totales, días y
   rango de fechas. El motor de volatilidad toma la historia extendida de inmediato
   (la caché se invalida sola).

## Qué gana el cotizador con más historia

| Historia intradía | Modelo de pronóstico | Calidad |
|---|---|---|
| < 10 días | (insuficiente — cae al CDN diario) | GARCH/EWMA sobre cierres |
| 10–29 días | EWMA sobre RV intradía | Buena |
| ≥ 30 días | **HAR-RV** (Corsi 2009) | La mejor disponible |
| ≥ 140 días | HAR-RV con regresión más estable | R² in-sample más alto, régimen más fiable |

Más días con RV = coeficientes HAR más estables, mejor detección de régimen
(prima de spread 0–12 pbs) y perfil horario más representativo. El detalle técnico
está en [`docs/notebooks/08_volatilidad_quant.ipynb`](notebooks/08_volatilidad_quant.ipynb).

## Verificar que quedó indexado

- **UI**: la card de la pestaña Intradía muestra `N barras · M días · desde → hasta`.
- **API**: `GET /api/market/intraday/status` devuelve `{bars, days, firstTs, lastTs}`.
- **Vol**: `GET /api/market/vol` debe reportar `source` con "Bloomberg" y
  `forecast.model` = `HAR-RV (Bloomberg 1-min)` cuando hay ≥ 30 días con RV.
