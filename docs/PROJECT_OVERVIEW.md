# Human Edge (HE) — Visión general del proyecto

**Human Edge (HE)** es una aplicación de escritorio/web para una mesa de
trading FX (USD/PEN). El nombre del repositorio de trabajo es `KYO2`, pero el
producto —marca, archivos de entrada (`HE.html`, `HE.spec`), documentación—
se llama **Human Edge**. Su objetivo no es reemplazar el criterio del
trader, sino dejar de depender de que ese criterio viva solo en la cabeza de
dos o tres personas: consolida el historial de clientes, calibra
recomendaciones de precio con datos reales y prioriza a quién atender cada
día.

## El problema que resuelve

Antes de HE, el conocimiento de la cartera —qué cliente opera cuándo, a qué
precio se le puede cotizar, por qué se perdió tal cotización frente a la
competencia— vivía disperso: en la memoria de los traders senior, en hojas
sueltas, en reuniones para poner al día a alguien nuevo. Un trader que se
incorpora, o uno que necesita información de un cliente que no es el suyo, no
tenía dónde consultarlo. Cada cotización rechazada se perdía sin dejar
aprendizaje.

HE ataca esto con tres capacidades de cara al usuario —**Cotizador**,
**Calendario** y **Reporte FX**— sostenidas por una capa de datos e ingesta
que la mesa ya alimenta con su operar diario.

## Arquitectura

El backend sigue **DDD por contextos delimitados**: cada carpeta bajo `kyo/`
es un contexto de negocio, y dentro de cada uno el código se separa en
`domain` → `application` → `infrastructure` → `presentation` (solo cuando esa
capa existe). El detalle completo de la regla de dependencias está en
[`ARCHITECTURE.md`](ARCHITECTURE.md); aquí el resumen de qué hace cada
contexto:

| Contexto | Qué hace |
| --- | --- |
| `pricing` | Motor del Cotizador: benchmark de spread, probabilidad de aceptación, recomendación. |
| `forecasting` | Motor del Calendario: probabilidad de que un cliente opere un día dado. |
| `quotes` | Ciclo de vida de cotizaciones (capturadas, aceptadas, negociadas, rechazadas) y su importación. |
| `operations` | Carga, limpieza y features de operaciones ejecutadas (Excel/CSV). |
| `clients` | Perfiles y señales de comportamiento por cliente (actividad, riesgo, leads). |
| `market` | Datos FX de mercado y volatilidad, incluida ingesta intradía Bloomberg/BQuant. |
| `reports` | Reporte FX: cumplimiento contra metas comerciales cargadas localmente. |
| `agenda` | Compromisos comerciales por cliente, contactos y exportación ICS. |
| `shared` | Estado de proceso (`app_state`), base de datos SQLite y primitivas comunes. |

`kyo/bootstrap.py` es la raíz de composición (arma la app FastAPI y registra
todos los routers). `main.py` y `launcher.py` son los dos puntos de entrada:
`main.py` es el arranque estándar para Uvicorn; `launcher.py` es el lanzador
de escritorio (elige puerto libre, abre navegador, maneja proxys
corporativos) usado por el ejecutable Windows empaquetado con PyInstaller.

## Los tres pilares de producto

### Cotizador — pieza central

Dado un cliente, un producto, un monto y un spread propuesto, el Cotizador
responde: ¿qué probabilidad de aceptación tiene esa oferta?, ¿cuál es el
ingreso esperado?, ¿qué spread —conservador, recomendado o agresivo—
maximiza ese ingreso sin arriesgar la relación?

- **Benchmark de spread**: cascada mediana propia del cliente → modelo
  Random Forest entrenado sobre spreads históricos → mediana de cartera →
  20 bps de piso. Se ajusta con una prima de volatilidad cuando el contexto
  de mercado lo amerita.
- **Probabilidad de aceptación**: hoy una función de negocio transparente
  (parte de 0.55 y ajusta por gap vs. benchmark, urgencia, relación,
  sensibilidad al precio, régimen de mercado). Está en curso una
  calibración híbrida (regla base → heurística calibrada con datos →
  regresión logística explicable) que aprende directamente de las
  cotizaciones **aceptadas y rechazadas** capturadas en `quotes`, en vez de
  descartar los rechazos como se hacía antes. Ver
  [`2026-07-24-cotizador-auto-calibracion-design.md`](superpowers/specs/2026-07-24-cotizador-auto-calibracion-design.md).
- **Auto-calibración**: cada carga de operaciones o de cotizaciones
  rechazadas reentrena el benchmark y el modelo de aceptación en segundo
  plano, sin intervención manual y sin bloquear la carga.
- Documentación de la lógica completa (fórmulas, umbrales, ejemplos):
  [`COTIZADOR_GUIA.md`](COTIZADOR_GUIA.md).

### Calendario — priorización diaria

Responde, para cada cliente y día hábil: ¿qué probabilidad hay de que ese
cliente opere hoy? No predice precio ni confirma una operación; ordena la
cartera para que el trader sepa a quién llamar primero.

- Motor: ensemble 50/50 de **regresión logística** y **Gradient Boosting**
  sobre 12 variables construidas causalmente (solo con datos anteriores al
  día evaluado) — recencia, cadencia, actividad reciente, patrones de día
  de semana/mes. Con historial insuficiente cae a una fórmula heurística
  reproducible.
- Es, de los tres pilares, el que la mesa adoptó más rápido en el uso
  diario.
- **Checklist de seguimiento**: cada fila lleva dos casillas —Contactado y
  Cotizado— por cliente **y día**, para cerrar la otra mitad de la pregunta:
  ya sé a quién llamar primero, ¿a quién ya llamé? Se persisten en
  `client_followups` por `profileId` del trader (el mismo de Agenda), así
  que sobreviven a recargar el libro y a limpiar el navegador. "Cotizado" se
  deriva solo de una cotización guardada en `quotes` ese día; el trader puede
  forzarla o quitarla y su decisión vence al automático. La celda de cada día
  y el KPI muestran el avance (`3/8 contactados`).
  Salvedad: `quotes` no está scopeada por trader, así que esa evidencia
  automática es de la instalación, no del perfil.
- Documentación completa: [`FORECASTING_CALENDARIO_GUIA.md`](FORECASTING_CALENDARIO_GUIA.md).

### Reporte FX — cierre del ciclo

Consolida el desempeño de la mesa contra metas comerciales cargadas
localmente, reemplazando la hoja armada a mano al cierre de semana.

## Capacidades de soporte

- **Cotizaciones (`quotes`)**: captura y persiste el ciclo de vida completo
  de una cotización —`aceptada`, `rechazada`, `negociada`, `ejecutado`—
  junto con `motivo_rechazo`, `spread_competidor` y `contraoferta`. Esta es
  la fuente que alimenta la calibración de aceptación del Cotizador.
- **Clientes (`clients`)**: perfil conductual editable (nombre, sector,
  segmento y número de contacto), notas del equipo y "zona de confort" de
  spread por cliente.
- **Mercado y volatilidad (`market`)**: spot USD/PEN, ingesta intradía
  Bloomberg/BQuant (barras de 1 minuto), pronóstico HAR-RV sobre un modelo
  GARCH(1,1) para la prima de volatilidad que ajusta benchmark y
  aceptación.
- **Operaciones (`operations`)**: ingesta y limpieza del detalle de
  operaciones ejecutadas (Excel/CSV), que alimenta perfiles, benchmark y
  calendario.

## Frontend

`web/` es una app React sin paso de build: los `.jsx` se transpilan en el
navegador con Babel vendorizado (para poder correr offline). Vistas
principales: Inicio, Reporte FX, Calendario, Clientes, Cotizador,
Cotizaciones, Operaciones, Datos/Configuración/Cuenta. El estado, filtrado
por cartera y clientes `fetch` viven en `data.js`. Detalle de cada vista y
orden de carga de scripts: [`web/README.md`](../web/README.md).

## Cómo correrlo

Requiere **Python 3.12–3.14 de 64 bits**. El piso no es arbitrario: numpy 2.5 y
pandas 3 —las versiones sobre las que corre el proyecto— no publican ruedas para
Windows en versiones anteriores, así que en 3.10/3.11 pip no puede resolver las
dependencias. `run.bat` y `docs/build.bat` recorren las versiones instaladas y
eligen una que sirva, sin que haya que desinstalar nada.

```bash
uvicorn main:app --port 8502
# abrir http://localhost:8502/HE.html
```

En Windows, `run.bat` arranca el servidor (vía `launcher.py`) y abre el
navegador automáticamente; maneja proxys corporativos y certificados SSL
propios del entorno.

La ventana nativa de escritorio (WebView2) es **opcional**: vive en
`requirements-desktop.txt` y solo se usa con `HE_DESKTOP=1`. Se separó porque en
Windows arrastra `pythonnet` (necesita .NET) y `proxy-tools` (sin wheel, hay que
compilarlo), y su fallo detenía la construcción entera de una función que el
modo por defecto ni usa. Sin ella, el ejecutable abre el navegador del sistema.

### Construir el .exe

Todo el proceso vive en [`tools/build/`](../tools/build/) — ver su
[README](../tools/build/README.md).

```bat
tools\build\build.bat                              REM construcción normal
tools\build\build.bat --python "C:\...\python.exe" REM forzar el intérprete
tools\build\build.bat --skip-deps                  REM sin tocar pip
tools\build\build.bat --clean                      REM reconstrucción total
```

Requiere Python **3.11–3.14** de 64 bits en Windows. `build.bat` lo busca solo
(lanzador `py`, `PATH`, y las rutas de instalación habituales de python.org); si
aun así no lo encuentra, `--python` acepta la ruta a mano. El resultado es la
carpeta `dist\HE\`, que se distribuye comprimida en un ZIP: `HE.exe` no funciona
separado de `_internal\`.

Las versiones exactas con las que se empaqueta están en
`tools/build/constraints-build.txt`, para que el mismo commit produzca el mismo
ejecutable meses después. `tests/test_build_config.py` vigila que esa
configuración no se desincronice: rangos con techo, pines dentro de rango, el
rango de Python coherente entre `build.bat` y `run.bat`, y que los pines nativos
(numpy, scipy) no suban su piso de Python por encima de `PYMIN` sin avisar.

## Mapa de documentación

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — reglas DDD, lenguaje ubicuo, cómo extender el sistema.
- [`COTIZADOR_GUIA.md`](COTIZADOR_GUIA.md) — lógica y matemática completa del Cotizador.
- [`FORECASTING_CALENDARIO_GUIA.md`](FORECASTING_CALENDARIO_GUIA.md) — lógica y matemática completa del Calendario.
- [`BQUANT_EXPORT_GUIDE.md`](BQUANT_EXPORT_GUIDE.md) — flujo de exportación de datos intradía Bloomberg/BQuant.
- [`notebooks/`](notebooks) — notebooks ejecutables que documentan cada componente del backend con ejemplos.
- [`superpowers/specs/`](superpowers/specs) y [`superpowers/plans/`](superpowers/plans) — diseños y planes de features en curso o históricos.
