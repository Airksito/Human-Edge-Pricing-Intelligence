# Human Edge (HE)

Aplicación de escritorio/web para una mesa de trading FX (USD/PEN). Consolida el
historial de clientes, calibra recomendaciones de precio con datos reales y
prioriza a quién atender cada día — para que el criterio de la mesa deje de vivir
solo en la cabeza de dos o tres personas.

> **Nombres.** El repositorio se llama `KYO2` y el paquete de Python es `kyo/`,
> pero el producto —marca, punto de entrada (`HE.html`), ejecutable (`HE.exe`),
> documentación— es **Human Edge**. Son la misma cosa.

Backend en **FastAPI** con arquitectura DDD por contextos delimitados; frontend
en **React sin paso de build** (los `.jsx` se transpilan en el navegador con
Babel vendorizado, para poder correr offline). Se distribuye en Windows como un
ejecutable empaquetado con PyInstaller.

## Los tres pilares

| Pilar | Pregunta que responde |
| --- | --- |
| **Cotizador** | Dado un cliente, producto, monto y spread: ¿qué probabilidad de aceptación tiene la oferta, cuál es el ingreso esperado y qué spread lo maximiza sin arriesgar la relación? |
| **Calendario** | Para cada cliente y día hábil: ¿qué probabilidad hay de que opere hoy? Ordena la cartera y lleva el checklist de seguimiento (Contactado / Cotizado). |
| **Reporte FX** | ¿Cómo va la mesa contra las metas comerciales cargadas localmente? |

## Mapa de la aplicación

Cada vista del frontend habla con un contexto del backend por su propio grupo de
rutas. `clients` y `shared` no exponen API: son consumidos por los demás.

```mermaid
%%{init: {"theme":"base","themeVariables":{"primaryColor":"#F1F4F9","primaryBorderColor":"#E8ECF2","primaryTextColor":"#0E1726","lineColor":"#8A97AB","clusterBkg":"#F7F9FC","clusterBorder":"#E8ECF2","edgeLabelBackground":"#FFFFFF"}}}%%
flowchart TB
    subgraph WEB["🖥️ web/ · React sin paso de build"]
        SIM["Cotizador<br/>simulator.jsx"]
        CAL["Calendario<br/>calendar.jsx"]
        QUO["Cotizaciones<br/>quotes.jsx"]
        CLI["Clientes<br/>client.jsx"]
        REP["Reporte FX<br/>reports.jsx"]
        OPS["Operaciones · Datos<br/>operations.jsx"]
        HOM["Inicio · Shell<br/>home.jsx"]
    end

    subgraph BE["⚙️ kyo/ · FastAPI en el puerto 8502"]
        PRI["pricing<br/>/api/pricing/*"]
        FOR["forecasting<br/>/api/featured/*"]
        QTS["quotes<br/>/api/quotes/*"]
        OPR["operations<br/>/api/data/*<br/>/api/clients/*"]
        RPT["reports<br/>/api/reports/*"]
        MKT["market<br/>/api/market/*"]
        AGD["agenda<br/>/api/agenda/*"]
    end

    subgraph CORE["🧠 Estado y persistencia"]
        CLT["clients<br/>perfiles y señales"]
        ST["shared · app_state<br/>dataset activo en memoria"]
        DB[("SQLite<br/>data/kyo_data.db")]
    end

    SIM --> PRI
    CAL --> FOR
    QUO --> QTS
    CLI --> OPR
    REP --> RPT
    OPS --> OPR
    HOM --> MKT
    HOM --> AGD

    PRI --> ST
    FOR --> ST
    OPR --> ST
    OPR --> CLT
    QTS --> DB
    RPT --> DB
    AGD --> DB
    ST -.-> DB

    classDef ui fill:#E8EEFB,stroke:#0039A6,color:#0E1726
    classDef api fill:#E7F8EE,stroke:#04A745,color:#0E1726
    classDef state fill:#F1F4F9,stroke:#8A97AB,color:#0E1726
    classDef store fill:#FEF3DF,stroke:#E89B2E,color:#0E1726
    class SIM,CAL,QUO,CLI,REP,OPS,HOM ui
    class PRI,FOR,QTS,OPR,RPT,MKT,AGD api
    class CLT,ST state
    class DB store
```

`kyo/bootstrap.py` es la raíz de composición: arma la app FastAPI y registra los
siete routers. `main.py` y `launcher.py` son los dos adaptadores de entrada.

## Del archivo a la recomendación

Una carga de operaciones se procesa en dos fases. La **fase rápida** es la que
responde el upload; la **fase en segundo plano** reentrena benchmark y modelos
sin dejar a la mesa esperando.

```mermaid
%%{init: {"theme":"base","themeVariables":{"primaryColor":"#F1F4F9","primaryBorderColor":"#E8ECF2","primaryTextColor":"#0E1726","lineColor":"#8A97AB","clusterBkg":"#F7F9FC","clusterBorder":"#E8ECF2","edgeLabelBackground":"#FFFFFF"}}}%%
flowchart TB
    F["📄 Excel / CSV<br/>detalle de operaciones"] --> ING

    subgraph FAST["⚡ Fase rápida · responde el upload"]
        direction TB
        ING["ingest.load"] --> CLN["clean.normalize<br/>columnas, montos con formato,<br/>spread y ROF"]
        CLN --> FEA["features.build"]
        FEA --> PRO["profile.score"]
        PRO --> PAY["payload.build"]
    end

    PAY --> ST["app_state<br/>dataset activo en memoria"]
    ST --> UI["✅ La UI ya responde"]
    ST --> BI

    subgraph BG["🔄 Fase en segundo plano · no bloquea a la mesa"]
        direction TB
        BI["benchmark_index<br/>groupby + OLS por cliente"] --> ML["modelo de spread<br/>Random Forest · diagnóstico"]
        ML --> ACC["recalibración de aceptación<br/>desde la tabla quotes"]
        ACC --> FM["modelos del Calendario<br/>Logistic Regression + Gradient Boosting"]
    end

    FM -.->|actualiza| ST

    classDef src fill:#FEF3DF,stroke:#E89B2E,color:#0E1726
    classDef fast fill:#E7F8EE,stroke:#04A745,color:#0E1726
    classDef slow fill:#E8EEFB,stroke:#0039A6,color:#0E1726
    classDef state fill:#F1F4F9,stroke:#8A97AB,color:#0E1726
    class F src
    class ING,CLN,FEA,PRO,PAY fast
    class BI,ML,ACC,FM slow
    class ST,UI state
```

Los rechazos importados en `quotes` alimentan esa recalibración de aceptación:
son la mitad del aprendizaje que antes se perdía.

## Cómo se fija el spread

El benchmark degrada por escalones hasta el piso de 20 bps. La prima de
volatilidad se aplica **una sola vez**, sobre el escalón que gane.

```mermaid
%%{init: {"theme":"base","themeVariables":{"primaryColor":"#F1F4F9","primaryBorderColor":"#E8ECF2","primaryTextColor":"#0E1726","lineColor":"#8A97AB","edgeLabelBackground":"#FFFFFF"}}}%%
flowchart TB
    Q["Cliente · producto · monto"] --> E1{"¿índice con<br/>elasticidad propia?"}
    E1 -->|sí| S1["cliente_ajustado"]
    E1 -->|no| E2{"¿índice con<br/>elasticidad pooled?"}
    E2 -->|sí| S2["cliente_pool"]
    E2 -->|no| E3{"¿mediana plana<br/>del cliente?"}
    E3 -->|sí| S3["cliente_mediana"]
    E3 -->|no| E4{"¿mediana<br/>de cartera?"}
    E4 -->|sí| S4["cartera"]
    E4 -->|no| S5["fallback_default<br/>20 bps"]

    S1 --> V["+ prima de volatilidad<br/>según régimen de mercado"]
    S2 --> V
    S3 --> V
    S4 --> V
    S5 --> V
    V --> R["Spread en 3 tramos<br/>conservador · recomendado · agresivo"]
    R --> P["Probabilidad de aceptación<br/>+ ingreso esperado"]

    classDef ask fill:#F1F4F9,stroke:#8A97AB,color:#0E1726
    classDef step fill:#E7F8EE,stroke:#04A745,color:#0E1726
    classDef out fill:#E8EEFB,stroke:#0039A6,color:#0E1726
    classDef fb fill:#FEF1DC,stroke:#E89B2E,color:#0E1726
    classDef accept fill:#E7F8EE,stroke:#05BE50,color:#0E1726
    class E1,E2,E3,E4 ask
    class Q,V,R out
    class S1,S2,S3,S4 step
    class S5 fb
    class P accept
```

La lógica vive en `_effective_benchmark`
([`kyo/pricing/application/evaluation.py`](kyo/pricing/application/evaluation.py)),
que documenta la cascada en su docstring.

## Arquitectura

Regla de dependencias — `domain` no importa nada de las otras capas:

```mermaid
%%{init: {"theme":"base","themeVariables":{"primaryColor":"#F1F4F9","primaryBorderColor":"#E8ECF2","primaryTextColor":"#0E1726","lineColor":"#8A97AB","edgeLabelBackground":"#FFFFFF"}}}%%
flowchart LR
    P["presentation<br/>traduce HTTP a llamadas"] --> A["application<br/>casos de uso y modelos"]
    A --> D["domain<br/>políticas y objetos de negocio"]
    P -.-> I["infrastructure<br/>SQLite, APIs externas, archivos"]
    A -.-> I

    classDef l fill:#E7F8EE,stroke:#04A745,color:#0E1726
    classDef infra fill:#F1F4F9,stroke:#8A97AB,color:#0E1726
    class P,A,D l
    class I infra
```

Cada capa existe solo donde hace falta:

| Contexto | domain | application | infrastructure | presentation |
| --- | :---: | :---: | :---: | :---: |
| `pricing` | ✅ | ✅ | — | ✅ |
| `forecasting` | — | ✅ | — | ✅ |
| `quotes` | — | ✅ | ✅ | ✅ |
| `operations` | ✅ | ✅ | — | ✅ |
| `clients` | ✅ | ✅ | ✅ | — |
| `market` | — | ✅ | ✅ | ✅ |
| `reports` | ✅ | ✅ | ✅ | ✅ |
| `agenda` | ✅ | ✅ | ✅ | ✅ |
| `shared` | ✅ | ✅ | ✅ | — |

`tests/test_architecture.py` verifica esta regla automáticamente. El detalle y el
lenguaje ubicuo están en [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Requisitos

**Python 3.11–3.14 de 64 bits.** El rango no es arbitrario: numpy, scipy, pandas
y scikit-learn solo publican ruedas `cp311`–`cp314` en las versiones fijadas, y
fuera de ese rango pip no puede resolver las dependencias. `run.bat` y
`tools\build\build.bat` recorren las versiones instaladas y eligen una que
sirva, sin que haya que desinstalar nada.

## Cómo correrlo

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt --constraint tools/build/constraints-build.txt

uvicorn main:app --port 8502
# abrir http://localhost:8502/HE.html
```

`python main.py` hace lo mismo (levanta uvicorn en el puerto de
`kyo/settings.py`). Debe servirse por HTTP: Babel no transpila `.jsx` desde
`file://`.

### Windows

```bat
run.bat
```

Crea el entorno virtual si falta, instala dependencias, arranca el servidor
(vía `launcher.py`) y abre el navegador. Maneja proxys corporativos con
inspección SSL generando un bundle con los certificados raíz que Windows ya
confía, en vez de desactivar la verificación.

La ventana nativa de escritorio (WebView2) es **opcional** — vive en
`requirements-desktop.txt` y solo se activa con `HE_DESKTOP=1`. Sin ella, la app
abre el navegador del sistema.

### Dónde viven los datos

| | Desarrollo | Ejecutable Windows |
| --- | --- | --- |
| Base SQLite | `data/kyo_data.db` | `HE_data/kyo_data.db` |
| Archivos subidos | `data/uploads/` | `HE_data/uploads/` |
| Modelos entrenados | `data/featured_model.pkl` | `HE_data/featured_model.pkl` |
| Semilla de demo | `data/demo_operations.xlsx` | dentro de `_internal/`, solo lectura |

Todo lo escribible está en `.gitignore` salvo la semilla: el repositorio incluye
`data/demo_operations.xlsx` para que la app arranque con datos aunque no se haya
cargado nada. En el ejecutable, `HE_data/` se crea junto al `.exe` — nunca dentro
del bundle temporal que PyInstaller borra al cerrar. Si existe una carpeta
`KYO_data` de una versión anterior, se sigue usando.

## Estructura del repositorio

```text
kyo/              backend — un directorio por contexto de negocio (DDD)
  bootstrap.py    raíz de composición: arma la app FastAPI y registra routers
  pricing/        motor del Cotizador
  forecasting/    motor del Calendario
  quotes/         ciclo de vida de cotizaciones
  operations/     carga, limpieza y features de operaciones ejecutadas
  clients/        perfiles y señales de comportamiento
  market/         datos FX, volatilidad e ingesta intradía Bloomberg/BQuant
  reports/        Reporte FX contra metas comerciales
  agenda/         compromisos comerciales, contactos y export ICS
  shared/         estado de proceso, SQLite y primitivas comunes
web/              frontend React (sin build) — vistas, estilos y vendor/
tests/            suite pytest (482 tests)
tools/            utilitarios fuera del runtime (build, exportadores, consolidador)
docs/             documentación, notebooks y specs
main.py           entrada estándar para Uvicorn
launcher.py       lanzador de escritorio (puerto libre, navegador, proxys)
run.bat           arranque en Windows
```

## Tests

```bash
pytest tests -q
```

## Construir el ejecutable de Windows

```bat
tools\build\build.bat                              REM construcción normal
tools\build\build.bat --python "C:\...\python.exe" REM forzar el intérprete
tools\build\build.bat --skip-deps                  REM sin tocar pip
tools\build\build.bat --clean                      REM reconstrucción total
```

El resultado es la carpeta `dist\HE\`, que se distribuye comprimida en un ZIP:
`HE.exe` no funciona separado de `_internal\`. Las versiones exactas con las que
se empaqueta están fijadas en `tools/build/constraints-build.txt`, para que el
mismo commit produzca el mismo ejecutable meses después;
`tests/test_build_config.py` vigila que esa configuración no se desincronice.

Detalle completo: [`tools/build/README.md`](tools/build/README.md).

## Documentación

| Documento | Qué cubre |
| --- | --- |
| [`docs/PROJECT_OVERVIEW.md`](docs/PROJECT_OVERVIEW.md) | Visión general del producto, los tres pilares y la lógica de cada motor |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Reglas DDD, lenguaje ubicuo y cómo extender el sistema |
| [`docs/data-ingestion/README.md`](docs/data-ingestion/README.md) | Diccionario de tablas de entrada, mapeo de columnas y reglas de limpieza |
| [`docs/BQUANT_EXPORT_GUIDE.md`](docs/BQUANT_EXPORT_GUIDE.md) | Flujo de exportación de datos intradía Bloomberg/BQuant |
| [`docs/notebooks/`](docs/notebooks/) | Notebooks ejecutables que documentan cada componente del backend |
| [`docs/superpowers/`](docs/superpowers/) | Specs y planes de features, en curso e históricos |
| [`web/README.md`](web/README.md) | Runtime web: vistas, orden de carga de scripts y convenciones |
| [`tools/build/README.md`](tools/build/README.md) | Construcción del ejecutable de Windows |
| [`tools/consolidador_bancario/README.md`](tools/consolidador_bancario/README.md) | Consolidador bancario (herramienta aparte) |
| [`tools/calendar_model_export/README.md`](tools/calendar_model_export/README.md) | Exportación del modelo del Calendario |
