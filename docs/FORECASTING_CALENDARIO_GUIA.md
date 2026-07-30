# Forecasting: Calendario de Operaciones

Guía de producto, matemática y datos para diseñar o evolucionar la experiencia
del **Calendario** de KYO. Su pregunta central es:

> Para cada cliente y día hábil, ¿cuál es la probabilidad de que opere ese día?

No predice el precio de USD/PEN ni confirma que existirá una operación. Ordena
una cartera comercial según patrones observados de operación, para que la mesa
priorice contactos y preparación de cotizaciones.

## Resultado que entrega

Para una fecha concreta, el motor devuelve candidatos ordenados por
`probability` (0–0.99), junto con:

- CU y nombre del cliente;
- dirección esperada (`Compra` o `Venta`), producto y ticket estimado;
- explicación legible (`insight`), intensidad de señal y etiqueta de cadencia;
- para el export auditable: las 12 variables, ambos modelos y el ranking diario.

La probabilidad se calcula **por día**, no como una probabilidad acumulada de
la semana o del mes. Las vistas semanal y mensual son agrupaciones visuales de
esas estimaciones diarias.

## Flujo completo

```text
Operaciones históricas limpias
        │
        ├─ una fila de entrenamiento por (cliente, día hábil)
        │  etiqueta: 1 si operó ese día; 0 si no
        │
        ├─ 12 features construidas solo con datos anteriores a ese día
        │
        ├─ Logistic Regression ─────┐
        │                            ├─ promedio 50/50 → P(opera hoy)
        └─ Gradient Boosting ───────┘
                                     │
                                     ├─ umbral configurable para mostrar candidatos
                                     ├─ ranking por fecha
                                     └─ insight, dirección, producto y monto esperado
```

La separación temporal es importante: al calcular la predicción para el día
`d`, solo se usan operaciones con fecha `< d`. Es un modelo **causal**: no se
filtra información de una operación futura hacia el pasado.

## Universo y elegibilidad

- Solo se puntúan días hábiles de lunes a viernes.
- Un cliente necesita al menos una operación anterior al día evaluado para
  recibir features.
- Para el Calendario de la aplicación, se excluyen clientes cuya última
  operación sea anterior a cinco meses; la función general usa seis meses por
  defecto. Esto evita poblar la agenda con clientes dormidos hace mucho.
- Para entrenar un modelo real, se requieren al menos 120 filas de
  cliente-día y ambas clases (días con y sin operación). Si no se alcanza ese
  mínimo, se activa el modo heurístico.

## Construcción del dataset de entrenamiento

Para cada cliente se generan días hábiles entre su primera y última operación.
La etiqueta es:

\[
y_{c,d}=\begin{cases}
1 & \text{si el cliente } c \text{ operó en el día } d\\
0 & \text{si no operó en } d
\end{cases}
\]

Los días sin operación son mucho más numerosos que los positivos. Para no
entrenar un clasificador que simplemente responda “no opera”, se seleccionan
aleatoriamente como máximo dos negativos por positivo (`NEG_RATIO = 2`). Si el
dataset supera 8,000 filas, se reduce de forma estratificada manteniendo la
proporción de clases.

El primer día de operación de cada cliente no se usa como ejemplo entrenable:
todavía no existe historial previo desde el que calcular recencia o cadencia.

## Las 12 variables predictoras

| Variable | Qué representa | Intuición de negocio |
| --- | --- | --- |
| `days_since_last` | Días desde la última operación; tope 180 | Recencia. |
| `ops_7d` | Operaciones en los siete días previos | Actividad inmediata. |
| `ops_30d` | Operaciones en los 30 días previos | Ritmo mensual reciente. |
| `ops_90d` | Operaciones en los 90 días previos | Ritmo estructural. |
| `dow_rate` | Fracción histórica de operaciones que cae en el día de semana evaluado | Preferencia por lunes, martes, etc. |
| `month_end` | 1 si el día es 25 o posterior; 0 en otro caso | Efecto de cierre de mes. |
| `avg_gap_days` | Promedio de días entre operaciones previas; tope 90 | Cadencia personal del cliente. |
| `ops_so_far` | Número de fechas operadas conocidas; tope 500 | Tamaño del historial. |
| `log_avg_volume` | \(\log(1+\text{ticket promedio})\) | Escala monetaria sin dejar que tickets extremos dominen. |
| `cadence_due` | Cercanía al siguiente múltiplo de su cadencia | “Hoy le toca” sin fijar reglas semanales o mensuales. |
| `dom_rate` | Fracción de operaciones cerca del mismo día del mes (±2 días) | Patrón de fecha de mes. |
| `wom_dow_rate` | Fracción en la misma semana-del-mes y día-de-semana | Patrón calendario más específico. |

Para `dow_rate`, los siete valores se calculan como:

\[
\text{dow\_rate}(k)=\frac{\#\{\text{operaciones históricas en día }k\}}{\#\{\text{operaciones históricas}\}}
\]

Los fines de semana tienen `dow_rate = 0` y no son candidatos del Calendario.

## La señal estrella: `cadence_due`

Esta feature detecta si el tiempo desde la última operación coincide con la
cadencia aprendida del cliente. Sean:

- \(s\): `days_since_last`;
- \(g\): `avg_gap_days`, limitado a un mínimo de 1;
- \(\tau = \max(2, 0.18g)\): tolerancia en días.

El cálculo es:

\[
m = \max(1, \operatorname{round}(s/g))
\]

\[
t = m \cdot g
\]

\[
\text{aligned}=\exp\left[-\left(\frac{s-t}{\tau}\right)^2\right]
\]

\[
\text{maturity}=\min(1,s/g)
\]

\[
\boxed{\text{cadence\_due}=\operatorname{clip}(\text{aligned}\cdot\text{maturity},0,1)}
\]

`round` encuentra el múltiplo de cadencia **más cercano**: para una cadencia
de 14 días, la campana tiene picos alrededor de 14, 28, 42, … días. La
gaussiana hace que la señal caiga suavemente al alejarse de esos picos. La
madurez impide el falso positivo del día cero: aunque 0 es múltiplo de la
cadencia, acabar de operar no implica que deba volver a hacerlo hoy.

Ejemplo: si \(g=14\), entonces \(\tau=2.52\). En el día 14, `cadence_due` es
1.0 aproximadamente; en el día 7 la madurez es 0.5 pero la alineación está
lejos del pico; en el día 28 reaparece otro pico. Así captura periodicidad sin
hardcodear “lunes”, “quincena” o “fin de mes”.

La etiqueta que se muestra al usuario solo traduce el promedio para lectura:
semanal (≤9 días), quincenal (≤20), mensual (≤45), bimensual (≤75) o
esporádico. La predicción utiliza el valor numérico, no la etiqueta.

## Modelos y probabilidad final

Cuando hay historial suficiente se entrenan dos modelos sobre las mismas 12
variables:

1. **Regresión logística**, con estandarización, `class_weight="balanced"` y
   máximo 400 iteraciones. Aporta una relación más estable y legible entre
   señales y probabilidad.
2. **Gradient Boosting Classifier**, con 40 árboles iniciales, profundidad 3,
   `learning_rate = 0.08` y `subsample = 0.9`. En reentrenamientos incrementales
   conserva el booster y añade 12 árboles.

Cada uno devuelve una probabilidad de clase positiva:

\[
p_{LR}=P(y=1\mid x;\text{LogReg}),\qquad
p_{GB}=P(y=1\mid x;\text{Gradient Boosting})
\]

La salida es un ensemble de peso igual:

\[
\boxed{p_{ensemble}=0.5p_{LR}+0.5p_{GB}}
\]

Finalmente se limita a \([0,0.99]\) para el payload de interfaz. No significa
certeza: es una estimación de priorización comercial basada en el libro cargado.

### Fallback con historial insuficiente

Si no hay un modelo entrenable, se utiliza una fórmula reproducible:

\[
\text{monthly}=\min(\text{ops\_30d}/22,1)
\]

\[
\text{recency}=e^{-0.7\cdot\text{days\_since\_last}/\max(\text{avg\_gap\_days},1)}
\]

\[
p=\operatorname{clip}_{[0.02,0.96]}\left(
0.42\cdot\text{monthly}
+0.30\cdot\text{recency}\cdot\text{dow\_rate}\cdot5
+0.20\cdot\text{cadence\_due}
+0.08\cdot\min(3\cdot\text{dom\_rate},1)
\right)
\]

La UI debe identificar este estado como **modo heurístico**, no presentarlo
como aprendizaje estadístico completo.

## Agregación de horizontes y ranking

Para la vista “hoy”, se usa directamente \(p_d\). Para una ventana de varios
días hábiles, se asume independencia como aproximación y se calcula:

\[
P(\text{opera al menos una vez en la ventana})=1-\prod_d(1-p_d)
\]

El ranking del Calendario por fecha ordena por `prob_ensemble` de mayor a menor.
Un umbral, por defecto 0.50, define qué clientes se muestran en la vista
compacta; el export detallado conserva todas las parejas cliente×día elegibles.

El `score` de la lista featured combina probabilidad e impacto aproximado:

\[
\text{impact}=\frac{\log(1+\text{volumen promedio})}{16}
\]

\[
\text{score}=p\left(0.6+0.4\cdot\min(\text{impact},1)\right)
\]

## Variables comerciales derivadas

- **Dirección esperada:** Compra por defecto; pasa a Venta si más de 50% de las
  últimas 15 operaciones son ventas.
- **Producto esperado:** moda del producto de las últimas 15 operaciones;
  Spot por defecto.
- **Monto esperado:** mediana de volumen de esas últimas 15 operaciones. La
  mediana evita que una operación excepcional distorsione la tarjeta.
- **Hora probable:** histograma de horas históricas. Si las fechas no traen
  hora útil, se omite esta señal.

## Explicabilidad: el `insight`

La explicación no intenta descomponer internamente los árboles. Resume señales
observables: día dominante (frecuencia ≥30%), alta recurrencia (`ops_30d ≥ 4`),
cadencia en punto (`cadence_due ≥ 0.72`), patrón de día de mes (`dom_rate ≥
0.25`), recencia, inactividad frente a patrón histórico y fin de mes.

Clasificación visual sugerida:

| Señal | Condición típica |
| --- | --- |
| `fuerte` | Coincide un día de semana dominante, alta recurrencia mensual o cadencia en punto. |
| `media` | Existe una razón clara, pero no una condición fuerte. |
| `debil` | Menos de tres operaciones o no se identifica patrón. |

La explicación debe acompañar la probabilidad, nunca sustituirla ni prometer
una operación.

## Contratos API y diseño de estados

- `GET /api/featured/calendar?view=week|month&date=YYYY-MM-DD&threshold=0.5`:
  devuelve clientes por día y aplica el filtro de recencia de cinco meses.
- `GET /api/featured/client?cu=...&view=week|month&date=YYYY-MM-DD`:
  calendario de un cliente elegido; no aplica umbral ni filtro de recencia.
- Export detallado: una fila por cliente×día con `operacion_real`, las 12
  features, `prob_logreg`, `prob_gradient_boosting`, `prob_ensemble`,
  `ranking_fecha` y `modelo_usado`.

Estados que el diseño debe distinguir:

1. Datos ausentes: no se puede construir el calendario.
2. Modo heurístico: hay datos, pero insuficientes para entrenar.
3. Modelo entrenado: mostrar fecha de entrenamiento si está disponible.
4. Día hábil sin candidatos sobre el umbral: no equivale a que nadie operará.
5. Historial insuficiente de un cliente: no mostrar explicaciones inventadas.

## Límites de interpretación

- No usa información futura para una fecha evaluada.
- No incorpora eventos macro, feriados locales, llamadas comerciales ni
  operaciones rechazadas, salvo que se añadan explícitamente como features.
- Los negativos se submuestrean: la probabilidad es útil para priorizar dentro
  de la cartera, no una frecuencia poblacional calibrada para reportes externos.
- La independencia entre días al agregar semana/mes es una simplificación.
- Un historial pequeño o irregular debe comunicarse como señal débil.

## Referencias de implementación

- Motor: `kyo/forecasting/application/service.py`
- API: `kyo/forecasting/presentation/api.py`
- Pruebas de causalidad y export: `tests/test_calendar_model_export.py`
