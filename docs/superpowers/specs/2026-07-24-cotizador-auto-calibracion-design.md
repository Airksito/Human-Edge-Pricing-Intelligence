`# Cotizador auto-calibrado por datos — Diseño

Fecha: 2026-07-24
Contexto: KYO2 · dominio de pricing FX (USD/PEN)

## Problema

El Cotizador da recomendaciones que se perciben menos precisas conforme se usa,
y el ROF esperado queda por debajo de lo posible. Investigación del código
identificó tres causas raíz concretas:

1. **Grilla de spread fija y global.** `SPREAD_CANDIDATES = (5..80)` en
   `kyo/pricing/domain/constants.py:3` es la misma para todos los clientes.
   Un cliente que opera naturalmente por encima de 80 bps nunca puede recibir
   una recomendación cerca de su nivel real: todos los escenarios evaluados
   quedan por debajo y el motor recomienda sistemáticamente demasiado angosto,
   dejando ROF sobre la mesa. Esto explica el síntoma "cuando el spread es muy
   alto no da buenas recomendaciones".

2. **La probabilidad de aceptación nunca se calibra.**
   `calculate_acceptance_probability` (`kyo/pricing/domain/service.py:37`) es una
   heurística de coeficientes fijos. La recomendación optimiza
   `ROF_esperado = monto × spread × P(acepta)`, así que si `P(acepta)` está
   sesgada, toda la recomendación lo está — sin importar la calidad del
   benchmark. Hoy el motor tiene datos reales de aceptación/rechazo que **no
   usa**.

3. **La calibración por cliente depende de un caché que puede desalinearse y de
   un retrain manual.** El benchmark por cliente (`median_spread`, modelo RF) sí
   existe y se recalcula al subir el detalle de operaciones
   (`kyo/operations/application/orchestrator.py:100` `_background_phase`), pero:
   (a) no hay señal visible de cuándo un cliente cae al fallback de
   cartera/20 bps por falta de match de CU o historial, y (b) el retrain que
   incorpora cotizaciones capturadas es **manual** (`POST /api/quotes/retrain`,
   sin llamada desde el frontend). Esto produce la sensación de que "el spread
   no se actualiza por cliente".

Hallazgo central: el módulo de cotizaciones rechazadas (`kyo/quotes/`) ya
captura y persiste `estado`, `spread`, `motivo_rechazo`, `spread_competidor` y
`contraoferta` en la tabla `quotes` — pero el retrain **descarta explícitamente
las rechazadas** (`kyo/quotes/presentation/api.py:120-138`,
`_RETRAIN_STATES = {"aceptada","ejecutado"}`). La señal más valiosa para
calibrar aceptación existe y solo se usa para exportar.

## Objetivo

Que el Cotizador se **auto-calibre** con dos inputs que la mesa ya sube:
(a) el detalle de operaciones ejecutadas y (b) las cotizaciones rechazadas.
Cada carga debe recalibrar el motor sin intervención manual, y las
recomendaciones deben respetar el rango de spread propio de cada cliente para
maximizar el ROF sin cruzar su punto real de rechazo.

## Restricción de datos (estado actual)

Hoy hay **poca volumetría y casi ninguna cotización rechazada capturada**. El
diseño debe:

- Entregar valor **inmediato** con cero rechazos: rango por cliente, retrain
  automático del benchmark y transparencia de fuente funcionan sin datos de
  aceptación.
- Degradar con gracia: el modelo de aceptación cae a la heurística base cuando
  no hay señal, y mejora incrementalmente conforme entran rechazos.
- Activar el modelo ML solo cuando haya evidencia mínima (umbral bajo, ver más
  abajo) para empezar a capturar elasticidad pronto.

## Arquitectura

Cinco componentes. A/E son cambios de dominio en `pricing`; B es un módulo nuevo
de aplicación; C toca los disparos de recalibración; D expone y muestra la
procedencia.

```text
Detalle operaciones (Excel) ─┐
                             ├─► recalibración automática ─┬─► benchmark (RF) [ya existe]
Cotizaciones rechazadas ─────┘   (hilo daemon, no bloquea) └─► modelo de aceptación [NUEVO]
                                                                        │
Cliente + oferta ──► rango de candidatos por cliente [A] ──► escenarios │
                                                                        ▼
                                    score con castigos rebalanceados [E] · P(acepta) calibrada [B]
                                                                        │
                                                                        ▼
                              recomendación + fuente(benchmark/aceptación) [D] ──► Cotizador
```

### A. Rango de candidatos adaptativo por cliente

Reemplazar el uso directo de `SPREAD_CANDIDATES` por una función
`spread_candidates(profile, benchmark) -> tuple[float, ...]` en el dominio de
pricing:

- **≥8 transacciones** (`total_transactions`): grilla derivada del historial
  real del cliente a partir de `min_spread`, `max_spread` y `spread_std`, con
  margen para explorar por encima y por debajo de lo observado (p.ej. de
  `min_spread − k·std` a `max_spread + k·std`, discretizada en ~12–14 puntos).
- **<8 transacciones**: grilla como múltiplos del benchmark del cliente
  (aprox. 0.5×–2.5×), reutilizando la cascada de benchmark ya existente
  (cliente → RF → cartera → 20 bps).
- **Piso/techo global de cordura**: acotar todo candidato al rango [3, 400] bps
  para evitar valores absurdos por outliers de datos.
- `SPREAD_CANDIDATES` se mantiene como grilla por defecto/último recurso cuando
  no hay perfil ni benchmark.

Compatibilidad: `generate_spread_scenarios` pasa a pedir la grilla a esta
función en vez de iterar la constante. La firma pública de
`generate_spread_scenarios` / `recommend_spread` no cambia.

### B. Modelo de aceptación calibrado con datos (híbrido ML + heurística)

Módulo nuevo `kyo/pricing/application/acceptance.py`. Aprende `P(acepta)` de la
tabla `quotes` usando `estado` como etiqueta:

- `aceptada` / `ejecutado` → 1
- `rechazada` → 0
- `negociada` → 1, evaluada al nivel de `contraoferta` (precio realmente cerrado)

Dos modos, seleccionados por volumen de datos etiquetados:

- **Modo ML (activación con ≥60 quotes etiquetadas globales, ambas clases
  presentes):** regresión logística calibrada sobre features
  `gap_vs_benchmark` (spread − benchmark), `log_volumen_usd`, producto, tipo de
  operación, `spread_competidor` (cuando existe) y proxies de cliente
  (sensibilidad al precio, urgencia, relación). Se elige regresión logística —
  no GBM — porque sus coeficientes *son* la elasticidad (explicable para la
  mesa), es robusta con datos modestos y produce probabilidades bien
  calibradas. GBM queda documentado como upgrade futuro, no en alcance.
- **Modo heurística-calibrada (por defecto / datos escasos):** se conserva la
  fórmula transparente actual de `calculate_acceptance_probability`, pero su
  **pendiente de elasticidad** (hoy el término fijo `−0.015·Δ`) se **estima** de
  la tasa aceptado/rechazado observada — global, con *shrinkage* hacia el global
  por cliente cuando ese cliente ya tiene señal. Sin ningún rechazo capturado,
  cae a los coeficientes base actuales (comportamiento idéntico al de hoy).

Transición suave por cliente: el peso del componente por-cliente crece con el
número de quotes etiquetadas de ese cliente, encogiendo hacia el modelo global
cuando son pocas.

El módulo expone una función pura `acceptance_probability(profile, offer,
benchmark, model_state) -> float` que `service.py` usa en lugar de la heurística
fija, y un `fit_acceptance_model(quotes, profiles, book) -> dict` que produce el
`model_state` (guardado en `app_state`). Si el fit falla o no hay datos,
`model_state` indica modo base y `acceptance_probability` reproduce la
heurística actual — nunca rompe la ruta de cotización.

### C. Recalibración automática

- **Al subir detalle de operaciones:** `_background_phase`
  (`orchestrator.py:100`) ya reentrena el benchmark; se añade el refit del
  modelo de aceptación en el mismo hilo daemon, tras el benchmark. Guarda el
  `model_state` en `app_state`.
- **Al subir cotizaciones rechazadas** (`POST /api/quotes/import-rejected`,
  `kyo/quotes/presentation/api.py:76`): hoy solo hace `upsert` y termina. Se
  añade, tras el upsert, un disparo de recalibración en hilo daemon (patrón
  idéntico al de `_background_phase`, sin bloquear la respuesta HTTP) que
  refita el modelo de aceptación y, opcionalmente, el benchmark con las
  aceptadas/negociadas.
- **Dejar de descartar los rechazos:** el modelo de aceptación consume `estado`
  incluyendo `rechazada`. (El benchmark de *nivel* de spread sigue sin usar
  rechazadas — un rechazo enseña sobre aceptación, no sobre el precio de
  mercado; esa distinción se mantiene.)

Todos los disparos son idempotentes y tolerantes a fallo: un fit fallido deja el
`model_state` previo intacto y registra el error, sin afectar la ingesta ni la
cotización.

### D. Transparencia de procedencia

Añadir a la respuesta de `POST /api/pricing/simulate` (`api.py:73`):

- `benchmark_source`: `"cliente"` | `"modelo_rf"` | `"cartera"` |
  `"fallback_default"` — de cuál eslabón de la cascada salió el benchmark.
- `acceptance_source`: `"ml"` | `"heuristica_calibrada"` | `"heuristica_base"`.
- `client_data_points`: nº de transacciones y de quotes etiquetadas del cliente
  (para el aviso de poca data).

**UI mínima** en el Cotizador (`web/simulator.jsx`): mostrar la fuente del
benchmark y de la aceptación junto al número, y un aviso visible cuando el
cliente tiene pocos datos (`total_transactions < 5` o sin quotes etiquetadas) o
cuando el benchmark viene de cartera/fallback. No se rehace la presentación del
Cotizador; solo se añaden estos indicadores.

### E. Rebalanceo de castigos de score

En `recommend_spread` (`service.py:107`), los multiplicadores de prudencia
(`if s["probability"] < 0.25: score *= 0.5`; `spread > bench * 1.3: *= 0.7`)
se recalibran para referirse al benchmark **del cliente** y a su rango propio,
de modo que un cliente de rango naturalmente alto no quede empujado a la banda
baja de su propio rango. Con A (grilla ya en la escala del cliente) buena parte
se resuelve sola; E verifica y ajusta que ningún segmento quede sesgado hacia
abajo.

## Flujo de datos

1. La mesa sube el detalle de operaciones → `run_upload` → fase rápida puebla
   `app_state` → fase background reentrena benchmark **y** refita aceptación.
2. La mesa sube cotizaciones rechazadas → `import-rejected` upsert a `quotes` →
   dispara refit de aceptación en background.
3. Al cotizar → `simulate` arma la oferta → `spread_candidates` genera la grilla
   del cliente → cada candidato se evalúa con `acceptance_probability`
   (ML/heurística según `model_state`) → `recommend_spread` elige con score
   rebalanceado → respuesta incluye recomendación + `benchmark_source` +
   `acceptance_source`.

## Manejo de errores

- Fit de aceptación fallido o sin datos → `model_state` en modo base → cotización
  idéntica al comportamiento actual. Nunca bloquea.
- Perfil de cliente ausente / CU sin match → grilla por benchmark de cartera;
  `benchmark_source="cartera"` o `"fallback_default"` visible en UI.
- Piso/techo de cordura evita candidatos absurdos por outliers de datos.
- Los disparos automáticos corren en hilos daemon; un fallo se registra y no
  afecta la respuesta HTTP de la carga.

## Pruebas

- **A:** grilla por cliente con ≥8 tx sigue el rango histórico; con <8 usa
  múltiplos del benchmark; respeta piso/techo; cliente de rango alto (~120 bps)
  recibe candidatos alrededor de su nivel, no topados en 80.
- **B:** con 0 rechazos, `acceptance_probability` == heurística actual
  (regresión de compatibilidad); con datos sintéticos que cruzan el umbral de 60,
  activa modo ML; el fit degrada a base ante datos corruptos.
- **C:** subir detalle de operaciones refita aceptación; subir rechazadas
  dispara refit; un fit fallido preserva el `model_state` previo.
- **D:** `simulate` devuelve `benchmark_source` y `acceptance_source`
  consistentes con el origen real.
- **E:** un cliente de rango alto no recibe recomendación sistemáticamente por
  debajo de su benchmark.
- Suite completa existente sigue verde (compatibilidad hacia atrás).

## Fuera de alcance (YAGNI)

- GBM u otros modelos de aceptación más complejos (upgrade futuro).
- Rehacer la presentación del Cotizador (curva por cliente, panel de
  elasticidad) — merece su propio ciclo de diseño UI.
- Cambios en endpoints públicos, integración de volatilidad o pipeline de
  ingesta más allá de los disparos de recalibración.
- Persistir el `model_state` de aceptación en disco (por ahora vive en
  `app_state`, se reconstruye en cada carga como el benchmark).

## Umbrales (parámetros iniciales)

- Activación de modo ML: **≥60 quotes etiquetadas globales**, con ambas clases
  presentes.
- Datos por cliente para grilla histórica: **≥8 transacciones**.
- Piso/techo global de spread: **[3, 400] bps**.
- Aviso de poca data en UI: `total_transactions < 5` o sin quotes etiquetadas.

Todos parametrizables en `kyo/settings.py` para ajuste posterior.

## Referencias de implementación

- Reglas de aceptación y escenarios: `kyo/pricing/domain/service.py`
- Grilla de candidatos: `kyo/pricing/domain/constants.py` (+ nueva función)
- Modelo de aceptación (nuevo): `kyo/pricing/application/acceptance.py`
- Benchmark RF: `kyo/pricing/application/model.py`
- API de pricing / procedencia: `kyo/pricing/presentation/api.py`
- Disparos automáticos: `kyo/operations/application/orchestrator.py`,
  `kyo/quotes/presentation/api.py`
- Tabla `quotes`: `kyo/quotes/infrastructure/repository.py`,
  `kyo/shared/infrastructure/database.py`
- UI: `web/simulator.jsx`
