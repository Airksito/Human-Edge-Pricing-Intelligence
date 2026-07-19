# Backfill histórico BQuant → ingesta batch en Fuentes de datos

**Fecha**: 2026-07-18 · **Estado**: aprobado (diseño validado en conversación)

## Problema

El pipeline intradía Bloomberg ya existe (parser `kyo/market/application/intraday.py`,
persistencia `market_intraday_bars`, HAR-RV en `volatility_provider.py`, pestaña
"Intradía Bloomberg" en Fuentes de datos). Pero BQuant limita cada consulta intradía a
una ventana de ~140 días hábiles, y la UI solo acepta **un archivo por vez**: traer años
de historia exige N exports manuales y N uploads manuales. No hay camino de carga masiva.

## Solución (3 piezas)

### 1. Notebook de loop-export (corre en BQuant, no en KYO)

`docs/notebooks/bquant_export_usdpen.ipynb` — standalone, **sin imports de `kyo`**
(corre en el Jupyter del terminal Bloomberg). Configurable con `YEARS_BACK`, encadena
ventanas de ~140 días hábiles hacia atrás y escribe un CSV por ventana
(`bquant_usdpen_1min_<inicio>_<fin>.csv`, columnas `datetime,close`) — exactamente el
formato que `parse_bars` ya acepta sin mapeo.

⚠️ **No verificable desde este repo**: la sintaxis exacta de `bql` para intradía varía
por versión/entitlement del terminal. El notebook queda comentado y marcado para que el
trader lo valide en su sesión BQuant con una ventana corta antes del backfill completo.

### 2. Backend: batch upload en el endpoint existente

`POST /api/market/intraday` pasa de `file: UploadFile` a `files: list[UploadFile]`
(campo de formulario `files`; frontend y backend se despliegan juntos en el mismo .exe,
no hay problema de compatibilidad).

- **Cap**: 50 archivos por request, 60 MB por archivo (el cap actual).
- **Aislamiento por archivo**: cada uno se parsea solo; un chunk corrupto registra su
  fila de error en `upload_history` y **no** aborta el resto.
- **Indexación óptima**: todas las barras válidas se concatenan, se deduplican por
  timestamp y se insertan con **una sola llamada** a `upsert_bars` (una transacción
  SQLite, un commit) — no N round-trips. El `INSERT OR REPLACE (pair, ts)` existente
  sigue absorbiendo solapes entre ventanas.
- **Bitácora**: una fila de `upload_history` por archivo (processed/error), como hoy.
- **Respuesta**: mantiene las claves actuales (`ok, rows, daysInFile, warnings, store`)
  y agrega `files: [{filename, rows, status, message}]`. `ok: true` si al menos un
  archivo se procesó; si todos fallan → 400 con detalle combinado.
- `invalidate_cache()` una sola vez al final.

### 3. Frontend: multi-archivo en la pestaña existente

`web/datasources.jsx`, solo pestaña "Intradía Bloomberg":

- `<input type="file">` gana `multiple` cuando `activeTab === "intraday"`.
- `handleDrop`/`handleFileSelect` pasan **todos** los archivos al dispatcher; las
  pestañas Transacciones/Rechazadas siguen tomando solo el primero (sin cambios).
- `uploadIntraday` arma un solo `FormData` con N entradas `files` y hace un solo POST.
- El toast de éxito muestra el resumen combinado (archivos · barras · días con RV) y
  ahora también los `warnings` del backend (hoy se descartan). Errores por archivo se
  listan si los hay.

## Fuera de alcance

- No se recompila `HE.exe` (paso de build separado, ya scripteado en `docs/build.bat`).
- El análisis cuantitativo sobre la historia extendida real se corre después de que el
  trader cargue los CSV del backfill (no se simula con data sintética).

## Documentación

- Nuevo `docs/BQUANT_EXPORT_GUIDE.md`: paso a paso del trader (correr notebook en
  BQuant → configurar años → subir todos los CSV juntos a Fuentes de datos).
- `docs/notebooks/README.md`: fila nueva para el notebook de export.
- Notebook 08 §7: referencia al loop y al upload batch.
- `docs/ARCHITECTURE.md`: se actualiza si documenta el contrato del endpoint.

## Testing

`tests/test_intraday.py`: merge de ventanas contiguas en un solo POST, archivo corrupto
no aborta el lote, todos corruptos → 400, cap de archivos, compat de un solo archivo.
Suite completa (`pytest`) en verde + transpilación Babel de `datasources.jsx` antes de
commitear.
