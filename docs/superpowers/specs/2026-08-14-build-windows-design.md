# Diseño — Reconstrucción del proceso de build de Windows

Fecha: 2026-08-14
Estado: **SUPERSEDIDO** (2026-08-14, mismo día)

> Este diseño se implementó y **se retiró**. El driver de 8 etapas que describe
> (`docs/build.py`, ~1100 líneas) nunca llegaba a ejecutarse: la construcción
> moría antes, en la detección del intérprete, porque sólo miraba el lanzador
> `py` y el `PATH`, y no ofrecía forma de indicar la ruta a mano.
>
> Lo reemplaza un `build.bat` autocontenido en
> [`tools/build/`](../../../tools/build/) — cuatro pasos, sin capa intermedia
> de Python, con `--python` como salida de emergencia. Ver
> [`tools/build/README.md`](../../../tools/build/README.md).
>
> Se conserva como registro histórico del razonamiento; **no describe el
> sistema actual**.

## Problema

`docs/build.bat` falla en la laptop de trabajo y no deja claro **dónde** falla.
Los tres síntomas reportados:

1. Errores de pip / SSL / proxy (red corporativa con inspección TLS).
2. El paso de PyInstaller falla o no produce `dist\HE\HE.exe`.
3. No hay forma de saber en qué etapa murió: los mensajes pasan volando y no
   queda registro.

Además hay un cuarto problema latente: no existe garantía de que un cambio
recién hecho en `kyo/`, `web/` o `launcher.py` entre realmente al `.exe`.

## Defectos concretos del script actual

| # | Defecto | Consecuencia |
|---|---------|--------------|
| 1 | Copia `packaging\Crear acceso directo.bat` y `packaging\LEEME.txt`, pero `packaging/` no existe en el repo | Las dos líneas `copy` no hacen nada, silenciosamente |
| 2 | No pasa `--clean` a PyInstaller | La caché de PyInstaller en `%LOCALAPPDATA%` sobrevive entre builds |
| 3 | No borra `__pycache__` del árbol | Bytecode viejo puede entrar al bundle |
| 4 | No verifica `errorlevel` después de PyInstaller | Un fallo de build se confunde con un fallo de copiado |
| 5 | El bundle de certificados sólo lee el almacén `ROOT` | Faltan los intermedios (`CA`), que es justo lo que aporta un proxy MITM |
| 6 | Una sola estrategia de pip; si falla, se acaba el script | No hay reintento con proxy ni con `--trusted-host` |
| 7 | Sin log en disco | No hay nada que revisar después del fallo |
| 8 | No valida que el `.exe` generado arranque | Un `hiddenimport` faltante se descubre recién en la máquina del usuario |
| 9 | No detecta el stub de Microsoft Store en `python` | `python -m venv` falla en silencio y todo lo posterior se cae en cascada |

## Alternativas consideradas

**A. Endurecer `build.bat` en su sitio.** Diff mínimo, sin archivos nuevos.
Rechazada: batch no puede hacer lo que más se necesita — capturar la salida de
cada intento de pip, clasificar el error y decidir el siguiente intento. El
manejo de errores serían docenas de `if errorlevel 1` y el streaming de salida
con captura simultánea exige trucos frágiles con archivos temporales.

**B. `build.bat` como entrada delgada + `docs/build.py` con la lógica.**
*Elegida.* Misma ergonomía (doble clic a un `.bat`), pero con excepciones,
`subprocess` y clasificación de errores reales. `build.py` usa **sólo la
biblioteca estándar** y corre con el Python **del sistema**, antes de que exista
el venv.

**C. `build.ps1` en PowerShell.** Rechazada: la ExecutionPolicy corporativa
bloquea scripts sin firmar. Introduce un modo de fallo nuevo en la máquina que
ya está fallando.

## Arquitectura

```
docs/build.bat          entrada; sólo localiza un Python válido y delega
   └── docs/build.py    driver de 8 etapas (stdlib únicamente)
          ├── docs/build-logs/build-YYYYMMDD-HHMMSS.log   (verboso, últimos 5)
          └── dist/HE/build-info.txt                      (sello de la build)
```

`build.bat` no contiene lógica de build. Su única responsabilidad es resolver
qué intérprete usar y pasarle el control a `build.py`, reenviando los flags.

### Selección de intérprete (`build.bat`)

Orden de preferencia, validando cada candidato con una ejecución real:

1. `py -3` (Python Launcher).
2. Cada resultado de `where python` cuyo path **no** contenga `WindowsApps`
   (descarta el stub de Microsoft Store).
3. Ídem con `where python3`.

Cada candidato se valida con `raise SystemExit(0 if version >= (3,10) else 1)`.
Si ninguno pasa, se imprime cómo instalar Python y se sale con código 1.

### Las 8 etapas (`build.py`)

Cada etapa imprime `[n/8] <título>`, un resultado explícito (`OK` / `FALLO`) y su
duración. Un fallo levanta `BuildError`, que lleva un texto de diagnóstico con
los siguientes pasos concretos.

1. **Comprobaciones previas** — Python ≥3.10 y de 64 bits; presencia de
   `launcher.py`, `requirements.txt`, `docs/HE.spec`, `docs/requirements-build.txt`,
   `web/`, `data/demo_operations.xlsx`, `docs/he.ico` (los tres últimos son
   `datas` del spec, y si faltan PyInstaller falla de forma críptica); espacio en
   disco; **aviso si el proyecto está bajo OneDrive**, que bloquea archivos
   durante la sincronización; aviso si la ruta es muy larga (MAX_PATH).

2. **Entorno virtual** — crea `.venv` si falta y lo **valida ejecutándolo**. Un
   venv a medio crear se borra y se rehace, en vez de arrastrar el error.

3. **Almacén de certificados** — genera `win_ca_bundle.pem` desde los almacenes
   `ROOT` **y `CA`** de Windows e informa cuántos certificados encontró.

4. **Dependencias** — escalera de estrategias, deteniéndose en la primera que
   funcione y anunciando cada intento:
   1. `--cert` con el bundle de Windows
   2. configuración por defecto
   3. `--proxy` desde `HTTPS_PROXY`/`HTTP_PROXY`
   4. `--trusted-host` para los hosts de PyPI

   La estrategia ganadora se recuerda en `.venv/.he-pip-strategy` y se prueba
   primero la próxima vez. Toda la salida de pip va al log. Si fallan las cuatro,
   se clasifica el error (SSL / 403 / DNS / timeout / permisos) y se imprime la
   guía correspondiente a ese error, no una genérica.

5. **Limpieza y manifiesto** — borra `build/`, `dist/`, todos los `__pycache__` y
   `.pyc` fuera de `.venv`; PyInstaller recibe `--clean` para vaciar su propia
   caché. Luego imprime el **manifiesto de entradas**: commit de git (y si hay
   cambios sin confirmar), y por cada uno de `kyo/`, `web/`, `launcher.py`,
   `main.py` el número de archivos y la fecha del más reciente. Así se *ve*, antes
   de construir, que el cambio recién hecho está entre las entradas.

6. **Construcción** — `python -m PyInstaller` (no el shim `pyinstaller.exe`, que
   se rompe si el venv se mueve). Salida completa al log; en consola, un
   contador de tiempo vivo más los hitos del build. Los avisos
   `Hidden import not found` se acumulan y se resumen al final. Verifica el
   código de retorno **y** la existencia de `HE.exe`.

7. **Prueba de arranque** — ejecuta `dist\HE\HE.exe` con `HE_NO_WINDOW=1` y exige
   `HE_READY=True` en la salida. Un `ModuleNotFoundError` aquí se traduce a "falta
   el hidden import X, agrégalo en docs/HE.spec". Después borra el `HE_data/` que
   la prueba genera junto al ejecutable, para que la carpeta a distribuir quede
   limpia.

8. **Informe** — tabla de etapas con estado y duración, tamaño de `dist\HE\`, ruta
   del log, y `dist/HE/build-info.txt` con fecha y commit para saber qué build
   está corriendo un usuario.

### Flags

- `--verbose` — vuelca toda la salida de PyInstaller y pip a consola.
- `--skip-deps` — salta las etapas 3 y 4 (útil cuando pip está bloqueado por red
  pero las dependencias ya están instaladas).

## Cambios fuera de `build.bat`

- **`run.bat`**: `PIP_CERT` se define y se usa dentro del mismo bloque `if` sin
  expansión retardada, así que `%PIP_CERT%` expande a vacío y pip corre con
  `--cert ""`. Rompe la primera instalación en red con proxy. Se corrige sacando
  la asignación fuera del bloque.
- **`.gitignore`**: agregar `docs/build-logs/`.

## Fuera de alcance

Decidido explícitamente con el usuario:

- No se genera ZIP de distribución.
- No se crean los archivos `packaging/` faltantes; en su lugar se eliminan las
  dos líneas `copy` muertas.

## Criterios de éxito

1. En un fallo, la consola dice en qué etapa numerada ocurrió y qué hacer.
2. Queda un log en disco enviable tal cual para diagnóstico.
3. Un cambio en `kyo/`, `web/` o `launcher.py` aparece en el manifiesto de la
   etapa 5 y en el `.exe` resultante.
4. Si el `.exe` no arranca, el build falla en la etapa 7 — no en la máquina del
   usuario final.
