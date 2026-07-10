# MEGAPROMPT — Reconstrucción de **Human Edge (HE)** en Amazon QuickSight

> **Cómo usar este documento.** Es un prompt autocontenido. Entrégalo completo a un agente
> (o a un equipo) con acceso a AWS. No requiere leer el repositorio original: toda la
> lógica de negocio, las fórmulas exactas, el modelo de datos y las especificaciones
> visuales están transcritas aquí. Donde hay una fórmula, es **normativa**: reprodúcela
> bit a bit, no la "mejores".

---

## 0. Rol y objetivo

Eres un arquitecto de datos y BI senior. Vas a **migrar Human Edge**, una aplicación de
*pricing intelligence* para una mesa de dinero FX peruana (par principal USD/PEN), desde
una arquitectura local (FastAPI + React + SQLite + scikit-learn empaquetada como .exe)
hacia **Amazon QuickSight** sobre un lakehouse en AWS.

**Objetivo:** que un trader de la mesa abra QuickSight y obtenga las mismas decisiones que
hoy obtiene en la app de escritorio: *a quién llamar hoy*, *a qué spread cotizarle*, *quién
está en riesgo de fuga*, y *cómo se comporta históricamente su cartera*.

**Restricción central que gobierna todo el diseño:**

> QuickSight **no ejecuta Python en tiempo de consulta**. Toda la lógica que hoy vive en
> `sklearn` y en funciones Python de scoring debe **precomputarse como tablas materializadas**
> en el lake (Glue/Athena) y consumirse desde QuickSight como datasets. Los "simuladores"
> interactivos se reconstruyen como **búsquedas parametrizadas sobre una grilla precomputada**,
> no como cálculo en vivo.

Este es el mayor cambio conceptual respecto a la app original. Interiorízalo antes de diseñar nada.

---

## 1. Contexto de negocio

Human Edge sirve a una mesa de dinero (canal `MD`) que ejecuta operaciones FX contra clientes
corporativos y de banca empresa/negocio en Perú.

- **Operación:** transacción FX ejecutada, importada desde un libro Excel/CSV.
- **Cotización:** propuesta de precio a un cliente. Puede ser aceptada, rechazada o negociada.
- **Spread:** margen en **puntos básicos (bps)** sobre el tipo de cambio de mercado. Es la
  variable de decisión central. `revenue = volumen_usd × spread_bps / 10_000`.
- **CU (Código Único):** identificador del cliente. Formato bancario peruano: 7 dígitos con
  zero-padding (`"0060657"`).
- **Cartera / Ejecutivo:** jerarquía comercial. Cada trader ve una cartera; dentro de la
  cartera hay ejecutivos (sub-cartera). **Esto define la seguridad a nivel de fila.**
- **ROF:** resultado operativo financiero — el margen generado por la operación.
- **Featured / "¿quién cotiza hoy?":** predicción diaria por cliente de la probabilidad de
  que ejecute una operación ese día hábil.

Idioma de la interfaz: **español**. Todos los labels, títulos de hojas y campos visibles van
en español. Los nombres técnicos de columnas van en `snake_case` sin tildes.

---

## 2. Arquitectura destino

```
Fuente                 Ingesta / ETL              Almacén            Semántica        Presentación
────────────────────────────────────────────────────────────────────────────────────────────────
Excel/CSV del libro →  S3 (raw/)              →  Glue Job         → Athena views  →  QuickSight
  (upload manual        └─ EventBridge trigger    "he_clean"         (Parquet,        (SPICE)
   o SFTP a S3)                                   "he_features"      particionado
                                                  "he_profiles"      por anio_mes)
                        SageMaker Processing   →  S3 (curated/)
                        (modelos + grillas)       └─ 15 tablas
```

### 2.1 Zonas de S3

| Prefijo | Contenido | Formato |
|---|---|---|
| `s3://he-lake/raw/operaciones/` | Libro Excel/CSV tal cual llega | xlsx / csv |
| `s3://he-lake/staging/` | Salida del job de limpieza | Parquet |
| `s3://he-lake/curated/` | Las 15 tablas del modelo semántico | Parquet, `SNAPPY` |
| `s3://he-lake/models/` | Artefactos `.pkl` y métricas | pickle / json |

### 2.2 Componentes

1. **AWS Glue Job (PySpark o Python Shell + pandas)** — reimplementa `clean` → `features` →
   `profile` → `payload`. Si el libro tiene < 5M filas (caso real: ~80k), usa **Python Shell
   con pandas**: es una transcripción directa del código original y evita reescribir a Spark.
2. **SageMaker Processing Job** — entrena/carga los dos modelos y **materializa las grillas de
   predicción** (§6.3 y §6.4). Se ejecuta después del Glue Job, en el mismo Step Function.
3. **Step Functions** — orquesta: `Limpieza → Features → Perfiles → Modelos → Grillas → Refresh SPICE`.
   Última tarea: `CreateIngestion` sobre cada dataset de QuickSight vía SDK.
4. **Athena** — capa de consulta. Una *view* por dataset de QuickSight.
5. **QuickSight Enterprise** — necesario para RLS, temas personalizados y embedding.

### 2.3 Refresh

- El libro se carga **mensualmente o semanalmente** (no intradía). El pipeline completo se
  dispara por `EventBridge` al detectar un `PutObject` en `raw/operaciones/`.
- Datasets en **SPICE** (no Direct Query): el volumen es pequeño y el rendimiento visual manda.
- El calendario de predicción (§6.3) se regenera **diariamente a las 05:00 hora Lima** aunque
  no haya libro nuevo, porque las features son causales respecto a "hoy".

---

## 3. Contrato de datos de entrada

### 3.1 Mapa de columnas canónicas

El libro fuente llega con encabezados inconsistentes. Normaliza con este mapa **exacto**.
La clave se compara tras: normalización NFKD → quitar acentos → colapsar espacios → `lower()`.

```python
COLUMN_MAP = {
    "fecha laboral": "fecha_laboral",   "feclaboral": "fecha_laboral",   "fecha": "fecha_laboral",
    "código único": "cu",               "codigo unico": "cu",            "codunico": "cu",  "cu": "cu",
    "nombre cliente": "nombre_cliente", "nomcclie": "nombre_cliente",    "cliente": "nombre_cliente",
    "producto": "producto",             "moneda": "moneda",
    "tipo ope": "tipo_ope",             "tipo_ope": "tipo_ope",          "tipo op": "tipo_ope",  "tipo_op": "tipo_ope",
    "tipo transaccion": "producto",     "tipo transacción": "producto",
    "volumen usd": "volumen_usd",       "monto usd": "volumen_usd",      "volumen div": "volumen_div",
    "spread": "spread",                 "canal": "canal",
    "canal de atencion": "canal_atencion", "canal de atención": "canal_atencion",
    "ticket": "ticket",                 "trader": "trader",
    "cartera actual": "cartera",        "cartera": "cartera",            "trader cartera actual": "cartera",
    "ejecutivo": "ejecutivo",           "sectorista": "ejecutivo",
    "usd/pen": "usd_pen",               "tc": "usd_pen",                 "tipo de cambio": "usd_pen",
    "usd/pentr": "usd_pen_tr",          "div/usd": "div_usd",            "div/usdtr": "div_usd_tr",
    "level": "level",                   "level 2": "level2",
    "nivel 1": "cartera",               "nivel 2": "level2",             "nivel 3": "level3",
    "doc / ruc": "doc_ruc",             "doc/ruc": "doc_ruc",            "ruc": "doc_ruc",
    "cod murex": "cod_murex",           "cód murex": "cod_murex",
    "num ope": "num_ope",               "fecha cam": "fecha_cam",        "hora": "hora",   "rof": "rof",
}
```

**Colisiones:** varias columnas fuente pueden mapear al mismo nombre canónico (p.ej.
`"Trader Cartera Actual"` y `"Nivel 1"` → `cartera`). Resolución: **conserva la columna con
más valores no nulos** y descarta la otra. Registra un warning.

**Columnas requeridas:** `fecha_laboral`, `cu`, `volumen_usd`, `spread`, `canal`. Si falta
alguna, emite warning pero continúa.

### 3.2 Detección de esquema

Dos esquemas fuente coexisten: `empresa_corporativa` y `banca_negocio`.

```python
BANCA_NEGOCIO_SIGNATURE = {  # 25 encabezados normalizados
    "fecha laboral","nombre cliente","doc / ruc","cu","moneda","tipo ope","canal de atencion",
    "ticket","spread","volumen usd","rof","usd/pen","usd/pentr","div/usd","volumen div",
    "trader","nivel 1","nivel 2","nivel 3","ejecutivo","cod murex","num ope","fecha cam",
    "hora","tipo transaccion",
}
MARCADORES_UNICOS = {"doc / ruc","fecha cam","cod murex","num ope","tipo transaccion"}

confianza = |columnas ∩ SIGNATURE| / 25
esquema  = "banca_negocio" si (confianza >= 0.55 y ∃ marcador único) si no "empresa_corporativa"
```

### 3.3 Reglas de limpieza (orden estricto)

Aplícalas **en este orden**. Cambiar el orden cambia los conteos.

1. **Renombrado** de columnas + resolución de duplicados (§3.1).
2. **Reparación de mojibake** en `nombre_cliente`, `cartera`, `ejecutivo`. El export del libro
   corrompe vocales acentuadas. Tabla de traducción de un carácter:
   `¬→Ñ`, `ä→Ó`, `§→Ú`, `¥→Í`, `©→É`, `¿→°`.
   (Estos glifos no aparecen legítimamente en razones sociales peruanas en mayúsculas.)
3. **Coerción de tipos:**
   - `fecha_laboral`: parseo mixto. Si el texto matchea `^\d{4}[-/]\d{1,2}[-/]\d{1,2}` → ISO
     (`dayfirst=False`). En cualquier otro caso → `dayfirst=True` (formato `d/mm/yy` peruano).
     **No uses `dayfirst=True` globalmente**: rompería `2026-05-12`.
   - `volumen_usd`, `spread`, `usd_pen`, `usd_pen_tr` → numérico, errores a nulo.
   - Strings → `strip()`, y `{"nan","None",""} → NULL`.
   - `cu` → quitar sufijo `.0`; si es todo dígitos y `len < 7`, zero-pad a 7.
4. **Filtro de canal:** conserva solo filas cuyo canal normalizado (sin acentos, no
   alfanumérico → espacio, `upper()`) sea exactamente `"MD"`, contenga el token `MD`, o
   contenga la frase `"MESA DE DINERO"`. Reetiqueta el canal superviviente como
   `"Mesa de dinero"`. **Todo lo demás se descarta.**
5. **Normalización de producto:**
   `spot|fx spot → Spot`, `forward|fx forward → Forward`, `swap → Swap`,
   **`trading → Spot`** (en este libro "TRADING" son spots USD/PEN de liquidación inmediata).
   Nulo → `Spot`. Luego **elimina** las filas cuyo producto esté en `{OPCIONES, IRS, NDF}`.
6. **Normalización de par:** si `moneda` contiene `EUR` → `EUR/PEN`; en cualquier otro caso
   (incluido nulo) → `USD/PEN`.
7. **Descarte de inválidas:** filas con `fecha_laboral` nula, `cu` nulo, o `volumen_usd <= 0`.

**Metadatos que debes conservar** (van a la hoja de diagnóstico): `source_rows`, `clean_rows`,
`rows_after_channel_filter`, `dropped_non_md_channel`, `dropped_invalid_rows`, `warnings`,
`missing_columns`, `detected_schema`, `schema_confidence`, `date_range`.

---

## 4. Modelo semántico — las 15 tablas

Cada tabla es un dataset de QuickSight en SPICE. `cu` es la clave de unión universal.
Nombra las tablas Athena `he_<slug>` y los datasets QuickSight con el label en español.

| # | Tabla Athena | Dataset QuickSight | Grano | Filas aprox. |
|---|---|---|---|---|
| 01 | `he_operaciones` | Operaciones | 1 × operación | ~80k |
| 02 | `he_features_operacion` | Features por operación | 1 × operación | ~80k |
| 03 | `he_features_cliente` | Features por cliente | 1 × cliente | ~1.5k |
| 04 | `he_perfiles` | Perfiles conductuales | 1 × cliente | ~1.5k |
| 05 | `he_rangos_spread` | Rangos de spread | 1 × cliente | ~1.5k |
| 06 | `he_aceptacion` | Probabilidad de aceptación | 1 × cliente | ~1.5k |
| 07 | `he_mix_productos` | Mix de productos | 1 × (cliente, producto) | ~4k |
| 08 | `he_dias_semana` | Frecuencia por día hábil | 1 × (cliente, dow) | ~7.5k |
| 09 | `he_calendario` | Probabilidad diaria futura | 1 × (cliente, día hábil) | ~1.5k × 30 |
| 10 | `he_modelo_operacion` | Metadatos del ensemble | 1 fila | 1 |
| 11 | `he_logreg_coef` | Coeficientes LogReg | 1 × feature | 12 |
| 12 | `he_gb_importancia` | Importancias GradientBoosting | 1 × feature | 12 |
| 13 | `he_modelo_spread` | Diagnósticos RandomForest | 1 fila | 1 |
| 14 | `he_cotizaciones` | Feed de cotizaciones | 1 × cotización | ~60k |
| 15 | `he_clientes_ui` | Vista final por cliente (aplanada) | 1 × cliente | ~1.5k |

**Tablas adicionales que NO existen en el original y debes crear** (son la traducción de la
lógica interactiva a QuickSight):

| # | Tabla | Grano | Propósito |
|---|---|---|---|
| 16 | `he_grilla_pricing` | 1 × (cliente, spread_candidato, contexto_mercado) | Sustituye el Cotizador en vivo. §6.4 |
| 17 | `he_actividad_mensual` | 1 × (cliente, mes) | Heatmap de actividad 12M. §5.6 |
| 18 | `he_rls` | 1 × (usuario, cartera, ejecutivo) | Row-level security. §9 |

### 4.1 Esquema de `he_operaciones` (tabla base)

```sql
CREATE EXTERNAL TABLE he_operaciones (
  fecha_laboral   timestamp,
  cu              string,
  nombre_cliente  string,
  producto        string,   -- Spot | Forward | Swap
  moneda          string,   -- USD/PEN | EUR/PEN
  tipo_ope        string,   -- Compra | Venta
  volumen_usd     double,
  spread          double,   -- bps
  canal           string,   -- siempre "Mesa de dinero"
  ticket          string,
  trader          string,
  cartera         string,
  ejecutivo       string,
  usd_pen         double,   -- TC de mercado
  usd_pen_tr      double,   -- TC transado al cliente
  rof             double,
  doc_ruc         string,
  cod_murex       string,
  num_ope         string
)
PARTITIONED BY (anio int, mes int)
STORED AS PARQUET
LOCATION 's3://he-lake/curated/operaciones/';
```

---

## 5. Lógica de negocio — fórmulas normativas

Todo lo de esta sección se **precomputa en Glue**, no en QuickSight. Se transcribe aquí para
que la reimplementación sea exacta.

### 5.1 Features por operación (`he_features_operacion`)

Ordena por `(cu, fecha_laboral)` antes de calcular las ventanas móviles.

```python
log_volumen_usd = log1p(max(volumen_usd, 0))
month           = fecha_laboral.month
day_of_week     = fecha_laboral.dayofweek          # lunes = 0
is_month_end    = 1 si fecha_laboral es fin de mes
is_complex_product = 1 si producto contiene alguno de:
                     ["forward","swap","opcion","option","ndf","cobertura","hedge"]

# Por cliente, en orden cronológico:
days_since_previous_transaction_by_client = diff(fecha_laboral).days
rolling_avg_spread_by_client  = expanding().mean().shift(1)   # media histórica EXCLUYENDO la fila actual
rolling_avg_volume_by_client  = expanding().mean().shift(1)
client_transaction_count_so_far = cumcount() + 1
```

> El `.shift(1)` es crítico: sin él, la feature filtra el target y el modelo de spread se
> sobreajusta. Es causal por construcción.

### 5.2 Features por cliente (`he_features_cliente`)

Agregación `groupby("cu")`:

```python
total_transactions  = count(*)
total_volume_usd    = sum(volumen_usd)
avg_volume_usd      = mean(volumen_usd)
median_volume_usd   = median(volumen_usd)
max_volume_usd      = max(volumen_usd)
avg_spread          = mean(spread)
median_spread       = median(spread)
min_spread          = min(spread)
max_spread          = max(spread)
spread_std          = std(spread, ddof=0)
product_diversity   = nunique(producto)
currency_diversity  = nunique(moneda)
channel_diversity   = nunique(canal)
trader_diversity    = nunique(trader)
first_transaction_date = min(fecha_laboral)
last_transaction_date  = max(fecha_laboral)

span_days   = (last - first).days
active_days = span_days si count(fechas) >= 2 si no 0     # clip inferior 0
avg_days_between_transactions = active_days / max(total_transactions - 1, 1)   # NULL si < 2 fechas
transaction_frequency_score   = total_transactions / (active_days / 30)  si active_days > 0
                                si no total_transactions
complex_product_ratio = mean(is_complex_product)
volume_volatility     = spread_std_de_volumen / avg_volume_usd   si (count > 1 y avg > 0) si no 0

# Moda por cliente (desempate: valor alfabéticamente menor)
main_producto, main_moneda, main_tipo_ope, main_canal, main_trader, nombre_cliente

# Cuartiles de volumen. Requiere >= 4 clientes; si no, todos = "Medio".
volume_tier = qcut(rank(total_volume_usd, method="first"), q=4,
                   labels=["Bajo","Medio","Alto","Estratégico"])
```

### 5.3 Scores conductuales (`he_perfiles`)

Seis scores en escala **1–5**. `clamp(v,lo,hi) = max(lo, min(hi, v))`.
`pct(serie, valor)` = fracción de clientes con valor estrictamente menor (percentil empírico);
devuelve `0.5` si la serie tiene ≤ 1 elemento.

```python
portfolio_med = median(avg_spread de todos los clientes)
client_med    = median_spread del cliente, o avg_spread si es nulo/0

spread_below = clamp((portfolio_med - client_med) / portfolio_med, -1, 1)   si portfolio_med > 0 si no 0
spread_var   = clamp(spread_std / client_med, 0, 1)                          si client_med  > 0 si no 0

vol_rank    = pct(total_volume_usd)
freq_rank   = pct(transaction_frequency_score)
tx_rank     = pct(total_transactions)
active_rank = pct(active_days)
pd_rank     = pct(product_diversity)
curr_rank   = pct(currency_diversity)
loyalty     = (1/max(channel_diversity,1) + 1/max(trader_diversity,1)) / 2
gap_short   = 0.5 si avg_days_between_transactions es nulo
              si no clamp(1 - avg_days_between_transactions/60, 0, 1)
vol_vol     = clamp(volume_volatility, 0, 1)

price_sensitivity_proxy  = 1 + 4*clamp(0.45*vol_rank + 0.35*max(spread_below,0) + 0.20*spread_var, 0, 1)
relationship_depth_score = 1 + 4*clamp(0.35*tx_rank + 0.25*vol_rank + 0.20*active_rank + 0.20*loyalty, 0, 1)
sophistication_score     = 1 + 4*clamp(0.30*pd_rank + 0.20*curr_rank + 0.25*vol_rank
                                       + 0.25*complex_product_ratio, 0, 1)
urgency_proxy_score      = 1 + 4*clamp(0.6*freq_rank + 0.4*gap_short, 0, 1)
negotiation_proxy_score  = 1 + 4*clamp(0.35*max(spread_below,0) + 0.30*vol_rank + 0.20*freq_rank
                                       + 0.15*spread_var, 0, 1)
risk_appetite_proxy      = 1 + 4*clamp(0.30*pd_rank + 0.25*vol_vol + 0.25*complex_product_ratio
                                       + 0.20*(1 - gap_short), 0, 1)

data_confidence = "Alta" si total_transactions >= 20
                  "Media" si >= 8
                  "Baja"  en otro caso
```

Todos redondeados a 2 decimales.

### 5.4 Segmentación (`client_segment`) — cascada, primer match gana

```python
if total_transactions < 5:                                    → "Low-Data Client"
if sophistication >= 3.8 and complex_product_ratio >= 0.25:   → "Sophisticated Hedger"
if volume_volatility >= 0.7 and risk_appetite >= 3.5:         → "Opportunistic / Variable Client"
if price_sens >= 3.8 and urgency >= 3.3 and negotiation >= 3.3: → "Price-Sensitive Frequent Operator"
if volume_tier == "Estratégico":                              → "High-Volume Strategic Client"
if relationship_depth >= 3.6:                                 → "Relationship-Driven Corporate"
if total_transactions < 12 and avg_volume_usd < 250_000:      → "Occasional SME"
else: argmax entre {Price-Sensitive Frequent Operator: price_sens,
                    Relationship-Driven Corporate: relationship_depth,
                    Sophisticated Hedger: sophistication}
```

**Arquetipo visual** (`arch`), derivado del segmento por substring en minúsculas:

| Substring del segmento | `arch` | Color |
|---|---|---|
| `price` | `sensible` | `#D64550` |
| `sophisticated` | `sofisticado` | `#0039A6` |
| `opportunistic` | `oportunista` | `#0E7C86` |
| `relationship` o `strategic` | `relacional` | `#05BE50` |
| `low-data` o `occasional` | `urgente` | `#FBB450` |
| (resto) | `negociador` | `#6B5BD2` |

### 5.5 Pricing — probabilidad de aceptación

**La fórmula más importante del sistema.** Es un modelo de reglas explicable, *no* un
clasificador entrenado (no existe histórico de rechazos: el libro solo contiene operaciones
ejecutadas). Documenta este disclaimer en el dashboard.

```python
SPREAD_CANDIDATES = (5,10,15,20,25,30,35,40,45,50,55,60,70,80)   # bps

def benchmark(perfil, benchmark_spread, portfolio_median):
    si benchmark_spread > 0:  return benchmark_spread
    si perfil.median_spread > 0: return perfil.median_spread
    si portfolio_median > 0:  return portfolio_median
    return 20.0

def probabilidad_aceptacion(perfil, oferta, benchmark_spread=None) -> float:
    proposed  = oferta.proposed_spread
    bench     = benchmark(perfil, benchmark_spread, oferta.portfolio_median)

    ps   = perfil.price_sensitivity_proxy   ?? 3.0
    urg  = perfil.urgency_proxy_score       ?? 3.0
    rel  = perfil.relationship_depth_score  ?? 3.0
    neg  = perfil.negotiation_proxy_score   ?? 3.0
    soph = perfil.sophistication_score      ?? 3.0
    tx   = perfil.total_transactions        ?? 0

    prob = 0.55
    gap  = proposed - bench

    si gap > 0:
        prob -= gap * 0.015 * (ps / 3.0)
        prob -= max(neg - 3.0, 0.0) * 0.025
        si producto_es_complejo(oferta.product):
            prob -= soph * 0.02 * 0.5
    si no:
        prob += min(abs(gap) * 0.01, 0.15)

    si perfil.median_spread > 0:
        med_gap = proposed - perfil.median_spread
        si med_gap > 0:
            prob -= med_gap * 0.008 * (ps / 3.0)

    prob += urg * 0.035 * 0.4          # = urg * 0.014
    prob += rel * 0.03  * 0.4          # = rel * 0.012
    si tx < 5: prob -= 0.05

    prob += modificador_mercado(oferta, perfil)
    return clamp(prob, 0.05, 0.95)
```

**Modificador de mercado** (`market_context`, case-insensitive, sin tildes):

| Contexto | Ajuste |
|---|---|
| `Estable` | `0.0` |
| `Alta` (volatilidad alta) | `-0.06` si `soph>=3.5 o ps>=3.5`; `+0.03` si `rel>=3.5` (acumulativos) |
| `Volátil` | `-0.03` si `ps>=3.5`; `+0.02` si `urg>=3.5` (acumulativos) |
| `Especulativo` | `-0.08` si segmento contiene `opportunistic` **y** `proposed > bench`; si no `0.0` |

**Derivados:**

```python
likelihood       = "Alta" si prob >= 0.70, "Media" si >= 0.40, "Baja" en otro caso
expected_revenue = amount_usd * spread_bps / 10_000 * prob
rejection_risk   = 1 - prob

relationship_risk(spread, bench, rel):
    si spread <= bench:                       → "Bajo"
    over = (spread - bench) / max(bench, 1)
    si rel >= 3.8 y over > 0.3:               → "Alto"
    si over > 0.5:                            → "Medio"
    si no:                                    → "Bajo"
```

**Recomendación de spread** — evalúa los 14 candidatos y elige el de mayor `score`:

```python
score = expected_revenue * (0.5 + 0.5 * prob)
si rel >= 3.8 y spread > bench * 1.3:  score *= 0.7    # protege relaciones profundas
si tx  <  5   y spread > bench:        score *= 0.8    # prudencia con clientes nuevos
si ps  >= 3.8 y spread <= bench:       score *= 1.1    # premia agresividad con sensibles al precio
si prob < 0.25:                        score *= 0.5    # castiga escenarios inviables
```

**Bandas derivadas para la UI** (a partir de la lista de escenarios ordenada por spread):

```python
recommended  = spread del mejor score
conservative = min(spread cuyo prob está más cerca de 0.85, recommended)
aggressive   = max(spread cuyo prob está más cerca de 0.50, recommended)
decision     = "Acepta" si prob >= 0.66, "Negocia" si >= 0.40, "Rechaza" en otro caso
```

### 5.6 Actividad del cliente y riesgo de fuga

Ventana: **últimos 12 meses** relativos a la fecha máxima del libro (no a `today` del reloj).

```python
# Máscaras — importantes, definen universos distintos:
spot_mask   = producto.lower() in ("spot","trading")
quote_mask  = moneda == "USD/PEN" AND spread NOT NULL AND spread != 0

margin_usd     = volumen_usd * spread_donde(spot_mask) / 10_000
spreadMin/Avg/Max      = min/mean/max de spread donde quote_mask     # histórico completo
spreadMin3m/Avg3m/Max3m = idem, últimos 3 meses
```

> El universo de los rangos de spread (`quote_mask`) **no es** el de márgenes (`spot_mask`).
> Mezclarlos mete EUR/PEN y spreads 0 en los rangos, y deja fuera forwards USD/PEN que sí
> se muestran. Respeta la distinción.

**Conversión de bps a unidades legibles** (con `fx` = mediana de `usd_pen` del cliente):

```python
pen           = fx * bps / 10_000
usdPerMillion = bps * 100
```

**Detección de riesgo** (`detect_risk`), sobre la lista de meses `YYYY-MM` con actividad:

```python
silence = meses entre el último mes activo y hoy

si solo hay 1 mes activo:
    riesgo = silence >= 3
    razón  = "Operó una sola vez y lleva {silence} meses sin operar."
si no:
    gaps      = diferencias en meses entre meses activos consecutivos
    typical   = median(gaps)
    threshold = max(2.0, typical * 1.8)
    riesgo    = silence >= threshold
    razón     = si typical <= 1.2: "Operaba mensualmente y lleva {silence} meses sin operar."
                si no: "Operaba cada ~{typical} meses y lleva {silence} meses sin operar (rompió su patrón)."
```

**Estado del cliente en el roster** (prioridad descendente):

| Condición | Estado | Fondo | Texto |
|---|---|---|---|
| `risk == true` | `En riesgo` | `#FBE9EA` | `#D64550` |
| `activeMonths12m == 0` | `Sin actividad 12M` | `#F1F4F9` | `#5C6B82` |
| `monthsSinceLast <= 1` | `Activo` | `#E7F8EE` | `#038539` |
| resto | `{n} m. sin operar` | `#FEF1DC` | `#E89B2E` |

### 5.7 Estados de leads (seguimiento comercial)

```python
si meses_sin_operar <= 1:  → "Activo"
si total_ops <= 2:         → "Por activar"
si meses_sin_operar <= 3:  → "Riesgo de churn"
si no:                     → "Reactivar"
# "Perdido" solo se asigna manualmente.

# Orden de urgencia en la tabla:
["Riesgo de churn", "Reactivar", "Por activar", "Activo", "Perdido"]
# desempate: monto total descendente
```

Acciones sugeridas (texto literal, va en una columna del dataset):

- **Activo:** "Mantener relación: ofrecer cobertura del flujo recurrente y monitorear spread."
- **Por activar:** "Lead con poca actividad: agendar primera reunión y proponer una operación piloto."
- **Riesgo de churn:** "La frecuencia cayó: llamar esta semana y validar si está operando con otro banco."
- **Reactivar:** "Sin operar desde {mes} {año}: contactar con propuesta de spread competitivo."
- **Perdido:** "Evaluar re-pitch el próximo trimestre con una propuesta diferenciada."

---

## 6. Modelos de machine learning

### 6.1 Modelo de benchmark de spread (RandomForest)

**Qué predice:** el spread histórico esperado para una operación dada.
**Qué NO predice:** aceptación real. *Disclaimer obligatorio en el dashboard:*
> "Predice benchmarks históricos de spread, no aceptación real (rechazados no disponibles)."

```python
CAT_FEATURES = ["producto","moneda","tipo_ope","canal","trader"]
NUM_FEATURES = ["volumen_usd","log_volumen_usd","usd_pen","div_usd","month","day_of_week",
                "is_month_end","is_complex_product","total_transactions","avg_spread",
                "avg_volume_usd","product_diversity","relationship_depth_score",
                "sophistication_score","negotiation_proxy_score","urgency_proxy_score",
                "price_sensitivity_proxy","rolling_avg_spread_by_client",
                "rolling_avg_volume_by_client","client_transaction_count_so_far",
                "days_since_previous_transaction_by_client"]

Pipeline:
  cat → SimpleImputer(most_frequent) → OneHotEncoder(handle_unknown="ignore")
  num → SimpleImputer(median)
  model → RandomForestRegressor(n_estimators=100, max_depth=12, min_samples_leaf=2,
                                max_features=0.8, random_state=42)

Ponderación temporal: sample_weight = 3.0 para filas de los últimos 3 meses, 1.0 el resto.
Validación: out-of-time — 80% más antiguo entrena, 20% más reciente valida.
            Fallback a split aleatorio (test_size=0.2, random_state=42) si no hay fechas.
Umbrales mínimos: >= 50 filas, >= 5 clientes, >= 3 productos. Si no se cumplen → fallback a
                  la mediana de spread del cliente, y si no existe, a la mediana de cartera.

Predicción con anclaje (shrinkage hacia la mediana del cliente según la calidad del modelo):
  anchor = mediana de spread del cliente ?? mediana de cartera
  w = 1.00 si r2 >= 0.5
      0.75 si r2 >= 0.2
      0.50 si r2 >= 0.0
      0.35 en otro caso
  pred_final = w * pred_rf + (1 - w) * anchor
```

Emite a `he_modelo_spread`: `Modelo, Estado, Validación, Filas entrenamiento, MAE, R², Clientes, Productos, Peso ultimos 3M`.

### 6.2 Modelo Featured (ensemble LogReg + GradientBoosting)

**Qué predice:** `P(el cliente ejecuta una operación el día hábil D)`.

**Construcción del training set** — una fila por `(cliente, día hábil)`:

- Solo clientes con **≥ 3 días distintos** de operación.
- Positivos: todos los días con operación, **excepto el primero** (no hay historia previa).
- Negativos: días hábiles del rango `[primer_día, último_día]` sin operación, **submuestreados
  a 2 negativos por positivo** (`NEG_RATIO = 2`, `rng = default_rng(42)`).
- Si el dataset supera `MAX_TRAIN_ROWS = 8000`, submuestrea **estratificado por label**.
- Mínimo para entrenar: `MIN_ROWS = 120` filas y ambas clases presentes. Si no → heurística (§6.2.3).

**Las 12 features son estrictamente causales** (calculadas con las operaciones *anteriores* al día `D`):

```python
FEATURES = ["days_since_last","ops_7d","ops_30d","ops_90d","dow_rate","month_end",
            "avg_gap_days","ops_so_far","log_avg_volume","cadence_due","dom_rate","wom_dow_rate"]

days_since_last = min((D - último_día_de_operación).days, 180)
ops_7d / ops_30d / ops_90d = nº de días de operación en los últimos 7/30/90 días antes de D
dow_rate  = fracción histórica de operaciones en el día de la semana de D  (0.0 si D es sábado/domingo)
month_end = 1.0 si D.day >= 25 si no 0.0
avg_gap_days = min(media de las diferencias entre días consecutivos de operación, 90.0)
               (30.0 si hay menos de 2 días)
ops_so_far   = min(nº de días de operación previos, 500)
log_avg_volume = log1p(max(volumen_usd promedio del cliente, 0))
dom_rate     = fracción de operaciones históricas cuyo día del mes está a ±2 días del de D
wom_dow_rate = fracción de operaciones en la misma (semana del mes, día de la semana) que D
               semana_del_mes = min(5, (día - 1) // 7 + 1)
```

**`cadence_due`** — la feature más sutil. Mide cuán cerca está `D` de un múltiplo de la
cadencia habitual del cliente. Captura patrones semanales / quincenales / mensuales sin
codificar un día fijo:

```python
def cadence_due(days_since, avg_gap):
    avg_gap = max(avg_gap or 1.0, 1.0)
    si days_since <= 0: return 0.0
    multiple  = max(1, round(days_since / avg_gap))
    target    = multiple * avg_gap
    tolerance = max(2.0, avg_gap * 0.18)
    aligned   = exp(-((days_since - target) / tolerance) ** 2)     # campana gaussiana
    maturity  = min(1.0, days_since / avg_gap)
    return clamp(aligned * maturity, 0.0, 1.0)
```

**Los dos modelos:**

```python
logreg = Pipeline([StandardScaler(),
                   LogisticRegression(max_iter=400, C=1.0, class_weight="balanced")])

gb = GradientBoostingClassifier(n_estimators=40, max_depth=3, learning_rate=0.08,
                                subsample=0.9, random_state=42, warm_start=True)
# Reentrenamiento incremental: en cada corrida se reutiliza el booster persistido y se le
# añaden GB_STEP = 12 árboles (warm_start). Si el esquema de features cambió, se descarta.

probabilidad_final = 0.5 * P_logreg + 0.5 * P_gb
```

**6.2.3 Heurística de respaldo** (libro demasiado corto para entrenar):

```python
monthly_rate = min(ops_30d / 22.0, 1.0)
recency      = exp(-days_since_last / max(avg_gap_days, 1.0) * 0.7)
base         = 0.42 * monthly_rate + 0.30 * recency * dow_rate * 5
concentrated = 0.20 * cadence_due + 0.08 * min(dom_rate * 3.0, 1.0)
prob         = clamp(base + concentrated, 0.02, 0.96)
```

**Filtro de candidatos:** solo clientes cuya última operación cae dentro de los **últimos 6 meses**.

**Score de priorización** (ordena la lista de "featured del día"):

```python
impact = log1p(avg_volume_usd) / 16.0
score  = probability * (0.6 + 0.4 * min(impact, 1.0))
```

**Probabilidad por horizonte** (día / semana / mes = 1 / 5 / 22 días hábiles), asumiendo que
no llegan operaciones nuevas (las features evolucionan determinísticamente):

```python
P(al menos una operación en el horizonte) = 1 - Π(1 - p_d)  para cada día hábil d
```

### 6.3 Tabla `he_calendario` (materialización del Featured)

El SageMaker Processing Job escribe, **cada día a las 05:00 Lima**, la grilla:

| Columna | Tipo | Descripción |
|---|---|---|
| `fecha` | date | Día hábil, desde hoy hasta hoy+30 |
| `cu` | string | Cliente |
| `probability` | double | `P(opera ese día)` |
| `direction` | string | `Compra` \| `Venta` — mayoría en las últimas 15 operaciones |
| `product` | string | Moda de producto en las últimas 15 operaciones |
| `amount_usd` | double | Mediana de volumen en las últimas 15 operaciones |
| `insight` | string | Frase explicable (§6.5) |
| `signal` | string | `fuerte` \| `media` \| `debil` |
| `dow_dominant` | string | Día de la semana dominante (`lunes`…`viernes`) |
| `cadence_label` | string | `semanal`\|`quincenal`\|`mensual`\|`bimensual`\|`esporádico` |
| `days_since_last` | int | |
| `avg_gap_days` | double | |
| `ops_30d` | int | |

Genera **una fila por (cliente, día hábil)** sin umbral. El umbral (`>= 0.5` por defecto) se
aplica en QuickSight con un **parámetro numérico**, no en el ETL. Esto permite al trader
mover el umbral sin re-ejecutar el pipeline.

`cadence_label` a partir de `avg_gap_days` (y `esporádico` si `ops_so_far < 3`):
`<=9 → semanal`, `<=20 → quincenal`, `<=45 → mensual`, `<=75 → bimensual`, resto `esporádico`.

### 6.4 Tabla `he_grilla_pricing` (materialización del Cotizador)

**Esta es la traducción clave de la app interactiva a QuickSight.** El Cotizador original
recalcula la probabilidad en cada movimiento del slider. En QuickSight, precomputas el
producto cartesiano y lo consultas con parámetros.

```
grano = cliente × 14 spreads candidatos × 4 contextos de mercado
      ≈ 1.500 × 14 × 4 = 84.000 filas   → trivial para SPICE
```

| Columna | Descripción |
|---|---|
| `cu`, `nombre_cliente` | |
| `contexto_mercado` | `Estable` \| `Alta` \| `Volátil` \| `Especulativo` |
| `spread_bps` | uno de `SPREAD_CANDIDATES` |
| `probability` | §5.5 |
| `likelihood` | `Alta`/`Media`/`Baja` |
| `revenue_por_millon_usd` | `1_000_000 * spread_bps / 10_000 * probability` |
| `rejection_risk` | `1 - probability` |
| `relationship_risk` | `Bajo`/`Medio`/`Alto` |
| `above_history` | `spread_bps > max_spread del cliente` |
| `es_recomendado` | `true` en la fila con mejor `score` (§5.5) |
| `es_conservador` / `es_agresivo` | `true` en las filas de las bandas |
| `benchmark_bps` | benchmark del cliente |
| `decision` | `Acepta`/`Negocia`/`Rechaza` en el spread recomendado |

> **El monto no entra en la grilla.** `expected_revenue` es lineal en el monto, así que
> almacenas `revenue_por_millon_usd` y multiplicas en QuickSight por un **parámetro de monto**:
> `revenue = revenue_por_millon_usd * ${MontoUSD} / 1000000`. Esto evita multiplicar el
> tamaño de la tabla por cada monto posible.

### 6.5 Insight explicable (`build_insight`)

Genera una frase en español a partir de las features causales. **No inventa nada.**
Si `ops_so_far < 3` → `"Insuficiente historial"`, señal `debil`.

Razones acumuladas en orden (la primera se capitaliza; el resto se une con `" · "`):

| Condición | Razón añadida | Señal |
|---|---|---|
| `dow_dominant` existe, `dow_rate >= 0.30` **y** `D` cae en ese día | `opera frecuentemente los {día}` | **fuerte** |
| `dow_dominant` existe y `dom_rate >= 0.30` (pero `D` no es ese día) | `patrón histórico hacia los {día}` | media |
| `ops_30d >= 4` | `alta recurrencia mensual` | **fuerte** |
| `ops_30d >= 2` | `recurrencia semanal estable` | media |
| `cadence_due >= 0.72` y cadencia ≠ esporádica | `cadencia {label} en punto` | **fuerte** |
| `dom_rate >= 0.25` | `patrón por día del mes` | media |
| `days_since_last <= avg_gap * 0.8` | `actividad reciente alta` | — |
| `avg_gap*2 <= days_since_last <= 90` | `no opera hace {n} días pero tiene recurrencia histórica` | — |
| `month_end` | `suele operar a fin de mes` | — |
| sin razones | `"Sin patrón claro"` | debil |

---

## 7. Tema visual de QuickSight

Crea un **Theme** personalizado llamado `Human Edge`. Estos son los tokens exactos del
sistema de diseño original.

### 7.1 Paleta

```
Marca
  green        #05BE50    green-600  #04A745    green-700  #038539
  green-soft   #E7F8EE    green-tint #F1FBF5
  blue         #0039A6    blue-600   #0033A1    blue-700   #002B85
  blue-soft    #E8EEFB    blue-tint  #F2F6FD
  gold         #FBB450    gold-600   #E89B2E    gold-soft  #FEF3DF

Semántica de decisión
  accept       #05BE50   (fondo #E7F8EE)
  negotiate    #E89B2E   (fondo #FEF1DC)
  reject       #D64550   (fondo #FBE9EA)

Neutros (fríos, calmados)
  ink          #0E1726    ink-2   #2C3A4F
  muted        #5C6B82    muted-2 #8A97AB
  line         #E8ECF2    line-2  #EFF2F7
  surface      #FFFFFF    surface-2 #F7F9FC    surface-3 #F1F4F9
  background   #F4F6FA
```

**Paleta categórica** para series (en este orden):
`#0039A6`, `#05BE50`, `#E89B2E`, `#6B5BD2`, `#0E7C86`, `#D64550`, `#8A97AB`, `#FBB450`.

**Paleta secuencial** (volumen, intensidad de actividad):
`#F1FBF5 → #E7F8EE → #05BE50 → #038539`.

**Paleta divergente** (spread vs. benchmark: negativo = bueno para el cliente):
`#D64550 ← #FEF3DF → #05BE50`.

### 7.2 Tipografía y forma

- Fuente: `Schibsted Grotesk` (fallback: system-ui). QuickSight no permite fuentes
  arbitrarias en todos los planos: usa la más cercana disponible y mantén los **pesos**:
  títulos `800`, labels `700`, cuerpo `500`.
- Números: siempre **tabulares** y alineados a la derecha. Spreads con **1 decimal + " bps"**.
  Volúmenes en USD con separador de miles y sin decimales.
- Radio de esquinas: `12px` en tarjetas, `999px` en pills.
- Densidad: espaciado generoso. El diseño original es "calm, spacious, pro" — no compactes.

### 7.3 Reglas de color semántico (obligatorias)

| Magnitud | Regla |
|---|---|
| Probabilidad | `>= 65%` verde `#038539`; `40–64%` ámbar `#E89B2E`; `< 40%` gris `#5C6B82` |
| Dirección | `Compra` verde `#038539`; `Venta` azul `#0039A6` |
| Severidad / riesgo | `Alta` rojo `#D64550`; `Media` ámbar `#E89B2E`; `Baja` verde `#038539` |
| Decisión | `Acepta` verde; `Negocia` ámbar; `Rechaza` rojo |
| Señal del insight | `fuerte` verde; `media` ámbar; `debil` gris |

> Nunca uses solo color para codificar estado: acompaña siempre con texto o icono
> (accesibilidad y daltonismo).

---

## 8. Dashboards y hojas

Ocho hojas. Cada una lista sus visuales con tipo, campos y configuración.

---

### Hoja 1 — **Inicio**

*Réplica del dashboard home. Layout libre (free-form), ancho máximo ~1180px.*

**1.1 Encabezado**
- Texto: `Buenos días, {nombre}` — usa `${Usuario}` o campo calculado con `user()`.
- Subtítulo: `Dashboard · {cartera} · {ejecutivo}` desde los controles de filtro.

**1.2 Fila de KPIs** — 3 × *KPI visual*, sin sparkline, en una fila.

| KPI | Campo | Formato | Subtítulo |
|---|---|---|---|
| Volumen total gestionado | `SUM(total_volume_usd)` de `he_clientes_ui` | USD, abreviado (`$1.2B`) | "acumulado histórico" |
| Spot promedio aceptado | media ponderada de spread **solo Spot** (ver cálculo) | `X.X bps` | "{n} operaciones Spot" |
| Transacciones totales | `SUM(total_transactions)` | entero | "{n} clientes activos" |

Campo calculado para el spread Spot promedio (sobre `he_operaciones`):
```
sumIf(spread * volumen_usd, toLower(producto) IN ('spot','trading') AND NOT isNull(spread))
/ sumIf(volumen_usd,        toLower(producto) IN ('spot','trading') AND NOT isNull(spread))
```
*(El original usa media simple; la ponderada por volumen es más honesta. Si necesitas paridad
exacta con la app, usa `avgIf(spread, ...)`.)*

**1.3 "Clientes que cotizarán hoy"** — *Table* con 5 filas, formato condicional.

Dataset `he_calendario`, filtrado a `fecha = today()`, ordenado por `score DESC`, `LIMIT 5`.

| Columna | Contenido |
|---|---|
| Probabilidad | `probability` como % entero, coloreado por la regla de §7.3, fuente 22px peso 800 |
| Dirección | pill `Compra`/`Venta` |
| Cliente | `nombre_cliente` (14px, peso 750) + `cu` debajo en mono 11px |
| Ops. hist. | `ops_hist` |
| Monto esperado | `≈ {amount_usd}` en USD abreviado |

Acción: click → navega a la hoja **Perfil de cliente** filtrando por `cu`.

**1.4 Top clientes** — *Table*, 6 filas, ordenada por `total_volume_usd DESC`.
Columnas: Cliente (+CU), Volumen total (USD), Spread promedio (bps). Click → Perfil.

**1.5 Panel de mercado** — *Insight* narrativo + KPI con USD/PEN.
Ver §11 sobre MarketPulse.

---

### Hoja 2 — **Calendario**

*La joya del sistema: ¿quién opera cada día?*

**Parámetros de la hoja:**

| Parámetro | Tipo | Default | Control |
|---|---|---|---|
| `UmbralProbabilidad` | Decimal | `0.50` | Slider `0.05 – 0.95`, paso `0.05` |
| `VistaCalendario` | String | `Dia` | Dropdown: `Dia` \| `Semana` \| `Mes` |
| `FechaAncla` | Datetime | `today()` | Date picker |

**2.1 Selector de vista** — tres botones (usa un control de parámetro estilo dropdown).

**2.2 Vista Día** — *Table* del dataset `he_calendario`, filtro
`fecha = ${FechaAncla} AND probability >= ${UmbralProbabilidad}`.

Columnas: `Cliente`, `CU`, `Ejecutivo`, `Producto esperado`, `Compra/Venta`, `Moneda`,
`Volumen esperado`, `Spread esperado`, `ROF esperado`, y **`Probabilidad (L-V)`**.

`Probabilidad (L-V)` es una **columna de 5 mini-barras** (lun a vie de la semana de la fecha
ancla). QuickSight no tiene sparkline en tabla: implementa como *pivot table* con `fecha` en
columnas y `probability` en valores, con formato condicional de barra de datos. Alternativa:
un `Heat map` con `cu` en filas y día de la semana en columnas.

`ROF esperado` (campo calculado):
```
{amount_usd} * {spread_esperado} / 10000
```
donde `spread_esperado` es el `median_spread` del cliente (join con `he_perfiles`).

**2.3 Vista Semana** — *Table* con `fecha` y `weekday` como primeras columnas, filtro
`fecha BETWEEN weekStart(${FechaAncla}) AND weekEnd(...)`.

**2.4 Vista Mes** — *Heat map*: eje Y = `nombre_cliente` (top 30 por score), eje X = `fecha`,
color = `probability` (paleta secuencial de §7.1).

**2.5 Filtros de la hoja** (controles en el panel lateral):
`ejecutivo`, `product`, `direction`, `moneda`, `weekday`, `canal`, `trader`, `cartera`,
`segment`, `risk`, `cadence_label`; y rangos numéricos para `volumen`, `spread`, `rof`,
`probability`, `ops_hist`, `days_since_last`.

**2.6 Insight explicable** — *Insight* con narrativa personalizada mostrando el campo
`insight` del cliente seleccionado, con un icono según `signal`.

---

### Hoja 3 — **Clientes (roster)**

*Table* densa sobre `he_clientes_ui` ⋈ `he_actividad_mensual`.

| Columna | Ancho | Default visible | Contenido |
|---|---|---|---|
| Cliente | 1.6fr | ✅ | Avatar + nombre |
| CU | 0.75fr | ❌ | mono |
| Ejecutivo | 0.95fr | ❌ | |
| **Actividad mensual (12M)** | 1.3fr | ✅ | 12 celdas, una por mes. Intensidad ∝ volumen. |
| ROF histórico | 0.8fr | ✅ | USD |
| Spread hist. / 3M | 1.5fr | ✅ | `min – avg – max` en bps, y la misma tripleta a 3M |
| Última cotización | 0.95fr | ✅ | fecha + spread + TC |
| Última operación | 0.9fr | ❌ | fecha |
| Volumen total | 0.85fr | ✅ | USD |
| Estado | 0.9fr | ✅ | pill según §5.6 |

La **"Actividad mensual (12M)"** es un heatmap embebido. En QuickSight: *pivot table* con
`cu` en filas, `mes` en columnas (12 columnas), `volumen` en valores, y formato condicional
con la paleta secuencial. Los meses sin actividad quedan en `#F1F4F9`.

**Vistas preset** (guarda como filtros nombrados / bookmarks):
- `Todos`
- `En riesgo` — `risk = true`
- `Sin actividad 12M` — `active_months_12m = 0`
- `Activos` — `months_since_last <= 1`
- `Estratégicos` — `volume_tier = 'Estratégico'`

Acción de fila: → hoja **Perfil de cliente** con `cu` propagado.

---

### Hoja 4 — **Perfil de cliente**

*Se abre siempre filtrada por un `cu`. Usa un parámetro `${CU}` alimentado por la acción de navegación.*

**4.1 Cabecera** — Avatar, nombre, `CU · sector · segmento`, chip de arquetipo con su color (§5.4).

**4.2 Rejilla de scores** — 6 *Gauge* horizontales, escala 0–100 (convierte con `(score - 1)/4 * 100`).

| Score | Label | Color |
|---|---|---|
| `price_sensitivity_proxy` | Sensibilidad al precio | `#D64550` |
| `relationship_depth_score` | Profundidad de relación | `#038539` |
| `sophistication_score` | Sofisticación | `#0039A6` |
| `urgency_proxy_score` | Urgencia | `#E89B2E` |
| `negotiation_proxy_score` | Intensidad de negociación | `#6B5BD2` |
| `risk_appetite_proxy` | Apetito de riesgo | `#0E7C86` |

Cada uno con su hint: "Reacción al spread", "Estabilidad del vínculo", "Uso de coberturas",
"Sensibilidad al tiempo", "Frecuencia de contraoferta", "Comportamiento ante volatilidad".

**4.3 Gauge de spread** — *Horizontal bar* con bandas:
`min → mediana` en verde suave, `mediana → max` en ámbar suave, marcador en el spread
recomendado, línea vertical en el benchmark. Anota `min`, `mediana`, `promedio`, `max`,
`umbral` en bps y su equivalente en PEN y USD/millón.

**4.4 Volumen mensual** — *Combo chart*: barras = `volumen_usd` por mes (12M),
línea = `spread promedio` por mes en eje secundario.

**4.5 Mix de productos** — *Donut*: `Spot` / `Forward` / `Swap` en % de operaciones.

**4.6 Histograma de spreads** — *Histogram* de 9 bins entre `min` y `max` del cliente.

**4.7 Pronóstico del cliente** — *Line chart* de `probability` por día hábil, próximos 30 días
(dataset `he_calendario` filtrado por `${CU}`). Marca el `peakDay` con un punto destacado y
anota la frase `insight`.

**4.8 Histograma horario** — *Bar chart* de operaciones por hora del día (0–23).
Omite el visual si todas las operaciones tienen hora `00:00` (el libro no trae hora).

**4.9 Tabla de cotizaciones** — últimas 60 operaciones del cliente desde `he_cotizaciones`:
`fecha`, `producto`, `tipo`, `volumen`, `spread`, `TC`, `trader`.

---

### Hoja 5 — **Cotizador**

*Traducción del simulador interactivo. Todo sale de `he_grilla_pricing`.*

**Parámetros:**

| Parámetro | Tipo | Default | Control |
|---|---|---|---|
| `CU` | String | — | Dropdown alimentado por `he_clientes_ui` |
| `MontoUSD` | Decimal | `100000` | Input numérico |
| `SpreadPropuesto` | Integer | `20` | **Slider sobre los 14 candidatos** (5..80) |
| `ContextoMercado` | String | `Estable` | Dropdown: Estable/Alta/Volátil/Especulativo |

**5.1 Tarjeta de decisión** — *KPI* grande.
- Valor: `probability` de la fila `(CU, SpreadPropuesto, ContextoMercado)` como %.
- Etiqueta: `decision` (`Acepta`/`Negocia`/`Rechaza`) con el color semántico.
- Sub: `likelihood`.

**5.2 Curva de aceptación** — *Line chart*, eje X = `spread_bps` (los 14 candidatos),
eje Y = `probability`. Líneas de referencia verticales en:
- `benchmark_bps` (gris punteado)
- `es_recomendado` (verde sólido)
- `${SpreadPropuesto}` (azul, la posición actual)

**5.3 Ingreso esperado** — *Combo chart* sobre los mismos 14 spreads:
barras = `revenue_por_millon_usd * ${MontoUSD} / 1000000`, línea = `probability`.
El pico de la barra es visualmente el óptimo — así el trader *ve* por qué el sistema recomienda ese spread.

**5.4 Bandas** — 3 *KPI* en fila:

| | Spread | Prob. | Ingreso esperado |
|---|---|---|---|
| **Conservador** (`es_conservador`) | | | |
| **Recomendado** (`es_recomendado`) | | | |
| **Agresivo** (`es_agresivo`) | | | |

**5.5 Riesgo relacional** — *Gauge* con `relationship_risk` de la fila actual + su nivel.

**5.6 Drivers de la decisión** — *Horizontal bar* divergente, ordenado por `|valor|`:

```
Historial reciente del cliente    = -(spread_gap / max(recommended, 1))
Sensibilidad al precio            = -(price/100) * max(0, spread_gap) / 10
Profundidad de relación           = (rel/100) * 0.6
Benchmark del modelo              = (benchmark - proposed) / max(proposed, 1)

donde spread_gap = ${SpreadPropuesto} - benchmark
```

**5.7 Disclaimer** — texto fijo, siempre visible:
> "El modelo predice benchmarks históricos de spread, no aceptación real. El libro solo
> contiene operaciones ejecutadas; no existen cotizaciones rechazadas."

---

### Hoja 6 — **Cotizaciones**

*Table* sobre `he_cotizaciones` (~60k filas). Filtros: rango de fechas, producto, par, tipo,
trader, cartera, rango de spread, rango de volumen.

Columnas: `id`, `fecha`, `cliente` (+CU), `producto`, `par`, `tipo`, `volumen USD`,
`spread (bps)`, `TC`, `trader`, `canal`, `estado`.

Añade una fila de totales: nº de cotizaciones, volumen total, spread promedio ponderado, ROF total.

Visual complementario: *Box plot* de `spread` por `producto` — muestra la dispersión y los
outliers que el promedio esconde.

---

### Hoja 7 — **Modelo y diagnóstico**

*Transparencia del modelo. Un trader que no entiende el modelo no lo usa.*

**7.1 Estado del modelo Featured** — *KPI* + tabla de `he_modelo_operacion`:
`Estado`, `Entrenado el`, `Filas de entrenamiento`, `Nº de árboles`, `Esquema de features`.

**7.2 Coeficientes de LogReg** — *Horizontal bar* divergente de `he_logreg_coef`,
ordenado por `|coeficiente|`. Verde = aumenta la probabilidad, rojo = la reduce.

**7.3 Importancias de GradientBoosting** — *Horizontal bar* de `he_gb_importancia`.

**7.4 Diagnósticos del modelo de spread** — tabla de `he_modelo_spread`:
`Modelo`, `Validación`, `MAE`, `R²`, `Filas`, `Clientes`, `Productos`, `Peso últimos 3M`.

**7.5 Calidad de los datos** — tabla con los metadatos de limpieza (§3.3):
filas fuente, filas limpias, descartadas por canal, descartadas por inválidas, warnings,
esquema detectado y confianza, rango de fechas.

**7.6 Confianza por cliente** — *Donut* de `data_confidence` (`Alta`/`Media`/`Baja`).
Recuerda: `Baja` = menos de 8 transacciones. Los scores de esos clientes son ruido.

---

### Hoja 8 — **MarketPulse** *(alcance reducido — ver §11)*

**8.1** KPI con USD/PEN spot, compra y venta.
**8.2** Tabla de factores macro: `Diferencial de tasas`, `Precios de commodities`,
`DXY dólar global`, `Factor político` — con severidad (`Alta`/`Media`/`Baja`) y dirección
(`oportunidad`/`riesgo`/`neutral`).
**8.3** Lista de titulares con fuente y fecha.
**8.4** Análisis narrativo — texto generado por Bedrock (§11.2), refrescado por el pipeline.

---

## 9. Seguridad a nivel de fila (RLS)

**Requisito duro:** un trader ve **solo su cartera**; opcionalmente filtra por ejecutivo.

Dataset `he_rls`:

```sql
CREATE TABLE he_rls (
  UserName  string,   -- ARN del usuario QuickSight, p.ej. "default/rferreyros"
  cartera   string,   -- valor exacto; "*" = todas las carteras (rol supervisor)
  ejecutivo string    -- "*" = todos los ejecutivos de esa cartera
);
```

- Aplica el mismo dataset RLS a **todos** los datasets con columna `cartera`.
- `he_operaciones`, `he_clientes_ui`, `he_calendario`, `he_grilla_pricing`, `he_cotizaciones`
  deben **todos** llevar `cartera` y `ejecutivo` desnormalizados. Sin esto, el RLS se puede
  esquivar por un join.
- La asignación `cliente → cartera` es la **moda** de `cartera` en las operaciones de ese
  cliente (un cliente puede aparecer bajo varias carteras a lo largo del tiempo).
- Grupos QuickSight: `he-traders`, `he-supervisores`, `he-admin`.

**Verificación obligatoria antes de publicar:** inicia sesión como un usuario de prueba de
cada grupo y confirma que los totales de la Hoja 1 cambian y que la Hoja 6 no expone
operaciones de otras carteras.

---

## 10. Campos calculados de QuickSight

Sintaxis QuickSight, listos para copiar.

```sql
-- Probabilidad como porcentaje entero
Probabilidad %          = round({probability} * 100, 0)

-- Color semántico de probabilidad (para formato condicional por expresión)
Banda probabilidad      = ifelse({probability} >= 0.65, 'Alta',
                          ifelse({probability} >= 0.40, 'Media', 'Baja'))

-- Spread en soles por dólar
Spread PEN              = {spread} * {usd_pen} / 10000

-- Spread en USD por millón operado
Spread USD/M            = {spread} * 100

-- ROF / margen de la operación
ROF USD                 = {volumen_usd} * {spread} / 10000

-- Ingreso esperado del cotizador (parametrizado por monto)
Ingreso esperado        = {revenue_por_millon_usd} * ${MontoUSD} / 1000000

-- Ingreso máximo (probabilidad = 1)
Ingreso máximo          = ${MontoUSD} * ${SpreadPropuesto} / 10000

-- Score 1-5 → escala 0-100 para los gauges
Score 100               = round(({relationship_depth_score} - 1) / 4 * 100, 0)

-- Meses sin operar
Meses sin operar        = dateDiff({last_transaction_date}, now(), 'MM')

-- Estado del roster
Estado                  = ifelse({risk}, 'En riesgo',
                          ifelse({active_months_12m} = 0, 'Sin actividad 12M',
                          ifelse({months_since_last} <= 1, 'Activo',
                                 concat(toString({months_since_last}), ' m. sin operar'))))

-- Producto complejo
Es complejo             = ifelse(locate(toLower({producto}), 'forward') > 0
                          OR locate(toLower({producto}), 'swap') > 0
                          OR locate(toLower({producto}), 'cobertura') > 0, 1, 0)

-- Máscara de cotización (universo de los rangos de spread)
Es cotización           = ifelse({moneda} = 'USD/PEN'
                          AND NOT isNull({spread}) AND {spread} <> 0, 1, 0)

-- Máscara Spot (universo de los márgenes)
Es spot                 = ifelse(toLower({producto}) IN ('spot','trading'), 1, 0)

-- Spread promedio ponderado por volumen (sobre el universo de cotización)
Spread ponderado        = sumIf({spread} * {volumen_usd}, {Es cotización} = 1)
                        / sumIf({volumen_usd}, {Es cotización} = 1)

-- Gap contra el benchmark (para el bar divergente)
Gap benchmark           = {spread_bps} - {benchmark_bps}
```

---

## 11. Lo que **no** se puede replicar tal cual (y qué hacer)

Sé honesto sobre esto en la entrega. Tres funcionalidades de HE no tienen equivalente directo
en QuickSight.

### 11.1 El simulador en vivo
La app recalcula la probabilidad en cada pixel del slider, sobre un continuo de spreads.
QuickSight solo puede consultar filas precomputadas.

**Mitigación:** la grilla de 14 candidatos (§6.4) cubre el rango 5–80 bps con paso de 5.
Es la misma resolución que usa la función `recommend_spread` original — así que la
**recomendación es idéntica**. Lo que se pierde es el spread arbitrario intermedio
(p.ej. 23 bps). Si el negocio lo exige, densifica la grilla a paso 1 bps:
`1.500 × 80 × 4 = 480.000 filas` — sigue siendo trivial para SPICE.

### 11.2 MarketPulse (noticias + análisis con IA)
Hoy scrapea titulares (Serper) y genera análisis con un LLM local (Ollama) o Groq.
QuickSight no hace llamadas HTTP.

**Mitigación:** una Lambda diaria que (a) consulta la API de noticias, (b) llama a
**Amazon Bedrock** (Claude) para generar el análisis macro y las señales por factor,
(c) escribe el resultado en `s3://he-lake/curated/marketpulse/` como Parquet.
QuickSight lo lee como un dataset normal. La narrativa se muestra en un visual de texto.

### 11.3 Escritura desde la UI
Notas, overrides de cliente, estados de lead y feedback del cotizador son **escrituras**.
QuickSight es de solo lectura.

**Mitigación:** un formulario externo (Amazon AppSheet, un microservicio Lambda + API Gateway,
o simplemente Excel en SharePoint) que escriba a DynamoDB o a un prefijo de S3. El pipeline
lo lee y lo une como dataset. En el dashboard, un botón *URL action* que abre el formulario
con el `cu` prellenado.

---

## 12. Plan de migración

| Fase | Entregable | Verificación |
|---|---|---|
| **1. Datos** | Glue Job de limpieza; `he_operaciones` en Athena | Los conteos coinciden con `meta` del original: `clean_rows`, `dropped_non_md_channel`, `dropped_invalid_rows` |
| **2. Features** | `he_features_operacion`, `he_features_cliente`, `he_perfiles` | Compara `avg_spread`, `total_volume_usd` y los 6 scores contra la hoja `04_Perfiles` del export original. **Tolerancia: 0.01** |
| **3. Pricing** | `he_grilla_pricing` | Para 20 clientes al azar, `probabilidad_aceptacion` coincide con la app en ≥ 4 decimales |
| **4. Modelos** | SageMaker job; `he_calendario` | El AUC del ensemble en el split out-of-time no cae >2pp respecto al original |
| **5. Semántica** | 18 datasets en SPICE + RLS | Un usuario de prueba por grupo ve exactamente su cartera |
| **6. Visuales** | 8 hojas | Revisión lado a lado con la app original, hoja por hoja |
| **7. Orquestación** | Step Function + EventBridge | Subir un libro a `raw/` refresca el dashboard en < 15 min |

### Criterios de aceptación

1. **Paridad numérica.** Los 6 scores, la probabilidad de aceptación y el spread recomendado
   coinciden con la app original para el 100% de una muestra de 50 clientes.
2. **Paridad de decisión.** Para los mismos 50 clientes, la lista "featured de hoy" ordenada
   por `score` tiene el mismo top-10 (el orden interno puede variar por empates).
3. **Seguridad.** Ningún trader puede ver una operación de otra cartera, ni por filtro, ni por
   drill-down, ni por exportación a CSV.
4. **Rendimiento.** Cada hoja carga en < 3 s con SPICE caliente.
5. **Trazabilidad.** La Hoja 7 permite a un auditor reconstruir por qué el modelo dio la
   probabilidad que dio, sin abrir código.

---

## 13. Errores conocidos que debes evitar

Estos son bugs reales que el código original ya corrigió. No los reintroduzcas.

1. **`dayfirst=True` global al parsear fechas.** Rompe las fechas ISO (`2026-05-12` se lee
   como 5 de diciembre). Usa la detección por regex de §3.3.
2. **Mezclar el universo de rangos de spread con el de márgenes.** Los rangos usan
   `moneda = 'USD/PEN' AND spread != 0`; los márgenes usan `producto IN ('Spot','TRADING')`.
   Son conjuntos distintos. Ver §5.6.
3. **Olvidar el `.shift(1)`** en `rolling_avg_spread_by_client`. Filtra el target.
4. **Columnas canónicas duplicadas.** `"Trader Cartera Actual"` y `"Nivel 1"` mapean ambas a
   `cartera`; sin resolución explícita obtienes un DataFrame de 2 columnas donde esperabas una Serie.
5. **`TRADING` tratado como producto propio.** Son spots USD/PEN. Se normalizan a `Spot` en
   todo el sistema, incluido el cálculo de márgenes.
6. **`cu` sin zero-padding.** `60657` y `0060657` son el mismo cliente. El join falla en silencio.
7. **RLS aplicado solo al dataset principal.** Debe aplicarse a los 6 datasets con `cartera`.
8. **Presentar la probabilidad de aceptación como si fuera un modelo entrenado.** No lo es.
   El disclaimer de §5.5 es obligatorio.

---

## 14. Entregables

1. Repositorio con: Glue Jobs (Python), SageMaker Processing script, definición de Step
   Function (ASL), DDL de Athena, y plantillas de QuickSight (`aws quicksight create-template`).
2. Los 18 datasets creados y con al menos una ingesta SPICE exitosa.
3. El análisis QuickSight con las 8 hojas, publicado como dashboard con permisos por grupo.
4. Un documento de **paridad**: tabla comparando 50 clientes app-vs-QuickSight en las métricas
   de §12, con las diferencias explicadas.
5. Runbook: cómo cargar un libro nuevo, cómo forzar un reentrenamiento, qué hacer si el
   esquema del Excel cambia.

---

*Fin del megaprompt. Toda fórmula en este documento es normativa. Ante una ambigüedad entre
este documento y una "mejora" que se te ocurra, implementa el documento y anota la mejora
como propuesta separada.*
