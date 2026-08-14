# Diccionario de tablas ingeridas por Human Edge / KYO

Este documento describe las tablas externas que la aplicación acepta, cómo interpreta sus columnas y qué reglas aplica antes de usarlas. El foco principal es el detalle de operaciones de **Banca Empresa, Banca Corpo, Banca Institucional y Banca Negocio**.

> En este documento, “tabla” significa una tabla de entrada en CSV o una hoja de Excel. Para los Excel, la aplicación lee solamente la primera hoja del libro.

## 1. Mapa general de entradas

| Entrada | Formato | Uso en la aplicación | Persistencia |
|---|---|---|---|
| Detalle de operaciones — Banca Empresa | CSV / Excel | Dataset activo, perfiles, pricing, calendario y reportes | Archivo activo en disco; datos procesados en memoria |
| Detalle de operaciones — Banca Corpo | CSV / Excel | Igual que Banca Empresa | Archivo activo en disco; datos procesados en memoria |
| Detalle de operaciones — Banca Institucional | CSV / Excel | Igual que Banca Empresa | Archivo activo en disco; datos procesados en memoria |
| Detalle de operaciones — Banca Negocio | CSV / Excel | Igual que Banca Empresa | Archivo activo en disco; datos procesados en memoria |
| Detalle de operaciones — Real Estate | CSV / Excel | Perfil independiente; identifica por CU y presenta Grupo Económico como cliente principal | Archivo activo propio del perfil Real Estate |
| Detalle Empresa / Corporativa genérico | CSV / Excel | Compatibilidad con el layout reducido histórico | Archivo activo en disco; datos procesados en memoria |
| Cotizaciones rechazadas | CSV / Excel | Entrenamiento y análisis de aceptación | Tabla SQLite `quotes` |
| Barras intradía USD/PEN | CSV / Excel | Volatilidad realizada y modelo HAR-RV | Tabla SQLite `market_intraday_bars` |
| Metas mensuales — Banca Negocio | CSV / Excel | Reporte FX y reconciliación por ejecutivo | Archivo binario en `report_targets` |
| Avance por grupos — Empresa/Corporativa | Excel / CSV | Reporte FX y reconciliación por grupo/ejecutivo | Archivo binario en `report_targets` |

La pantalla de consolidación reconoce también el layout Real Estate, pero lo conserva como un tipo de cartera independiente. Homologa varios archivos, agrega `tipo_cartera` y `archivo_origen`, elimina duplicados exactos y entrega un libro consolidado que también puede activarse directamente cuando solo contiene detalles de operaciones.

Real Estate aparece como perfil propio en el login y exige cargar su detalle específico antes de entrar. `CODUNICO` se normaliza como `cu` para relacionar cada operación con su registro; `GRUPO ECONOMICO` pasa a ser el `nombre_cliente` principal y `CLIENTE` se conserva como `cliente_legal`, porque representa la sociedad o proyecto operativo. Su jerarquía es `Trader / Sectorista → Grupo Económico → Cliente / Proyecto`, y `SECTORISTA` ocupa tanto `trader` como `ejecutivo`.

## 2. Contrato común del detalle de operaciones

Los cuatro archivos bancarios representan una fila por operación FX ejecutada. Después de leer el archivo, la aplicación traduce los encabezados a un vocabulario común.

| Campo canónico | Encabezados de origen usuales | Tipo entendido | Interpretación |
|---|---|---|---|
| `fecha_laboral` | Fecha Laboral, Fecha, FecLaboral | fecha | Fecha efectiva/laboral de la operación |
| `cu` | CU, Código Único, CodUnico | texto de 10 dígitos | Identificador único del cliente; se completa con ceros a la izquierda |
| `nombre_cliente` | Nombre Cliente, Cliente, NomCClie | texto | Razón social o nombre del cliente |
| `producto` | Producto, Tipo Transacción | categoría | Producto FX; TRADING se interpreta como Spot |
| `moneda` | Moneda | categoría | Par/divisa; actualmente se normaliza a EUR/PEN si contiene EUR y a USD/PEN en los demás casos |
| `tipo_ope` | Tipo Ope, Tipo Op | categoría | Dirección de la operación: Compra o Venta |
| `rof` | ROF, ROF PEN, ROF (PEN), ROF S/, ROF SOLES, ROF TOTAL, R.O.F., UTILIDAD, UTILIDAD (PEN) | número (PEN) | Resultado/ingreso financiero de la operación, **siempre en soles**. Es el numerador de la relación canónica del proyecto: `ROF_PEN = volumen_usd × spread / 10.000` |
| `volumen_div` | Volumen DIV | número | Monto expresado en la divisa de la operación |
| `volumen_usd` | Volumen USD, Monto USD | número | Nocional equivalente en USD; debe ser mayor que cero |
| `spread` | Spread | número | Spread observado de la operación, usado por pricing y perfiles. En USD/PEN se toma tal cual del libro; en divisas se recalcula desde ROF (ver regla 12) |
| `usd_pen` | USD/PEN, TC, Tipo de Cambio | número | Tipo de cambio de referencia USD/PEN |
| `div_usd` | DIV/USD | número | Tipo de cambio de referencia divisa/USD |
| `usd_pen_tr` | USD/PENTR | número | Tipo de cambio USD/PEN transado |
| `div_usd_tr` | DIV/USDTR | número | Tipo de cambio divisa/USD transado |
| `canal` | Canal | texto normalizado | Canal comercial. Solo se conservan operaciones de Mesa de Dinero/MD |
| `canal_atencion` | Canal de Atención | texto | Canal alternativo; también puede acreditar que la fila pertenece a Mesa de Dinero |
| `doc_ruc` | DOC / RUC, DOC/RUC, RUC | texto | Documento tributario o de identidad del cliente |
| `cod_murex` | Cód Murex, Cod Murex | texto | Identificador de la operación en Murex |
| `cod_told` | Cód Told, Cod Told | texto | Identificador de la operación en Told |
| `ticket` | Ticket | texto | Ticket o referencia transaccional |
| `trader` | Trader, Trader Cartera Actual, Trader de la Cartera Actual | texto | Trader/mesa responsable según el layout |
| `cartera` | Nivel 1, Cartera, Cartera Actual | texto | Agrupación principal de cartera |
| `level2` | Nivel 2, Level 2 | texto | Segundo nivel de segmentación |
| `level3` | Nivel 3 | texto | Tercer nivel de segmentación |
| `ejecutivo` | Ejecutivo, Sectorista | texto | Ejecutivo o sectorista comercial responsable |
| `structure` | Structure | texto | Estructura organizacional proveniente del origen |
| `typology_group` | TYPOLOGY_GROUP, Typology Group | texto | Clasificación tipológica propia de Corpo |
| `oficina` | OFICINA | texto | Oficina de origen, propia de Institucional |
| `num_ope` | Num Ope | texto | Número operativo, propio de Negocio |
| `fecha_cam` | Fecha CAM | fecha/texto | Fecha registrada por CAM, propia de Negocio |
| `hora` | Hora | hora/texto | Hora de la operación, propia de Negocio |

### Campos mínimos realmente exigidos por el pipeline

El normalizador marca como ausentes estos campos canónicos si no puede encontrarlos:

- `fecha_laboral`
- `cu`
- `volumen_usd`
- `spread`
- `canal`

Además, una fila se elimina si no tiene fecha válida, no tiene CU o su `volumen_usd` no es mayor que cero. Aunque el resto de columnas aporta contexto importante, hoy no todas se validan como obligatorias antes de entrenar o presentar resultados.

## 3. Banca Empresa — 25 columnas

### Estructura física esperada

| Pos. | Columna de origen | Campo canónico | Qué entiendo |
|---:|---|---|---|
| 1 | Fecha Laboral | `fecha_laboral` | Fecha de ejecución |
| 2 | CU | `cu` | Cliente único |
| 3 | Nombre Cliente | `nombre_cliente` | Razón social |
| 4 | Producto | `producto` | Spot, Forward, Swap u otro producto |
| 5 | Moneda | `moneda` | Divisa/par operado |
| 6 | Tipo Ope | `tipo_ope` | Compra o venta |
| 7 | ROF | `rof` | Resultado financiero |
| 8 | Volumen DIV | `volumen_div` | Monto en divisa |
| 9 | Volumen USD | `volumen_usd` | Nocional USD |
| 10 | Spread | `spread` | Spread observado |
| 11 | USD/PEN | `usd_pen` | TC USD/PEN de referencia |
| 12 | DIV/USD | `div_usd` | TC divisa/USD de referencia |
| 13 | USD/PENTR | `usd_pen_tr` | TC USD/PEN transado |
| 14 | DIV/USDTR | `div_usd_tr` | TC divisa/USD transado |
| 15 | Canal | `canal` | Canal de ejecución; debe identificar MD |
| 16 | DOC / RUC | `doc_ruc` | Documento del cliente |
| 17 | Cód Murex | `cod_murex` | Referencia Murex |
| 18 | Cód Told | `cod_told` | Referencia Told |
| 19 | Ticket | `ticket` | Ticket transaccional |
| 20 | Trader de la Cartera Actual | `trader` | Trader asignado a la cartera |
| 21 | Nivel 1 | `cartera` | Cartera/grupo principal |
| 22 | Nivel 2 | `level2` | Segmentación secundaria |
| 23 | Nivel 3 | `level3` | Segmentación terciaria |
| 24 | Ejecutivo | `ejecutivo` | Ejecutivo responsable |
| 25 | Structure | `structure` | Estructura organizacional |

La detección automática reconoce Empresa por la combinación de `Trader de la Cartera Actual`, `Nivel 3` y `Ejecutivo`. El layout genérico de Empresa/Corporativa de 11 columnas se considera una variante histórica reducida, no el layout oficial completo.

## 4. Banca Corpo — 25 columnas

Las primeras 19 columnas coinciden con Empresa, desde `Fecha Laboral` hasta `Ticket`. Las seis columnas finales cambian:

| Pos. | Columna de origen | Campo canónico | Qué entiendo |
|---:|---|---|---|
| 20 | Nivel 1 | `cartera` | Cartera/grupo principal |
| 21 | Nivel 2 | `level2` | Segmentación secundaria |
| 22 | SECTORISTA | `ejecutivo` | Responsable comercial |
| 23 | STRUCTURE | `structure` | Estructura organizacional |
| 24 | TYPOLOGY_GROUP | `typology_group` | Tipología/grupo corporativo |
| 25 | Trader Cartera Actual | `trader` | Trader asignado a la cartera |

La detección automática se apoya especialmente en `TYPOLOGY_GROUP`, junto con `SECTORISTA` y `Trader Cartera Actual`. La diferencia semántica clave frente a Empresa es que Corpo denomina al responsable comercial **Sectorista** y agrega una clasificación tipológica.

## 5. Banca Institucional — 23 columnas

### Estructura física esperada

| Pos. | Columna de origen | Campo canónico | Qué entiendo |
|---:|---|---|---|
| 1–15 | Campos comunes hasta Canal | campos comunes | Mismo significado que Empresa/Corpo |
| 16 | OFICINA | `oficina` | Oficina responsable/origen |
| 17 | Cód Murex | `cod_murex` | Referencia Murex |
| 18 | Cód Told | `cod_told` | Referencia Told |
| 19 | Ticket | `ticket` | Ticket transaccional |
| 20 | Nivel 1 | `cartera` | Cartera o grupo institucional |
| 21 | Nivel 2 | `level2` | Segmentación secundaria |
| 22 | Sectorista | `ejecutivo` y luego `trader` | Responsable institucional usado por la app como trader cuando no existe otro trader |
| 23 | STRUCTURE | `structure` | Estructura organizacional |

La detección requiere la combinación `OFICINA` + `Sectorista` + `STRUCTURE`. El comportamiento especial más importante es que el `Sectorista` alimenta `ejecutivo`; si el archivo no trae un trader separado, también se copia a `trader`. Por eso, en este dominio la app interpreta al sectorista como la identidad operativa principal para los análisis que esperan un trader.

## 6. Banca Negocio — 27 columnas

### Estructura física esperada

| Pos. | Columna de origen | Campo canónico | Qué entiendo |
|---:|---|---|---|
| 1 | Fecha Laboral | `fecha_laboral` | Fecha de ejecución |
| 2 | Nombre Cliente | `nombre_cliente` | Razón social/nombre |
| 3 | DOC / RUC | `doc_ruc` | Documento del cliente |
| 4 | CU | `cu` | Cliente único |
| 5 | Moneda | `moneda` | Divisa/par |
| 6 | Tipo Ope | `tipo_ope` | Compra o venta |
| 7 | Canal | `canal` | Canal principal |
| 8 | Canal de Atención | `canal_atencion` | Canal alternativo usado también para identificar MD |
| 9 | Ticket | `ticket` | Ticket transaccional |
| 10 | Spread | `spread` | Spread observado |
| 11 | Volumen USD | `volumen_usd` | Nocional USD |
| 12 | ROF | `rof` | Resultado financiero |
| 13 | USD/PEN | `usd_pen` | TC USD/PEN de referencia |
| 14 | USD/PENTR | `usd_pen_tr` | TC USD/PEN transado |
| 15 | DIV/USD | `div_usd` | TC divisa/USD de referencia |
| 16 | DIV/USDTR | `div_usd_tr` | TC divisa/USD transado |
| 17 | Volumen DIV | `volumen_div` | Monto en divisa |
| 18 | Trader | `trader` | Trader responsable |
| 19 | Nivel 1 | `cartera` | Cartera principal |
| 20 | Nivel 2 | `level2` | Zona/segmentación secundaria |
| 21 | Nivel 3 | `level3` | Subzona/segmentación terciaria |
| 22 | Ejecutivo | `ejecutivo` | Ejecutivo comercial |
| 23 | Cód Murex | `cod_murex` | Referencia Murex |
| 24 | Num Ope | `num_ope` | Número operativo |
| 25 | Fecha CAM | `fecha_cam` | Fecha CAM |
| 26 | Hora | `hora` | Hora de ejecución |
| 27 | Tipo Transacción | `producto` | Producto; `TRADING` se normaliza a Spot |

Este layout se distingue por marcadores como `DOC / RUC`, `Fecha CAM`, `Cód Murex`, `Num Ope`, `Tipo Transacción` y los tres niveles. Para aprobar la detección automática necesita una coincidencia suficiente con la firma de 27 columnas y al menos uno de sus marcadores únicos.

En Negocio una fila se conserva si **Canal** o **Canal de Atención** identifica Mesa de Dinero. Por ejemplo, `Canal = CE` puede mantenerse si `Canal de Atención = MESA DE DINERO`; el campo final `canal` queda normalizado como `Mesa de dinero`.

## 7. Empresa / Corporativa genérico — 11 columnas

Formato histórico mínimo que la aplicación sigue aceptando:

`Fecha Laboral`, `CU`, `Nombre Cliente`, `Producto`, `Moneda`, `Tipo Ope`, `Volumen USD`, `Spread`, `Canal`, `Ticket`, `Trader`.

No contiene ROF, jerarquías de cartera, ejecutivo ni identificadores de sistemas. Puede alimentar el pipeline principal, pero reduce la riqueza de perfiles, segmentación y reportes.

## 8. Reglas comunes de limpieza e interpretación

1. **Lectura:** CSV admite `,`, `;`, tab o `|`, y codificaciones UTF-8, Latin-1 o CP1252. Excel usa la primera hoja.
2. **Encabezados:** se ignoran mayúsculas, acentos y espacios repetidos al detectar los esquemas y aliases.
3. **Columnas duplicadas:** al cargar Excel se conserva la primera columna física duplicada. Si varios encabezados terminan en el mismo nombre canónico, se conserva el que tenga más datos no nulos.
4. **Canal MD:** se aceptan `MD`, valores que contienen el token MD y textos que contienen `MESA DE DINERO`. Las demás filas se descartan.
5. **CU:** se convierte a texto de 10 dígitos; por ejemplo, `60657` se vuelve `0000060657`.
6. **Fechas:** acepta formatos ISO y formatos día/mes/año; las fechas inválidas se eliminan.
7. **Productos:** Spot/FX Spot → Spot; Forward/FX Forward → Forward; Swap → Swap; TRADING → Spot. OPCIONES, IRS y NDF se excluyen del dataset.
8. **Moneda:** EUR se lleva a `EUR/PEN`; cualquier otro valor, incluso vacío, termina actualmente en `USD/PEN`.
9. **Texto corrupto conocido:** se corrigen ciertos caracteres dañados del export en nombre de cliente, cartera y ejecutivo.
10. **Dataset activo:** una nueva carga reemplaza el archivo activo. La bitácora registra metadatos, pero no guarda una versión restaurable de cada archivo.
11. **Importes en texto:** las cifras (`ROF`, `Volumen USD`, `Volumen DIV`, `Spread`, tipos de cambio) se leen aunque el export las entregue como texto: se toleran símbolo de moneda (`S/ 1,116.00`), separador de miles en convención US (`1,116.00`) o ES (`1.116,00`), espacio como separador y negativos contables entre paréntesis (`(150)` → −150). Sólo se reinterpretan las celdas que la lectura estándar descarta, así que un `3.750` sigue valiendo 3.75 y nunca se confunde con una agrupación de miles. Si una celda tiene contenido y aun así no se puede numerizar, la carga lo avisa en las advertencias en vez de perder el importe en silencio.
12. **Spread efectivo:** en operaciones **USD/PEN** manda la columna `Spread` del libro en las cuatro bancas; ya viene en la unidad canónica del proyecto (ROF PEN por USD ×10.000) y no se recalcula. En **divisas** esa columna está en la convención del par y no es comparable entre monedas, así que `spread` se recalcula como `ROF / Volumen USD × 10.000`; si el ROF de esa fila es negativo o vacío, la fila queda sin spread en lugar de reutilizar el valor del libro. El valor original siempre se conserva en `spread_source` y el recálculo en `spread_bps_economic`, ambos para auditoría.
13. **Universo del perfil de cliente y del Cotizador:** se conserva íntegro lo que caiga en los canales seleccionados —USD/PEN **y** divisas— y se le suman las operaciones en divisas del canal `OA`, que es la mesa operativa de esas filas en el detalle Empresa. Recortar la selección a USD/PEN borraba del perfil el ROF, las cotizaciones y la actividad de cada divisa operada por Mesa, y dejaba sin historial a los clientes que solo operan divisas.
14. **ROF ausente:** si el libro no trae una columna ROF reconocible, o la celda viene vacía, el campo viaja como nulo y las vistas muestran `—` (o reconstruyen el margen con `volumen_usd × spread / 10.000`). Nunca se rellena con `0`, porque `S/ 0` se confunde con un margen cero real. La ausencia de la columna se avisa en las advertencias de la carga.

## 9. Cotizaciones rechazadas

Una fila representa una cotización que no terminó como operación aceptada.

| Columna de entrada | Destino | Interpretación |
|---|---|---|
| Fecha | `fecha` | Fecha de la cotización |
| Hora | — | Figura en la plantilla, pero el importador actual no la persiste |
| CU | `cu` | Cliente; obligatorio para conservar la fila |
| Nombre Cliente | `cliente` | Nombre del cliente |
| Producto | `producto` | Producto cotizado |
| Moneda | `moneda` | Par/divisa |
| Tipo Ope | `tipo` | Compra o venta |
| Spread Cotizado | `spread` | Spread ofrecido |
| Estado | `estado` | Estado; por defecto `Rechazada` |
| Motivo Rechazo | `motivo_rechazo` | Razón declarada |
| Spread Competidor | `spread_competidor` | Nivel ofrecido por competidor |
| Contraoferta | `contraoferta` | Nivel propuesto por el cliente |
| Volumen USD | `volumen_usd` | Nocional cotizado |
| Trader | `trader` | Trader responsable |
| Notas | `notas` | Contexto libre |

El importador etiqueta estas filas con `source = upload_rechazos` y las inserta/actualiza en `quotes`. Se usan para recalibrar el modelo de probabilidad de aceptación. La columna `Hora` aparece en la plantilla/UI, pero hoy no forma parte del mapeo del importador.

## 10. Barras intradía USD/PEN

Una fila representa una barra temporal, idealmente de un minuto.

| Campo canónico | Encabezados aceptados | Obligatorio | Interpretación |
|---|---|---:|---|
| `ts` | datetime, date time, timestamp, fecha hora, index, ts, bar time, period; o DATE + TIME | Sí | Fecha y hora de la barra |
| `close` | close, PX_LAST, last, last price, precio, value, mid, px close | Sí | Precio de cierre/último precio |
| `open` | open, PX_OPEN, first | No | Apertura |
| `high` | high, PX_HIGH, max | No | Máximo |
| `low` | low, PX_LOW, min | No | Mínimo |

Solo se aceptan cierres entre 1.5 y 8.0 para evitar pares o unidades equivocadas. Se eliminan timestamps duplicados conservando el último valor. El archivo debe tener al menos 30 barras válidas. En SQLite, `(pair, ts)` es la llave primaria, por lo que volver a subir una ventana solapada actualiza sin duplicar.

## 11. Tablas de metas para Reporte FX

### 11.1 Banca Negocio — mensual por ejecutivo

| Columna | Campo canónico | Interpretación |
|---|---|---|
| AÑO / ANIO | `year` | Año del resultado/meta |
| Mes | `month` | Mes numérico o nombre en español |
| Meta | `target` | Meta de ROF del ejecutivo |
| ROF | `official_rof` | ROF oficial alcanzado |
| MONTO USD / MONTO USD formateado | `official_volume` | Volumen oficial del periodo |
| Avance | `reported_progress` | Porcentaje de avance informado |
| nombres / nombre / ejecutivo | `executive` | Ejecutivo al que pertenece la fila |

La tabla se agrupa por año, mes y ejecutivo. Meta, ROF y volumen se suman; el avance reportado se promedia.

### 11.2 Empresa / Corporativa — avance acumulado por grupos

| Columna | Campo canónico | Interpretación |
|---|---|---|
| Level1 / Level 1 / Grupo | `group` | Grupo o cartera principal |
| Level2 / Level 2 / Ejecutivo | `executive` | Ejecutivo o detalle del grupo |
| Meta | `target` | Meta acumulada |
| ROF | `official_rof` | ROF acumulado oficial |
| Avance | `reported_progress` | Avance informado |

El motor reconoce filas de ejecutivo, totales de grupo (`Level2 = TOTAL`) y total general (`Level1 = TOTAL`). Recalcula `ROF / Meta` y avisa cuando la suma del detalle difiere del total oficial por más de 1 unidad.

Hoy Reporte FX ofrece estas dos modalidades de metas: **Banca Negocio mensual** y **Empresa/Corporativa por grupos**. No existen todavía layouts de metas específicos para Corpo o Institucional; sus operaciones sí entran al dataset común, pero el archivo auxiliar de metas debe usar uno de esos dos contratos.

## 12. Tablas internas relacionadas

Estas tablas SQLite no son archivos que el usuario suba directamente, pero son destinos o metadatos del proceso:

| Tabla | Finalidad |
|---|---|
| `quotes` | Cotizaciones manuales, creadas por IA o importadas como rechazadas |
| `chats` | Conversaciones/notas asociadas a clientes |
| `client_overrides` | Correcciones manuales persistentes de nombre, sector y segmento por CU |
| `upload_history` | Bitácora de cargas de transacciones, rechazadas e intradía |
| `report_targets` | Contenido original de los archivos de metas usados por Reporte FX |
| `market_intraday_bars` | Barras OHLC intradía por par y timestamp |

Las hojas `01_Operaciones`, `02_Features_Operacion`, `03_Features_Cliente`, etc. del archivo `kyo_dataset_compilado.xlsx` son **salidas derivadas**, no tablas que la aplicación ingiera para reconstruir su estado.

## 13. Observaciones y brechas detectadas

- El selector de esquema valida los layouts oficiales, pero el pipeline principal homologa por encabezados, no por la posición física. El orden documentado coincide con las plantillas oficiales y con el exportador de calendario.
- La UI muestra las cuatro bancas; la detección automática también las contempla.
- El `schema_hint` elegido queda registrado como esquema efectivo, pero los roles especiales se aplican con base en el esquema detectado. Esto es particularmente relevante para Institucional.
- `Hora` de cotizaciones rechazadas está anunciada en la plantilla, pero se ignora al importar.
- La normalización de moneda colapsa cualquier moneda no EUR a USD/PEN; si se requieren otros cruces, esta regla tendría que ampliarse.
- Las operaciones ejecutadas del archivo activo no se copian a `quotes`; viajan en memoria y por los endpoints de operaciones. Esto evita duplicarlas en cada arranque.

## 14. Fuentes de verdad en el código

- Layouts y plantillas: `kyo/operations/presentation/api.py` y `web/datasources.jsx`
- Alias canónicos: `kyo/operations/domain/catalog.py`
- Detección y limpieza: `kyo/operations/application/clean.py`
- Lectura CSV/Excel: `kyo/operations/application/ingest.py`
- Layouts posicionales del exportador: `tools/calendar_model_export/export_calendar_model.py`
- Rechazadas: `kyo/quotes/application/rejected_import.py`
- Barras intradía: `kyo/market/application/intraday.py`
- Metas de Reporte FX: `kyo/reports/domain/engine.py`
- Persistencia: `kyo/shared/infrastructure/database.py`
