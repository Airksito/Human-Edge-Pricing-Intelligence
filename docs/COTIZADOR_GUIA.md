# Cotizador: Guía de Lógica, Matemática y Diseño

Este documento describe el Cotizador de KYO para diseño y evolución de producto.
La herramienta ayuda a elegir un spread en puntos básicos (bps) para una oferta
FX, equilibrando aceptación probable, ingreso esperado, relación comercial y
condiciones de mercado.

> No fija un precio ejecutable ni reemplaza el criterio de mesa. Produce una
> recomendación explicable a partir de histórico, proxies de cliente y régimen
> de volatilidad.

## Qué resuelve

Dados un cliente, volumen, producto y spread propuesto, el motor responde:

1. ¿Qué probabilidad aproximada tiene el cliente de aceptar?
2. ¿Cuál es el ingreso esperado de esa oferta?
3. ¿Qué spreads candidatos ofrecen mejor balance entre ingreso y conversión?
4. ¿Cuál es un nivel conservador, recomendado y agresivo?
5. ¿Qué riesgo introduce para la relación y qué contrapropuesta podría surgir?

```text
Histórico de cotizaciones/operaciones ──┐
Perfil del cliente ─────────────────────┼─ benchmark de spread
Régimen de volatilidad ─────────────────┘          │
                                                     ├─ probabilidad de aceptación
Oferta: monto, producto, spread ────────────────────┤
                                                     ├─ escenarios discretos
                                                     └─ recomendación y drivers para UI
```

## Unidades fundamentales

Un punto básico equivale a 0.01%:

\[
1\ \text{bp}=0.0001
\]

Por ello, si una operación de monto \(A\) tiene spread \(s\) bps, el ingreso
bruto máximo teórico es:

\[
\text{Ingreso bruto}=A\cdot\frac{s}{10{,}000}
\]

Ejemplo: USD 1,000,000 a 20 bps equivale a USD 2,000 antes de considerar la
probabilidad de que la operación sea aceptada.

## Benchmark: el punto de referencia

El benchmark no es un número por cliente: es una **función del monto cotizado**.
El mismo cliente tiene un precio de referencia más ancho para un ticket de
5,000 USD que para uno de 500,000. La correlación entre log-spread y log-volumen
en el libro es −0.61, así que ignorar el monto era el error más grande del
cálculo anterior.

\[
B(\text{monto}) = \exp\!\big(\text{base} + b \cdot (\ln \text{monto} - \ln \text{ref})\big)
\]

donde `base` es la **mediana ponderada** del log-spread del cliente y `b` su
elasticidad al tamaño de ticket. La ponderación aplica un decay exponencial con
vida media de 6 meses medido contra la última operación del propio cliente: la
historia reciente pesa más, pero la antigua no se descarta (una operación de
hace 18 meses conserva peso 0.125, no cero).

La elasticidad `b` se encoge hacia el valor del libro (−0.229) según cuántos
datos tenga el cliente: `b = (n·b_propia + 10·b_pool) / (n + 10)`. Un cliente
necesita ≥8 operaciones y ≥4 volúmenes distintos para que su propia pendiente
sea estimable; sin eso no hay variación de la cual estimarla.

La cascada de degradación, en orden:

| Escalón | Condición | `benchmark_source` |
| --- | --- | --- |
| 1 | Índice con elasticidad propia | `cliente_ajustado` |
| 2 | Índice con elasticidad del libro (≥3 operaciones) | `cliente_pool` |
| 3 | Mediana plana del cliente | `cliente_mediana` |
| 4 | Mediana de la cartera | `cartera` |
| 5 | 20 bps | `fallback_default` |

La etiqueta `modelo_rf` ya no existe. Nunca fue cierta: el `RandomForest` jamás
fijó el precio, el número salía de una mediana plana por cliente. El bosque se
conserva solo como diagnóstico.

La prima de volatilidad `volPremiumBps` se suma **una vez** al escalón que gane.
El principio es que, bajo volatilidad elevada, el precio histórico puede ser
demasiado estrecho para la mesa actual.

\[
B_{ajustado}=B_{histórico}+\text{prima de volatilidad (bps)}
\]

El spread propuesto \(S\) se compara con el benchmark mediante:

\[
\Delta=S-B_{ajustado}
\]

Un \(\Delta>0\) es una cotización más ancha para el cliente y tiende a reducir
la aceptación. Uno negativo sacrifica margen pero puede elevarla.

## Modelo de benchmark histórico (cuando hay datos suficientes)

El benchmark puede provenir de un `RandomForestRegressor` entrenado sobre
spreads históricos. La variable objetivo es el spread observado; no es una
probabilidad de aceptación, porque los rechazos no están disponibles en la
fuente.

Variables categóricas:

- producto, moneda, tipo de operación, canal y trader.

Variables numéricas relevantes:

- volumen y `log_volumen_usd`, USD/PEN y divisa;
- mes, día de semana, fin de mes y complejidad del producto;
- transacciones, spread y volumen promedio del cliente;
- diversidad de producto, proxies de relación, sofisticación, negociación,
  urgencia y sensibilidad al precio;
- promedios móviles de spread/volumen, operaciones acumuladas y días desde la
  transacción anterior.

El pipeline aplica imputación (moda en categóricas, mediana en numéricas),
one-hot encoding en categorías y un Random Forest de 100 árboles, profundidad
máxima 12, mínimo dos muestras por hoja y 80% de variables por partición.

Las operaciones de los últimos tres meses pesan tres veces más:

\[
w_i=\begin{cases}
3 & \text{si la operación está en los últimos tres meses}\\
1 & \text{en otro caso}
\end{cases}
\]

La validación es temporal (último 20%) cuando hay fechas suficientes; si no,
es aleatoria. Se reportan MAE y \(R^2\). Cuando el \(R^2\) es bajo, el
pronóstico se ancla parcialmente a la mediana cliente/cartera:

\[
\hat{s}_{final}=w\hat{s}_{RF}+(1-w)s_{ancla}
\]

donde \(w\) sube con la calidad del \(R^2\): 1.00 si ≥0.5, 0.75 si ≥0.2,
0.50 si ≥0, y 0.35 si es negativo. Si no hay suficientes filas, clientes o
productos, el sistema usa directamente la mediana disponible.

## Probabilidad de aceptación

La aceptación parte de una función de negocio explícita. La heurística base
comienza en 0.55 y suma o resta ajustes, acotados al rango 5%–95%.

Cuando existen cotizaciones etiquetadas (aceptadas/ejecutadas y rechazadas),
la probabilidad se calibra con datos: modo ML (regresión logística) con ≥60
etiquetas, modo heurística-calibrada (elasticidad global + ajuste por cliente)
con ≥15, y la heurística base sin datos suficientes. La calibración se dispara
automáticamente al subir el detalle de operaciones o cotizaciones rechazadas.
La respuesta de la API indica la procedencia en `acceptance_source` y
`benchmark_source`.

Definiciones:

- \(P_s\): proxy de sensibilidad al precio;
- \(U\): proxy de urgencia;
- \(R\): profundidad de relación;
- \(N\): proxy de negociación;
- \(Q\): sofisticación;
- \(T\): número de transacciones;
- \(M\): mediana histórica propia, cuando existe;
- \(\Delta_{mercado}\): ajuste por régimen de mercado.

Para una oferta por encima del benchmark (\(\Delta>0\)):

\[
p=0.55
-0.015\Delta\frac{P_s}{3}
-0.025\max(N-3,0)
-\mathbf{1}_{producto\ complejo}\cdot0.01Q
\]

Para una oferta al benchmark o más competitiva (\(\Delta\le0\)):

\[
p=0.55+\min(0.01|\Delta|,0.15)
\]

Si existe mediana propia y el precio la excede, se descuenta además:

\[
-0.008(S-M)\frac{P_s}{3}
\]

En ambos casos se incorporan los efectos positivos de urgencia y relación,
penalidad por poca historia y el contexto de mercado:

\[
p\leftarrow p+0.014U+0.012R-0.05\mathbf{1}_{T<5}+\Delta_{mercado}
\]

\[
\boxed{P(\text{aceptación})=\operatorname{clip}(p,0.05,0.95)}
\]

Los proxies usan una escala aproximada 1–5. Si un perfil no trae una variable,
el motor emplea 3.0 por defecto (valor neutral), excepto transacciones cuyo
default es 0.

### Ajuste por contexto de mercado

El contexto se toma de la volatilidad realizada y pronosticada cuando existe;
un valor enviado explícitamente por la interfaz tiene prioridad. Las reglas son:

| Contexto | Ajuste |
| --- | --- |
| Estable | 0 |
| Alta volatilidad | −0.06 si sofisticación o sensibilidad ≥3.5; +0.03 si relación ≥3.5 |
| Volátil | −0.03 si sensibilidad ≥3.5; +0.02 si urgencia ≥3.5 |
| Especulativo | −0.08 si el segmento es oportunista y el spread supera el benchmark |

Producto complejo incluye tokens como forward, swap, opción, NDF, cobertura o
hedge. La complejidad solo añade penalidad cuando el spread está por encima del
benchmark.

La banda de lectura visual es:

- Alta: \(p\ge0.70\)
- Media: \(0.40\le p<0.70\)
- Baja: \(p<0.40\)

## Ingreso esperado y curva de escenarios

Para cada spread candidato \(s\), el motor calcula:

\[
\boxed{ER(s)=A\cdot\frac{s}{10{,}000}\cdot p(s)}
\]

El ingreso esperado reconoce que subir el spread aumenta ingreso unitario, pero
normalmente reduce aceptación. La interfaz no debe optimizar solo margen ni
solo conversión: la curva expresa precisamente ese trade-off.

La grilla de spreads candidatos ya no es fija: se adapta al cliente. Cuando
existe una banda reciente, usa los cuantiles 15%–85% ponderados por recencia y
condicionados al ticket; así acompaña a un cliente que se está abriendo sin
arrastrar la parte baja de un régimen antiguo. Con suficiente historial pero
sin banda se deriva del rango observado; con poco historial usa múltiplos del
benchmark (0.5×–2.5×). Sin perfil ni benchmark se usa la grilla por defecto
5, 10, …, 80 bps.

Todo candidato se redondea al **bps entero** más cercano: es la unidad en que
cotiza la mesa y también la máxima resolución de la grilla. No se agrupa a
pasos más gruesos (5, 25, 250…); agrupar clavaba el recomendado en múltiplos y
restaba precisión justo en el rango donde más se cotiza — un cliente de
90–160 bps solo podía recibir múltiplos de 5. El entero ya evita la precisión
falsa (3487.5) sin ese costo.

El mínimo histórico válido del cliente y el techo de cordura se aplican
**después** de redondear. Por eso ninguna alternativa cotizable queda por
debajo de un spread que ya fue cobrado al cliente.

El techo global pasó de 400 a 10,000 bps: es un control de errores de captura
(el p99 real del libro es 6,830), no una política de precio. El techo efectivo
lo fija cada cliente vía `max_spread + σ`.

Cada fila trae spread, probabilidad, banda de probabilidad, ingreso esperado,
riesgo de rechazo (`1 - p`), riesgo relacional y si excede el máximo histórico
del cliente.

## Cómo se elige el spread recomendado

Los tres precios salen de una sola curva de aceptación; el benchmark es una
referencia para construirla, no un piso rígido que pueda forzar un precio con
baja probabilidad de cierre.

\[
Piso=\arg\min_s |p(s)-0.85|
\]

El **Mínimo cobrable (Piso)** es el escenario más cercano a 85% de aceptación.
Desde ese punto, el **Recomendado** maximiza ingreso esperado manteniendo una
probabilidad conservadora de cierre de al menos 66%:

\[
\boxed{s^*=\arg\max_{s\ge Piso,\;p(s)\ge0.66} ER(s)}
\]

`ER` ya incorpora una vez la probabilidad; multiplicarla de nuevo sesgaba la
recomendación. El **Máximo cobrable (Techo)** es el spread más alto de la curva
que todavía conserva al menos 60% de aceptación. Si una grilla incompleta no
cruza los umbrales, se usa el punto de mayor aceptación disponible y se fuerza
siempre `Piso <= Recomendado <= Techo`.

Las alternativas de UI se extraen de la curva:

- **Mínimo cobrable (Piso):** precio de alta aceptación, objetivo 85%.
- **Recomendado:** mayor ROF esperado con aceptación mínima de 66%.
- **Máximo cobrable (Techo):** mayor precio aún cobrable, aceptación mínima 60%.

La API expone los nombres `minimumChargeable`, `recommended` y
`maximumChargeable`. `conservative` y `aggressive` se conservan como alias de
compatibilidad para integraciones anteriores.

## Tendencia del cliente (solo lectura)

La respuesta incluye `trend`: hacia dónde se mueve el precio del cliente. Se
mide sobre el residuo ya limpio del efecto ticket, porque sin residualizar un
cliente que empezó a operar montos más chicos parecería estar abriéndose cuando
en realidad no movió su precio.

La dirección solo se declara si supera una puerta de significancia
(\(|t|\ge2\)); en otro caso se reporta `estable`. Sin esa puerta prácticamente
ningún cliente saldría estable (solo el 2.9% en la prueba cruda). Con menos de
8 operaciones o menos de 3 meses de historia se reporta `sin_datos`.

La conversión a bps por mes usa la forma exacta
\(\exp(\text{base})\cdot(\exp(\text{pendiente})-1)\), no la linealización de
primer orden: en el p99 de las pendientes observadas la aproximación se
equivoca un 17.4%.

**La tendencia nunca entra al cálculo del precio.** Es una señal de lectura
para la mesa, y siempre se muestra junto a su nivel de confianza (alta ≥20
operaciones, media ≥8, baja en otro caso) para que no se lea como proyección.

### Oportunidad de Forward para Banca Empresa

Cuando el perfil activo es **Banca Empresa**, el Cotizador convierte una
compresión fuerte y estadísticamente confiable en una recomendación comercial
de Forward. La señal aparece si la tendencia es `cerrándose`, su confianza es
media o alta y la caída mensual alcanza simultáneamente 1 bp y 8% del benchmark
del cliente. Los umbrales viven en `settings.py` para poder calibrarlos.

La recomendación propone cotizar un Forward para asegurar las condiciones de
cobertura; no cambia el spread recomendado, no selecciona el producto de forma
automática y no se muestra para otros perfiles de banca. Si la cotización ya es
un Forward, la señal refuerza el cierre en lugar de proponer un cambio.

En el **Cotizador**, la oportunidad se presenta como una tarjeta dentro del
resultado de la simulación. En **Clientes**, Banca Empresa dispone además de la
columna/tag `Oportunidad Forward`, un filtro con/sin oportunidad, un rango de
compresión en bps/mes, ordenamiento, exportación y una vista guardada inicial.
La columna y esos controles no se renderizan para otros perfiles de banca.

El Cotizador no solicita una urgencia de ejecución manual. La recomendación se
calcula con la oferta, el histórico y el contexto disponible, de forma uniforme
para todos los perfiles.

## Riesgo relacional, decisión y contrapropuesta

Riesgo relacional para un escenario:

- Bajo si `spread ≤ benchmark`.
- Alto si relación ≥3.8 y el exceso sobre benchmark es >30%.
- Medio si el exceso es >50%.
- Bajo en los demás casos.

La decisión resumida de la interfaz es:

| Probabilidad | Estado |
| --- | --- |
| ≥0.66 | Acepta |
| 0.40–0.659 | Negocia |
| <0.40 | Rechaza |

La contrapropuesta es una heurística de conversación, no una predicción
estadística: si el estado es Negocia, se muestra probabilidad 0.55; en otros
casos 0.22. El precio sugerido descuenta una concesión limitada a 0.5–5 bps,
dependiente de cuánto excede la oferta al benchmark y del proxy de negociación.

## Campos relevantes para interfaz

La respuesta de `/api/pricing/simulate` incluye, entre otros:

- `probability`, `likelihood` y `marketContext`;
- `benchmark`, `recommendation` y `scenarios`;
- `result.recommended`, `conservative`, `aggressive`;
- `result.expRevenue`, `maxRevenue` y `recRevenue`;
- `result.decision`, `counteroffer`, `relationshipRisk`, `confidence`;
- `result.drivers`: historial, sensibilidad al precio, relación y benchmark;
- `vol`: régimen, volatilidad, prima en bps y, si existe, pronóstico quant.

El endpoint `/api/pricing/curve` devuelve los escenarios y benchmark sin
necesidad de simular una oferta concreta.

## Recomendaciones de diseño

1. Mostrar **benchmark**, spread propuesto y recomendado en la misma escala
   (bps), claramente diferenciados.
2. Visualizar la curva `spread → probabilidad` y `spread → ingreso esperado`;
   sus máximos pueden no coincidir.
3. Separar “probabilidad de aceptación” de “benchmark histórico”. Son modelos
   conceptualmente distintos.
4. Mostrar contexto de volatilidad y prima aplicada para que el usuario
   entienda por qué cambió el precio de referencia.
5. Señalar cuando hay poco historial (`total_transactions < 5`) y cuando el
   benchmark viene de cartera/fallback en vez de historia propia.
6. Tratar la recomendación como apoyo de decisión, no como precio automático.

## Límites y mensajes responsables

- El Random Forest predice un benchmark histórico de spread, no aceptación.
- La aceptación se calibra con las cotizaciones rechazadas capturadas cuando
  hay suficientes; sin ellas, cae a reglas transparentes.
- Los proxies de relación, urgencia o sensibilidad dependen de la calidad del
  perfil del cliente; faltantes se tratan como neutralidad, no como evidencia.
- La volatilidad ajusta benchmark y probabilidad, pero no sustituye límites de
  riesgo ni aprobación humana.
- Ingreso esperado no equivale a P&L realizado ni considera todos los costos.

## Referencias de implementación

- Reglas de aceptación y escenarios: `kyo/pricing/domain/service.py`
- Benchmark Random Forest: `kyo/pricing/application/model.py`
- API, volatilidad y adaptación para UI: `kyo/pricing/presentation/api.py`
