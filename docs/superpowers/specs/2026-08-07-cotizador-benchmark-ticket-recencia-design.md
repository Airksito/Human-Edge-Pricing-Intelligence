# Benchmark del Cotizador: techo por cliente, condicionamiento por ticket y recencia — Diseño

Fecha: 2026-08-07
Contexto: KYO2 · dominio de pricing FX (USD/PEN)

## Problema

El benchmark es el eje del Cotizador: todo el motor gira alrededor del gap
`Δ = spread propuesto − benchmark`. Si el benchmark está mal, la probabilidad de
aceptación, el ingreso esperado, el score y las tres anclas (piso / recomendado /
techo) heredan el error. El análisis sobre datos reales
(`data/kyo_dataset_compilado.xlsx`, 14,321 operaciones, 785 clientes,
Ene 2025 → Jun 2026) identificó tres defectos concretos.

### 1. El techo global de 400 bps colapsa la grilla para el 22% de los clientes

La unidad del spread se verificó con la identidad ROF del propio sistema
(`rof = spread × volumen_usd / 10000`): el ratio implícito/declarado es
exactamente 1.0 en todos los percentiles, de modo que **el spread real está en
bps**. La distribución real del libro es:

| p10 | p50 | p90 | p99 |
| --- | --- | --- | --- |
| 60 bps | 400 bps | 3,240 bps | 6,830 bps |

`SPREAD_CEIL_BPS = 400` (`kyo/settings.py:45`) clampea el **50.17%** de las
operaciones. `_round_grid` (`kyo/pricing/domain/constants.py:10`) recorta cada
candidato a `[3, 400]`, así que para los clientes de rango alto la grilla entera
se deduplica a un único punto:

```
319 clientes con >= 8 tx evaluados
 71 con grilla colapsada a <= 2 puntos  = 22.3%

cu=465799   hist=[3480, 7250]  bench=5040  ->  grilla = (400.0,)
cu=549311   hist=[1350, 5523]  bench=1840  ->  grilla = (400.0,)
```

Para ese segmento el motor no recomienda: devuelve 400 bps siempre, contra un
benchmark de 5,040. El techo fue calibrado para el segmento mayorista y rompe
silenciosamente al segmento de ticket chico, que es 68% de las operaciones
(9,729 / 14,321).

### 2. El benchmark ignora el tamaño del ticket, que es la señal más fuerte

```
corr(log spread, log volumen) = -0.608

vol <10k      n=9,729   spread p50 = 840 bps
vol 10k-100k  n=3,955   spread p50 = 130 bps
vol 100k-1M   n=  527   spread p50 = 110 bps
vol >1M       n=    6   spread p50 =  60 bps
```

`_median_lookup` (`kyo/pricing/application/model.py:153`) es
`df.groupby("cu")["spread"].median()` sobre todos los tickets del cliente.
Cotizar USD 5,000 y USD 500,000 al mismo cliente devuelve el mismo benchmark,
cuando la realidad difiere en un orden de magnitud.

### 3. No existe ponderación temporal en la ruta que fija el precio

Un `grep` de `DateOffset`, `Timedelta`, `LOOKBACK` y `fecha_laboral >=` sobre
`kyo/operations/` devuelve cero resultados. Todos los agregados por cliente
(`median_spread`, `min_spread`, `max_spread`, `spread_std` en
`kyo/operations/application/features.py:111-115`) cubren el histórico completo
sin descuento. `rolling_avg_spread_by_client` (`features.py:45`) es
`expanding().mean()` — media acumulada, no ventana móvil.

Existe ponderación de recencia en tres lugares, y **ninguno llega al precio**:

- El `RandomForestRegressor` pesa x3 los últimos 3 meses
  (`kyo/pricing/application/model.py:140`), pero `predict_spread()`
  (`model.py:108`) **nunca se llama** — verificado con `grep`: cero invocaciones
  en todo el repositorio. Los únicos `.predict(` del proyecto son la evaluación
  interna de MAE/R² y el que vive dentro de esa función muerta.
- `build_client_activity` calcula `spreadMin3m / Avg3m / Max3m`
  (`kyo/clients/domain/activity.py:118`), pero solo alimenta la pantalla.
- El rango del slider prioriza los últimos 3 meses
  (`web/simulator.jsx:155`), pero solo dibuja la barra.

Como consecuencia, `_benchmark_source` etiqueta el valor como `"modelo_rf"`
(`kyo/pricing/presentation/api.py:95`) cuando en realidad es una mediana plana.
La etiqueta aparece en la UI y en el Excel exportado, y promete algo que no
ocurre.

## Evidencia cuantitativa

Test out-of-sample sobre 143 clientes con >= 25 transacciones: se ajusta con el
primer 60% del historial de cada cliente y se evalúa contra el 40% restante.
Métrica: MAE del log-spread.

| Configuración | MAE | Ganancia |
| --- | --- | --- |
| Actual (mediana plana) | 0.6683 | — |
| + ticket con shrinkage | 0.5781 | **+13.5%** |
| + decay vida media 12M | 0.5748 | +1.0% |
| + decay vida media 6M | 0.5605 | **+3.4%** |
| + decay vida media 3M | 0.5608 | +3.4% (satura) |

El decay satura en 6 meses: 3M no aporta nada adicional y descarta más historia,
12M captura solo un tercio del beneficio.

### La tendencia explícita no aporta sobre el decay

Los clientes efectivamente se abren y se cierran — 53% con pendiente positiva,
44% negativa. Pero una vez que el benchmark incorpora ticket y decay, un término
de tendencia explícito **empeora** la predicción:

| Tratamiento de la tendencia | MAE |
| --- | --- |
| Sin tendencia (λ=0) | **0.3112** |
| Fijo λ=0.4 | 0.3121 |
| Adaptativo λ=n/(n+15) | 0.3445 |
| Adaptativo por significancia | 0.3429 |
| Tendencia completa (λ=1) | 0.4168 |

La razón es que **la mediana ponderada por recencia ya sigue al cliente que se
mueve**: el término de pendiente repite esa información con más varianza. Una
medición previa que sugería +3% para la tendencia estaba tomada contra una base
sin decay; con decay adentro la ganancia se absorbe.

Tampoco hay asimetría explotable entre direcciones:

```
abriéndose (n=80): persistencia +0.123
cerrándose (n=63): persistencia +0.069
```

**Decisión**: la tendencia se calcula y se muestra al trader como contexto
direccional, pero **no modifica el precio**.

### Densidad de datos (restricción de alcance)

```
mediana de transacciones por cliente:  4
clientes con >= 8 tx:   319 / 785  = 40.6%
clientes con >= 20 tx:  183 / 785  = 23.3%
```

La mayoría de clientes nunca alcanzará elasticidad propia ni tendencia
significativa. El diseño degrada explícitamente para ellos.

## Objetivo

Un benchmark correcto de punta a punta: que ningún cliente quede sin grilla, que
el monto cotizado influya en el precio de referencia, que la historia reciente
pese más que la antigua, y que la mesa vea la dirección en que se mueve cada
cliente — sin inventar precisión que los datos no respaldan.

## No objetivos

- Conectar el `RandomForestRegressor` al precio. Queda como diagnóstico. Es una
  decisión de producto aparte que cambia visiblemente el comportamiento del
  motor y merece su propia comparación contra el actual.
- Modificar la función objetivo del recomendador (`score = ER · (0.5 + 0.5p)`)
  ni los multiplicadores de prudencia.
- Añadir recencia al modelo de aceptación (`acceptance.py`). Es una mejora real
  y pendiente, pero independiente: se mide sobre la tabla `quotes`, no sobre el
  libro de operaciones.

## Arquitectura

### El cambio conceptual

El benchmark deja de ser **un escalar por cliente** y pasa a ser **una función
del monto cotizado**:

```
antes:  client_median_lookup[cu]        -> 412.0
ahora:  benchmark_for(index, cu, monto) -> 380.0  (monto = 50,000)
                                        -> 610.0  (monto =  5,000)
```

Todo lo que hoy asume "un número por cliente" debe aceptar el monto.

### Módulo nuevo

`kyo/pricing/application/benchmark.py` — capa de aplicación, igual que
`model.py` y `acceptance.py`, porque ajusta parámetros sobre DataFrames. El
dominio permanece puro y `tests/test_architecture.py` sigue pasando sin
modificarse.

```python
build_benchmark_index(clean_df) -> dict         # una vez por pipeline
benchmark_for(index, cu, amount_usd) -> float | None
client_trend(index, cu) -> dict                 # señal de display
```

El índice guarda por cliente: `base`, `elasticity`, `ref_log_vol`, `n`,
`span_months` y el bloque de tendencia. Es un dict serializable — sin objetos
sklearn — de modo que cabe en `app_state` y en el export.

`client_trend` vive en el mismo módulo porque comparte la residualización por
ticket con el benchmark; separarlos duplicaría esa lógica.

### Flujo de datos

```
_background_phase (orchestrator)
  |- train_spread_benchmark_model(tx, prof)   [sin cambios - solo diagnóstico]
  |- build_benchmark_index(clean.df)          <- NUEVO
  |     `- app_state.benchmark_index
  `- _refit_acceptance()                      [consume benchmark_index]

/api/pricing/simulate
  |- benchmark_for(index, cu, amount_usd) + prima_vol
  |- spread_candidates(profile, bench)        [techo relativo al cliente]
  |- recommend_spread / generate_spread_scenarios   [sin cambios]
  `- client_trend(index, cu) -> response["trend"]
```

### Cambios de firma

| Punto | Cambio |
| --- | --- |
| `api.py:88` `_get_benchmark(cu)` | `_get_benchmark(cu, amount_usd)` |
| `acceptance.py:52` `_bench_for(cu, lookup, ...)` | recibe el índice y el `volumen_usd` de cada quote |
| `kyo/shared/application/state.py` | nuevo campo `benchmark_index`, limpiado en el reset |

### Código muerto a retirar

`predict_spread()` (`model.py:108-128`) se elimina: nunca se invoca y contiene
el anclaje por R² que jamás corre, lo que confunde a quien lee el módulo.
`client_median_lookup` **se conserva** como escalón de fallback del nuevo índice.

## Algoritmos

### 1. Grilla y techo relativos al cliente

Dos correcciones sobre `_round_grid` (`kyo/pricing/domain/constants.py:10`):

**Paso adaptativo.** Hoy redondea siempre a 0.5 bps. Con un rango de 3,800 bps
eso produce `3487.5` — precisión falsa. El paso se elige como el mayor paso
"redondo" que no colapse puntos:

```python
STEPS = (0.5, 1, 2.5, 5, 10, 25, 50, 100, 250, 500, 1000)
raw   = span / (n - 1)
step  = mayor s en STEPS con s <= raw
```

La condición es `s <= raw`. Elegir `s >= raw` colapsa 13 candidatos en 7.

**Orden de las operaciones.** Piso y techo se aplican **después** de redondear,
no antes. Al revés, un cliente con `lo=3` y paso 1000 genera un candidato de
`0 bps`, que viola el piso.

`SPREAD_CEIL_BPS: 400 -> 10000`, degradado a control de errores de captura (el
p99 real es 6,830). El techo efectivo lo fija el cliente vía `max_spread + σ`,
lógica que ya existe en `spread_candidates`.

Resultado verificado sobre los 319 perfiles reales con >= 8 tx: **0 grillas
colapsadas** (antes 71), mediana y p10 de **13 puntos** por grilla, cero
candidatos bajo el piso, cero sobre el techo.

### 2. Benchmark ponderado y condicionado

**Filas que entran al índice.** Se replica el `quote_mask` que ya usa
`kyo/clients/domain/activity.py:84`, para que el benchmark cubra exactamente el
mismo universo que la UI lista: `moneda == "USD/PEN"`, `spread` no nulo y
distinto de cero, `volumen_usd > 0` y `fecha_laboral` válida. Agregar sobre otro
universo mezclaría escalas (EUR/PEN, spreads de 0 bps).

Por cliente, sobre esas filas:

```
w_i   = 0.5 ^ (antigüedad_meses_i / BENCH_HALFLIFE_MONTHS)
base  = mediana_ponderada( log spread_i , w_i )
ref   = mediana_ponderada( log volumen_i , w_i )
b_i   = pendiente OLS de log spread ~ log volumen  dentro del cliente
b     = (n·b_i + K·b_pool) / (n + K)               K = BENCH_SHRINK_K
```

```
benchmark(cu, monto) = exp( base + b · (log monto − ref) )
```

donde `antigüedad_meses_i = (fecha_max_del_cliente − fecha_i) / 30.4`, de modo
que la operación más reciente de cada cliente pesa 1.0.

**Definición de mediana ponderada** (el peso no es una frecuencia, así que hay
que fijar la convención): se ordenan los valores ascendentemente, se acumulan
los pesos normalizados y se toma el primer valor cuyo peso acumulado alcanza
0.5. Sin interpolación entre valores adyacentes.

**Condición de computabilidad de `b_i`**: requiere `n >= BENCH_MIN_TX_ELASTICITY`
**y** al menos 4 valores distintos de `volumen_usd`. Un cliente que siempre opera
el mismo ticket no tiene variación de la cual estimar pendiente. Si no se cumple,
`b_i` queda indefinida y se usa `b = b_pool` directamente (escalón 2 de la
cascada).

**`b_pool = −0.229`, no `−0.277`.** La elasticidad transversal de todo el libro
es −0.277, pero está inflada por composición: los clientes chicos operan tickets
chicos *y* pagan spreads anchos, dos efectos distintos. La elasticidad
within-client con efecto fijo es −0.229. Usar la transversal sobre-corrige:
+6.1% frente a +7.7% de mejora out-of-sample. Es una trampa fácil de
reintroducir y debe quedar documentada en el código.

### 3. Tendencia (solo display)

Se mide sobre el residuo ya limpio del efecto ticket. Sin residualizar, un
cliente que empezó a operar tickets más chicos parecería estar "abriéndose":

```
resid_i = log spread_i − b·(log volumen_i − ref)
slope   = OLS ponderado de resid_i sobre meses_relativos, pesos w_i
```

Clasificación con puerta de significancia:

```
n < TREND_MIN_TX  o  span < TREND_MIN_SPAN_MONTHS   ->  "sin_datos"
|t| < TREND_MIN_TSTAT                               ->  "estable"
slope > 0                                           ->  "abriéndose"
slope < 0                                           ->  "cerrándose"
```

donde `span = (fecha_max − fecha_min) / 30.4` dentro del cliente y
`t = |slope| / se(slope)`, con `se` el error estándar ponderado de la pendiente.

La puerta `|t| >= 2` evita que casi todos los clientes aparezcan con tendencia:
en el test crudo sin puerta, solo 2.9% salía "estable".

**Conversión a unidades de mesa.** `slope` está en log-espacio por mes; el
trader necesita bps por mes. Se usa la conversión **exacta**, no la
linealización de primer orden:

```
bps_per_month = exp(base) · (exp(slope) − 1)
```

La aproximación `exp(base)·slope` no es aceptable aquí: sobre los datos reales
solo el 82.4% de las pendientes cae bajo 0.1/mes (p90 = 0.135, p99 = 0.313,
máx = 0.510), y en p99 la linealización se equivoca un 17.4%. La forma exacta
cuesta lo mismo de calcular.

Se reporta redondeada a 0.1 bps y acompañada siempre del nivel `confidence`, de
modo que no se lea como una proyección exacta.

Se expone como `response["trend"]` con `direction`, `bps_per_month`, `months`,
`n_ops` y `confidence`. **Nunca entra al cálculo del precio.**

`confidence` se deriva de la densidad, con los mismos cortes que usa
`data_confidence` en `kyo/operations/application/profile.py:72`:
`alta` si `n >= 20`, `media` si `n >= 8`, `baja` en otro caso.

## Constantes nuevas

```python
# kyo/settings.py
BENCH_HALFLIFE_MONTHS   = 6.0     # decay del benchmark
BENCH_ELASTICITY_POOL   = -0.229  # within-client, NO la transversal (-0.277)
BENCH_SHRINK_K          = 10.0
BENCH_MIN_TX_INDEX      = 3       # mínimo para entrar al índice (escalón 2)
BENCH_MIN_TX_ELASTICITY = 8       # mínimo para estimar elasticidad propia
TREND_MIN_TX            = 8
TREND_MIN_SPAN_MONTHS   = 3.0
TREND_MIN_TSTAT         = 2.0
SPREAD_CEIL_BPS         = 10000.0 # antes 400.0
```

## Cascada de degradación

| Escalón | Condición | `benchmark_source` |
| --- | --- | --- |
| 1 | Índice con elasticidad propia: `n >= BENCH_MIN_TX_ELASTICITY` y >= 4 volúmenes distintos | `cliente_ajustado` |
| 2 | Índice con elasticidad pooled: `BENCH_MIN_TX_INDEX <= n` sin cumplir el escalón 1 | `cliente_pool` |
| 3 | `client_median_lookup` (mediana plana actual) | `cliente_mediana` |
| 4 | Mediana ponderada de cartera | `cartera` |
| 5 | 20.0 bps | `fallback_default` |

Esto retira la etiqueta `modelo_rf`, que hoy es falsa. Es un cambio visible en
la UI y en la celda "Fuente benchmark" del Excel
(`kyo/pricing/application/export.py:159`); ambos deben actualizarse.

**Efecto secundario deseado**: como el benchmark ahora sale de un solo punto, la
prima de volatilidad se aplica una vez y de forma uniforme. Hoy se suma al
lookup y a la mediana de cartera pero no a `profile.median_spread`
(`api.py:143-148`), de modo que el escalón equivalente quedaba sin prima.

## Manejo de errores

Mismo principio que `acceptance.py`: `build_benchmark_index` envuelto en
`try/except`, devuelve `{}` ante cualquier fallo. `benchmark_for` devuelve
`None` ante la menor duda, y la cascada existente de `service._benchmark` toma
el control. **El peor caso es exactamente el comportamiento actual**; nunca se
propaga una excepción al trader.

## Interfaz

- Chip de tendencia en `web/simulator.jsx`, junto al panel de spreads 3M
  existente. Formato: `↗ abriéndose +2.1 bps/mes · 8 meses · confianza media`.
- Nuevas etiquetas de `benchmark_source` en UI y Excel.
- Filas de tendencia en la sección "3. Resultado y recomendación" del workbook.

## Plan de pruebas

TDD: las pruebas se escriben antes de la implementación.

### `tests/test_pricing_benchmark.py` (nuevo)

1. Índice vacío o con datos basura devuelve `{}` sin lanzar excepción.
2. **Recencia**: dos clientes con los mismos spreads pero fechas distintas — el
   de spreads bajos recientes obtiene `base` menor.
3. **Ticket**: `benchmark_for(cu, 5_000) > benchmark_for(cu, 500_000)` para un
   cliente con elasticidad negativa.
4. **Shrinkage**: un cliente con n=3 recibe la elasticidad pooled; uno con n=100
   recibe aproximadamente la propia.
5. **Tendencia**: cliente plano devuelve `estable`; uno que se abre de forma
   consistente devuelve `abriéndose`; uno con n=5 devuelve `sin_datos`.
6. **Regresión clave**: cliente con spread constante pero tickets decrecientes
   devuelve `estable`, **no** `abriéndose`. Es el error que la residualización
   por ticket existe para prevenir.
7. **Mediana ponderada**: con pesos iguales coincide con la mediana simple; con
   un peso dominante devuelve el valor de esa observación. Fija la convención
   sin interpolación.
8. **Conversión de tendencia**: para `slope = 0.3` la salida usa
   `exp(base)·(exp(slope) − 1)` y no `exp(base)·slope`; ambas difieren en más de
   10% a esa magnitud, así que el test las distingue.

### `tests/test_pricing_candidates.py` (extender)

9. Cliente de rango alto (3,480–7,250) obtiene 13 candidatos distintos, ninguno
   pegado a 400.
10. Ningún candidato queda bajo `SPREAD_FLOOR_BPS` tras redondear.
11. Cliente de rango bajo (8–24) conserva el carácter de su grilla.
12. Selección de paso: se cumple `s <= raw`, nunca `s >= raw`.

Los casos 10 y 12 son regresiones de defectos detectados en el prototipo durante
el diseño; van al spec para que la implementación no los reintroduzca.

### Integración

13. `/api/pricing/simulate` con dos montos distintos y el mismo `cu` devuelve
    benchmarks distintos.
14. `tests/test_architecture.py` sigue pasando sin modificarse.
15. Sin `benchmark_index` en `app_state`, el comportamiento es idéntico al
    actual.

## Riesgos y mitigaciones

| Riesgo | Mitigación |
| --- | --- |
| Los precios cambian visiblemente para el 22% de clientes hoy colapsados | Es el objetivo del cambio, pero conviene una comparación antes/después por cliente antes de desplegar a mesa |
| `b_pool` se recalibra con un libro distinto y deja de valer −0.229 | Constante en `settings.py` con comentario que documenta cómo se derivó (efecto fijo within-client) |
| Clientes con rango patológico (ej. 20–7,090 bps) generan grillas de saltos enormes | Aceptado: la grilla refleja un cliente genuinamente disperso. La señal de baja confianza en la UI lo cubre |
| El decay descarta historia útil para clientes de baja frecuencia | La vida media de 6 meses pondera, no filtra: una operación de hace 18 meses conserva peso 0.125, no cero |

## Referencias de implementación

- Grilla y políticas de dominio: `kyo/pricing/domain/constants.py`
- Benchmark nuevo: `kyo/pricing/application/benchmark.py` (nuevo)
- Benchmark actual y RF: `kyo/pricing/application/model.py`
- API y adaptación para UI: `kyo/pricing/presentation/api.py`
- Orquestación del pipeline: `kyo/operations/application/orchestrator.py`
- Guía de producto a actualizar tras implementar: `docs/COTIZADOR_GUIA.md`
