# Plan de integración de Reporte FX y retiro de MarketPulse

## 1. Objetivo

Integrar el motor validado en `reportefx_lab` como una función nativa de Human Edge (HE), con
dos presentaciones:

- una página completa **Reporte FX** en la navegación principal;
- un resumen ejecutivo de **Reporte FX** en el dashboard de Inicio.

En el mismo cambio se retirará **MarketPulse por completo**: página, navegación, dashboard,
perfil de cliente, cotizador, leads, backend, pipeline, cachés, empaquetado, pruebas y
documentación.

La integración no volverá a pedir el detalle de operaciones. Reporte FX consumirá directamente
el dataset de operaciones que HE ya cargó, limpió y mantiene activo en `app_state.clean`.

## 2. Decisiones cerradas

1. **Reporte FX será nativo de HE.** No se integrará mediante iframe ni se ejecutará el servidor
   independiente de `reportefx_lab` dentro del producto final.
2. **Las operaciones se cargan una sola vez.** La única fuente de detalle será
   `app_state.clean`, generada por el pipeline actual de HE.
3. **El usuario solo cargará metas/resultados.** El formato se determina automáticamente con la
   banca elegida en su perfil.
4. **Banca Negocio** usa el CSV mensual por ejecutivo.
5. **Banca Empresa** usa el Excel acumulado por grupo. Los perfiles antiguos con valor
   `Banca Corporativa` se tratarán como Banca Empresa durante la migración.
6. **MarketPulse desaparece.** No se conservarán tarjetas, señales, endpoints, cachés ni
   referencias textuales. Los datos de mercado USD/PEN que usa el cotizador sí permanecen.
7. **El espacio de MarketPulse cambia de dueño.** Su ruta y su bloque del dashboard serán
   ocupados por Reporte FX.
8. **La integración debe conservar las descargas** PNG, SVG y CSV por gráfico, además del Excel
   consolidado.

## 3. Estado actual relevante

HE ya conserva el resultado canónico del último archivo de operaciones:

```text
Archivo de operaciones
    ↓
kyo.operations.application.orchestrator._fast_phase
    ↓
clean.normalize(...)
    ↓
app_state.clean                DataFrame completo y limpio
app_state.payload              estado liviano para el frontend
/api/operations                consulta paginada para la tabla de operaciones
```

Por lo tanto, Reporte FX no debe consultar `/api/operations` página por página ni volver a leer
el Excel/CSV original. El cálculo se hará en el backend directamente sobre una copia de
`app_state.clean` tomada bajo el lock del estado.

El laboratorio actual recibe dos archivos:

```text
operaciones + metas/resultados → analyze_files(...)
```

La interfaz integrada deberá convertirse en:

```text
app_state.clean + metas/resultados → analyze_operations(...)
```

## 4. Arquitectura destino

Se creará un contexto delimitado `reporting`:

```text
kyo/reporting/
├── domain/
│   └── models.py                 tipos de banca, corrida y resultado
├── application/
│   ├── reportefx.py              motor de cálculo extraído del laboratorio
│   └── service.py                selección de fuente, filtros, caché y exportación
├── infrastructure/
│   └── repository.py             persistencia de metas normalizadas y resultado derivado
└── presentation/
    └── api.py                    endpoints /api/reportefx/*

web/
├── reportefx.jsx                 página nativa de HE
└── reportefx.css                 estilos específicos, usando tokens de HE
```

Flujo final:

```text
Perfil HE ───────────────→ Banca Negocio / Banca Empresa
                                  │
Metas CSV / avance Excel ─────────┤
                                  ▼
                       servicio de Reporte FX
                                  ▲
                                  │
                    app_state.clean (operaciones activas)
                                  │
                                  ▼
            resultado persistido + página + resumen de Inicio + Excel
```

## 5. Adaptación del motor

### 5.1 Nueva entrada principal

El motor dejará `analyze_files` únicamente como compatibilidad temporal del laboratorio y
expondrá una función para HE:

```python
def analyze_operations(
    operations: pd.DataFrame,
    targets_content: bytes,
    targets_filename: str,
    *,
    bank: str,
    cutoff: str | None = None,
    portfolio: str | None = None,
    executive: str | None = None,
) -> AnalysisResult:
    ...
```

La función hará una copia defensiva del DataFrame y nunca modificará `app_state.clean`.

### 5.2 Adaptador canónico

El laboratorio usa nombres internos distintos. La integración mapeará directamente las
columnas ya normalizadas por HE, sin escribir un CSV intermedio:

| HE (`app_state.clean`) | Reporte FX |
|---|---|
| `fecha_laboral` | `date` |
| `cu` | `cu` |
| `nombre_cliente` | `client` |
| `producto` | `product` |
| `moneda` | `currency` |
| `tipo_ope` | `operation_type` |
| `canal` | `channel` |
| `volumen_usd` | `volume` |
| `spread` | `spread` |
| `rof` | `rof` |
| `trader` | `trader` |
| `cartera` | `portfolio` |
| `ejecutivo` | `executive` |

El adaptador validará como mínimo `fecha_laboral`, `volumen_usd`, `rof` y `ejecutivo`. Si el
dataset activo no cumple el contrato, la página mostrará un error de datos de HE; nunca pedirá
volver a cargar el detalle dentro de Reporte FX.

### 5.3 Determinación automática de banca

Mapeo del perfil:

| Equipo del perfil HE | Formato Reporte FX | Archivo solicitado |
|---|---|---|
| `Banca Negocio` | `banca_negocio_mensual` | CSV mensual |
| `Banca Empresa` | `banca_empresa_grupos` | Excel por grupos |
| `Banca Corporativa` | `banca_empresa_grupos` | Excel por grupos, alias transitorio |

La página mostrará la banca como dato bloqueado. No habrá radios editables cuando se ejecute
dentro de HE. El backend volverá a validar que el archivo corresponda al formato esperado para
evitar que una manipulación del frontend cambie el layout.

Mientras HE no tenga autenticación de servidor, el equipo recibido desde el frontend es contexto
de experiencia, no una frontera de seguridad. La visibilidad real seguirá dependiendo de los
filtros aplicados al DataFrame activo. Este punto deberá revisarse cuando exista identidad/RLS en
backend.

### 5.4 Filtros de HE

La página y el resumen respetarán:

- cartera activa;
- ejecutivo activo;
- fecha de corte;
- banca del perfil.

Los filtros se enviarán al backend y se aplicarán antes de agregar operaciones. El archivo de
metas se conservará normalizado para poder recalcular al cambiar de cartera o ejecutivo sin
pedir otra carga.

## 6. Experiencia de carga integrada

La página eliminará por completo la tarjeta **Detalle de operaciones**.

Estados de entrada:

1. **Sin operaciones activas:** mensaje “Carga primero el detalle de operaciones en Fuentes de
   datos”, con enlace a la página de carga de HE.
2. **Operaciones disponibles, sin metas:** se muestra el archivo de operaciones activo como
   fuente de solo lectura y se solicita únicamente el archivo de metas/resultados.
3. **Reporte disponible:** se muestran fecha de cálculo, archivo oficial, archivo de operaciones
   activo, banca, corte y filtros.
4. **Dataset de operaciones reemplazado:** Reporte FX se recalcula automáticamente con las metas
   normalizadas persistidas. Si cambió la banca o el contrato dejó de ser compatible, queda en
   estado “Requiere actualización de metas”.
5. **Procesando:** skeleton y mensaje claro; no se bloquea toda la aplicación.
6. **Error de conciliación:** el último reporte válido permanece visible con una advertencia de
   que está desactualizado.

## 7. Contrato HTTP propuesto

### `GET /api/reportefx/context`

Devuelve si hay operaciones disponibles y el contexto que usará la pantalla:

```json
{
  "ready": true,
  "bank": "banca_negocio_mensual",
  "bankLabel": "Banca Negocio",
  "operations": {
    "filename": "operaciones_junio.csv",
    "rows": 80234,
    "latestDate": "2026-06-30",
    "datasetId": "sha256:..."
  },
  "hasReport": true,
  "reportStatus": "ready"
}
```

### `POST /api/reportefx/analyze`

Multipart form:

- `targets_file`: único archivo requerido;
- `bank`: banca derivada del perfil;
- `cutoff`: opcional;
- `portfolio`: opcional;
- `executive`: opcional.

No existirá `operations_file` en este endpoint.

El endpoint responderá `409` si `app_state` todavía está procesando y `400` si no existe un
dataset activo o el archivo oficial no corresponde a la banca.

### `GET /api/reportefx/state`

Devuelve el payload completo del último reporte válido. Acepta `portfolio` y `executive` para
recalcular o recuperar una variante cacheada.

### `GET /api/reportefx/summary`

Devuelve solo los campos necesarios para Inicio, evitando descargar todas las tablas y series.

### `GET /api/reportefx/export`

Genera el Excel del reporte vigente. Las exportaciones PNG, SVG y CSV de cada gráfico seguirán
resolviéndose en el navegador sobre los datos del payload.

## 8. Persistencia e invalidación

El resumen de Inicio debe sobrevivir reinicios. Se persistirán únicamente datos derivados y las
filas normalizadas del archivo oficial; no es necesario conservar el archivo binario original.

Cada corrida tendrá:

- `run_id`;
- banca;
- nombre y hash del archivo de metas;
- `dataset_id` del detalle de operaciones;
- fecha de corte;
- metas/resultados normalizados;
- payload agregado;
- fecha de creación y estado.

El pipeline de operaciones añadirá `dataset_id = sha256(file_bytes)` a los metadatos de la carga.
Cuando cambie:

1. se invalida el resultado agregado anterior;
2. se conservan las metas normalizadas;
3. se recalcula Reporte FX en background contra el nuevo `app_state.clean`;
4. se emite un evento de actualización al frontend.

La invalidación no se basará solo en el nombre del archivo, porque un libro nuevo puede reutilizar
el mismo nombre.

## 9. Página completa de Reporte FX

Se migrarán los componentes validados del laboratorio al sistema visual de HE:

- KPIs de ROF, volumen, spread y clientes;
- ROF mensual con barras de año anterior/año actual y línea Meta completa;
- volumen, spread y clientes mensuales;
- distribución por canal, producto y tipo de operación;
- Top 10 clientes por volumen;
- Top 3 clientes por ejecutivo;
- avance mensual y acumulado;
- tabla mensual;
- conciliación del archivo oficial con operaciones;
- sección por grupos para Banca Empresa;
- descargas PNG, SVG, CSV y Excel.

Se reutilizarán tokens, tarjetas, tablas, filtros, tipografía e iconos existentes de HE. No se
copiará el encabezado “Proyecto aislado” ni se abrirá otra ventana.

La ruta será `#/reportefx`. La ruta antigua `#/marketpulse` redirigirá una versión a
`#/reportefx` para no dejar marcadores rotos; no renderizará MarketPulse.

## 10. Resumen de Reporte FX en Inicio

`MarketPulseHomePanel` será reemplazado por `ReportFxHomePanel` en el mismo espacio del layout.

Contenido mínimo:

- nombre del archivo oficial y fecha de corte;
- ROF acumulado;
- meta acumulada;
- avance porcentual;
- volumen acumulado;
- minigráfico ROF vs. Meta de los últimos seis meses;
- alerta de conciliación si las diferencias exceden la tolerancia;
- botón **Abrir Reporte FX**.

Para Banca Empresa se mostrará además el grupo con menor avance. Para Banca Negocio se mostrará
el ejecutivo seleccionado y su avance.

Si aún no hay archivo oficial, el panel será un estado vacío con el botón **Configurar Reporte
FX**. No se mostrará información ficticia ni demo mezclada con una carga real.

## 11. Retiro completo de MarketPulse

### 11.1 Frontend

Eliminar o modificar:

- `web/marketpulse.jsx`: eliminar el archivo.
- `web/HE.html`: retirar el script, la ruta y el `case "marketpulse"`; registrar
  `reportefx.jsx` y `case "reportefx"`.
- `web/shell.jsx`: sustituir el ítem de navegación MarketPulse por Reporte FX.
- `web/home.jsx`: eliminar `MarketPulseSignalCard` y `MarketPulseHomePanel`; añadir
  `ReportFxHomePanel`.
- `web/data.js`: eliminar estado, funciones, eventos y caché de MarketPulse. Añadir un cliente
  pequeño para `context`, `state` y `summary` de Reporte FX.
- `web/client.jsx`: retirar señales MarketPulse del perfil del cliente.
- `web/simulator.jsx`: retirar el bloque “MarketPulse · señal para este cliente”. Se conservan
  contexto de mercado, USD/PEN y reglas de pricing.
- `web/account.jsx`: retirar “Alertas de MarketPulse”.
- `web/settings.jsx`: cambiar la explicación de IA local; Ollama permanece si lo siguen usando
  Notas IA o TradeSense.
- `web/styles.css`: retirar estilos exclusivos de MarketPulse.
- `web/README.md`: reemplazar la página y contratos antiguos por Reporte FX.

Durante una versión se ejecutará una limpieza de `localStorage` para borrar
`kyo_cache:marketpulse`; después se podrá retirar también esa migración.

### 11.2 Backend y pipeline

Eliminar o modificar:

- `kyo/market/presentation/marketpulse_api.py`: eliminar.
- `kyo/market/application/pulse.py`: eliminar.
- `kyo/bootstrap.py`: retirar import y registro del router; registrar `reporting_api`.
- `kyo/shared/application/state.py`: retirar `marketpulse_cache` y `mp_suggestions`; añadir el
  estado mínimo de Reporte FX.
- `kyo/operations/application/orchestrator.py`: retirar la generación automática de MarketPulse
  y añadir la invalidación/reconstrucción de Reporte FX tras una nueva carga.
- `kyo/market/application/tradesense.py`: eliminar el parámetro `marketpulse`, los contadores de
  riesgo/oportunidad, los textos y `marketPulseIds`. Recalibrar los scores P1/P2 con variables
  que ya existen —volumen, sensibilidad, rechazos, sofisticación y mix— y fijar los nuevos
  resultados con pruebas unitarias.
- `kyo/clients/infrastructure/unified_leads_repository.py`: retirar Market Pulse de la
  documentación y evitar que sobrevivan filas con ese tag.

No se eliminarán `market_api.py`, `data_provider.py`, el ticker ni el USD/PEN vivo: son datos de
mercado operativos y no forman parte de MarketPulse.

### 11.3 Datos históricos

Agregar una migración idempotente:

```sql
DELETE FROM unified_leads WHERE lower(tag) IN ('market pulse', 'marketpulse');
```

No crear una tabla nueva para noticias ni conservar el caché de MarketPulse.

### 11.4 Empaquetado, pruebas y documentación

- `docs/HE.spec`: retirar el hidden import de `marketpulse_api` y añadir los módulos de reporting.
- `tests/test_smoke.py`: retirar el endpoint MarketPulse y añadir `/api/reportefx/context`.
- `docs/ARCHITECTURE.md`: reemplazar Market Pulse por el nuevo contexto `reporting`.
- `docs/HE_QUICKSIGHT_MEGAPROMPT.md`: retirar la hoja MarketPulse y sus secciones de Lambda,
  noticias y Bedrock; incorporar Reporte FX como hoja y resumen de Inicio, o marcar ese documento
  como supersedido si se decide no mantener paridad con QuickSight.
- Revisar textos, comentarios y nombres con:

```powershell
rg -n -i "marketpulse|market pulse" .
```

Al terminar, el comando solo podrá encontrar referencias en historial/migración explícitamente
documentada; no en código ejecutable ni interfaz.

## 12. Secuencia de implementación

### Fase 0 — Congelar el laboratorio

- Crear un commit del estado validado de `reportefx_lab`.
- Mantener sus ocho pruebas como referencia de paridad.
- No modificar HE todavía en ese commit.

### Fase 1 — Extraer el motor

- Crear `kyo/reporting`.
- Portar normalización de metas, cálculo, conciliación y exportación.
- Añadir `analyze_operations(DataFrame, ...)`.
- Comparar ambos motores con los CSV/Excel de muestra.

### Fase 2 — Estado, persistencia y API

- Añadir `dataset_id` a la carga de operaciones.
- Implementar repositorio de corridas derivadas.
- Crear endpoints `context`, `analyze`, `state`, `summary` y `export`.
- Registrar el router en `kyo/bootstrap.py`.

### Fase 3 — Página nativa

- Crear `reportefx.jsx` y sus estilos.
- Eliminar la carga del detalle.
- Conectar banca, cartera y ejecutivo del perfil/selector de HE.
- Migrar gráficos, tablas y descargas.

### Fase 4 — Dashboard y navegación

- Sustituir la ruta e ítem de MarketPulse.
- Reemplazar el panel de Inicio.
- Implementar estados vacío, procesando, listo, desactualizado y error.

### Fase 5 — Desacoplar y eliminar MarketPulse

- Retirar dependencias de cliente, cotizador, TradeSense y leads.
- Eliminar frontend, API, motor, estado, cachés y generación del pipeline.
- Limpiar datos históricos y referencias de UI.

### Fase 6 — Documentación y build

- Actualizar arquitectura, README, megaprompt y spec de PyInstaller.
- Ejecutar pruebas completas.
- Compilar la versión onedir de HE y probarla sin Python instalado.

Las fases pueden ser commits separados dentro de una rama, pero la versión entregable debe incluir
todo el cambio. No se publicará un estado intermedio con Reporte FX y MarketPulse simultáneamente.

## 13. Pruebas obligatorias

### Motor

- Banca Negocio con CSV de 12 meses y futuros sin ROF.
- Banca Empresa con filas de ejecutivo, total de grupo y total general.
- La línea Meta conserva enero–diciembre aunque falten resultados futuros.
- Conciliación por año, mes y ejecutivo.
- Filtros de cartera y ejecutivo.
- Operaciones canónicas sin serialización a archivo.
- No mutación de `app_state.clean`.

### API

- Sin operaciones activas → error controlado.
- Estado `processing` → `409`.
- Archivo oficial incompatible con la banca → `400`.
- Contexto automático para ambas bancas.
- Persistencia y restauración del último reporte.
- Invalidación al cambiar `dataset_id`.
- Exportación Excel antes y después de reiniciar HE.

### Frontend

- Reporte FX aparece donde estaba MarketPulse.
- La página no muestra un input de operaciones.
- El archivo de operaciones activo aparece como fuente de solo lectura.
- Inicio y página completa comparten cifras.
- Cambio de cartera/ejecutivo actualiza ambos lugares.
- Descargas PNG, SVG, CSV y Excel funcionan.
- La ruta antigua de MarketPulse redirige y no ejecuta llamadas antiguas.
- Cliente y cotizador no contienen bloques ni textos de MarketPulse.

### Regresión y empaquetado

- `python -m unittest discover -s tests -v`.
- `git diff --check`.
- Búsqueda global de referencias MarketPulse.
- Carga de operaciones Banca Negocio y Banca Empresa.
- Restauración de la última carga al reiniciar.
- Cotizador, calendario, clientes, operaciones, cotizaciones, leads y Notas IA.
- Build PyInstaller onedir y arranque desde `dist/HE/HE.exe`.

## 14. Criterios de aceptación

1. El usuario carga operaciones una sola vez en Fuentes de datos.
2. Reporte FX no contiene ni envía un campo `operations_file`.
3. El reporte usa exactamente el dataset activo identificado por `dataset_id`.
4. La banca se determina desde el perfil sin selección manual dentro de HE.
5. Las cifras del laboratorio y HE coinciden para los archivos de prueba.
6. Reporte FX tiene página completa y resumen funcional en Inicio.
7. No existe pantalla, endpoint, caché, señal, lead ni texto visible de MarketPulse.
8. El cotizador conserva datos de mercado y pricing, pero no señales MarketPulse.
9. El dashboard carga sin llamadas a `/api/marketpulse/*`.
10. El ejecutable PyInstaller incluye Reporte FX y arranca con las operaciones restauradas.

## 15. Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| El DataFrame cambia mientras se calcula | Copia defensiva tomada bajo `app_state._lock`. |
| Metas de una banca usadas con otra | Banca bloqueada por perfil y validación del layout en backend. |
| Resumen desactualizado tras nueva carga | `dataset_id` por hash e invalidación/recalculo automático. |
| TradeSense cambia demasiado al retirar señales | Recalibración explícita y snapshots de resultados antes/después. |
| Se elimina accidentalmente el mercado del cotizador | Retirar solo Pulse; conservar `market_api` y `data_provider`. |
| El resultado desaparece al reiniciar | Persistir metas normalizadas y payload derivado, no solo memoria. |
| Quedan referencias ocultas en el ejecutable | Búsqueda global, smoke tests y revisión del spec de PyInstaller. |

## 16. Fuera de alcance

- Rehacer la lógica de pricing o forecasting.
- Cambiar la carga principal de operaciones de HE.
- Eliminar el ticker, USD/PEN vivo o los contextos de mercado del cotizador.
- Publicar Reporte FX en AWS/QuickSight en esta fase.
- Inventar valores futuros de ROF o volumen cuando la fuente oficial venga vacía.

