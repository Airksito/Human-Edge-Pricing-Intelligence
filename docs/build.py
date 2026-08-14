"""build.py — Constructor de HE.exe para Windows.

Lo invoca ``docs\\build.bat`` con el Python del SISTEMA (antes de que exista el
entorno virtual), así que aquí sólo se usa la biblioteca estándar.

El trabajo va en 8 etapas numeradas. Cada una dice si salió bien o mal y cuánto
tardó, y el detalle completo queda en ``docs\\build-logs\\``. Cuando algo falla,
el error se clasifica y se imprime qué hacer con ESE error — no un mensaje
genérico.

Uso:
    build.bat                 construcción normal
    build.bat --verbose       vuelca toda la salida de pip y PyInstaller
    build.bat --skip-deps     no toca pip (útil si la red bloquea PyPI)

Salida: dist\\HE\\  (carpeta lista para distribuir)
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

# El texto que va a consola se mantiene en ASCII: la consola de Windows usa
# cp850/cp437 y los acentos salen como basura o rompen el print. Los comentarios
# y docstrings sí llevan acentos (nunca se imprimen).
ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
VENV = ROOT / ".venv"
VENV_PY = VENV / "Scripts" / "python.exe"
SPEC = DOCS / "HE.spec"
DIST = ROOT / "dist" / "HE"
LOG_DIR = DOCS / "build-logs"
CA_BUNDLE = VENV / "win_ca_bundle.pem"
STRATEGY_MEMO = VENV / ".he-pip-strategy"

TOTAL_STEPS = 8
KEEP_LOGS = 5

# Rango soportado. El piso lo fija el set de dependencias, no un gusto: numpy
# 2.5 (al que resuelve `numpy>=1.26`) exige Python >=3.12, asi que en 3.10/3.11
# pip retrocede entre decenas de combinaciones numpy/pandas/scikit-learn y acaba
# en ResolutionImpossible tras varios minutos. El techo lo fija pythonnet
# (<3.15) y PyInstaller (<3.16).
# ESTE es el rango que build.bat replica: si cambias uno, cambia el otro.
MIN_PYTHON = (3, 12)
MAX_PYTHON = (3, 14)
CONSTRAINTS = None  # docs/constraints-build.txt, salvo con --latest

# Carpetas que nunca se recorren al limpiar caches ni al medir el codigo fuente.
SKIP_DIRS = {".venv", "venv", ".git", "node_modules", "dist", "build",
             ".pytest_cache", ".mypy_cache", "__pycache__"}


class BuildError(Exception):
    """Fallo de una etapa. `detail` explica que hacer con este error concreto."""

    def __init__(self, message: str, detail: str = ""):
        super().__init__(message)
        self.detail = detail


# --------------------------------------------------------------------------
# Consola y log
# --------------------------------------------------------------------------
class Reporter:
    """Escribe a consola (resumido) y al log (todo)."""

    def __init__(self, log_path: Path, verbose: bool):
        self.verbose = verbose
        self.log_path = log_path
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = log_path.open("w", encoding="utf-8", errors="replace")
        self._lock = threading.Lock()
        self._ticking = False
        self._tick_len = 0
        # El contador vivo se pinta con "\r", que solo tiene sentido en una
        # consola. Si la salida esta redirigida a un archivo, se omite para no
        # llenarlo de basura.
        try:
            self._interactive = sys.stdout.isatty()
        except (AttributeError, ValueError):
            self._interactive = False

    # --- log ---
    def file_only(self, text: str) -> None:
        with self._lock:
            self._fh.write(text if text.endswith("\n") else text + "\n")
            self._fh.flush()

    # --- consola + log ---
    def out(self, text: str = "") -> None:
        with self._lock:
            self._clear_tick()
            print(text, flush=True)
            self._fh.write(text + "\n")
            self._fh.flush()

    def info(self, text: str) -> None:
        self.out("    " + text)

    def ok(self, text: str) -> None:
        self.out("    OK   " + text)

    def warn(self, text: str) -> None:
        self.out("    AVISO  " + text)

    def step(self, number: int, title: str) -> None:
        self.out("")
        self.out("[%d/%d] %s" % (number, TOTAL_STEPS, title))
        self.out("-" * 64)

    # --- contador vivo, para que un proceso largo no parezca colgado ---
    def tick(self, text: str) -> None:
        if not self._interactive:
            return
        with self._lock:
            line = "    " + text
            pad = max(0, self._tick_len - len(line))
            sys.stdout.write("\r" + line + " " * pad)
            sys.stdout.flush()
            self._tick_len = len(line)
            self._ticking = True

    def _clear_tick(self) -> None:
        if self._ticking:
            sys.stdout.write("\r" + " " * self._tick_len + "\r")
            sys.stdout.flush()
            self._ticking = False
            self._tick_len = 0

    def close(self) -> None:
        with self._lock:
            self._clear_tick()
            self._fh.close()


class Heartbeat:
    """Hilo que refresca el contador de tiempo mientras corre un subproceso."""

    def __init__(self, rep: Reporter, label: str):
        self.rep = rep
        self.label = label
        self.detail = ""
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._start = time.monotonic()

    def _run(self) -> None:
        while not self._stop.wait(1.0):
            elapsed = time.monotonic() - self._start
            suffix = ("  " + self.detail) if self.detail else ""
            self.rep.tick("%s  %s%s" % (self.label, fmt_duration(elapsed), suffix))

    def __enter__(self) -> "Heartbeat":
        if not self.rep.verbose:
            self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=2.0)


def fmt_duration(seconds: float) -> str:
    seconds = int(seconds)
    if seconds < 60:
        return "%ds" % seconds
    if seconds < 3600:
        return "%dm %02ds" % (seconds // 60, seconds % 60)
    return "%dh %02dm" % (seconds // 3600, (seconds % 3600) // 60)


def fmt_size(num_bytes: int) -> str:
    value = float(num_bytes)
    for unit in ("B", "KB", "MB"):
        if value < 1024:
            return "%.0f %s" % (value, unit)
        value /= 1024
    return "%.1f GB" % value


# --------------------------------------------------------------------------
# Ejecucion de subprocesos
# --------------------------------------------------------------------------
def stream(cmd: list[str], rep: Reporter, label: str,
           surface=None, cwd: Path | None = None,
           env: dict | None = None) -> tuple[int, list[str]]:
    """Corre `cmd` volcando su salida al log y un resumen a consola.

    `surface(line)` decide que lineas merecen aparecer en consola: devuelve el
    texto a mostrar, o None para dejarla solo en el log. Devuelve el codigo de
    salida y todas las lineas capturadas.
    """
    rep.file_only("\n$ " + " ".join(cmd) + "\n")
    lines: list[str] = []
    try:
        proc = subprocess.Popen(
            cmd, cwd=str(cwd or ROOT), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
        )
    except FileNotFoundError as exc:
        raise BuildError(
            "No se pudo ejecutar: %s" % cmd[0],
            "El archivo no existe. Detalle: %s" % exc,
        ) from exc

    with Heartbeat(rep, label) as beat:
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = raw.rstrip("\n")
            lines.append(line)
            rep.file_only(line)
            if rep.verbose:
                rep.out("    | " + line)
                continue
            shown = surface(line) if surface else None
            if shown:
                rep.out("    " + shown)
            elif line.strip():
                beat.detail = line.strip()[:58]
        proc.wait()
    return proc.returncode, lines


# --------------------------------------------------------------------------
# Etapa 1 — comprobaciones previas
# --------------------------------------------------------------------------
REQUIRED_INPUTS = [
    ("launcher.py", "punto de entrada del ejecutable"),
    ("main.py", "app FastAPI"),
    ("requirements.txt", "dependencias de runtime"),
    ("docs/HE.spec", "receta de PyInstaller"),
    ("docs/requirements-build.txt", "dependencias de construccion"),
    ("docs/constraints-build.txt", "versiones exactas con las que se construye"),
    ("docs/he.ico", "icono del ejecutable"),
    ("web", "interfaz (se empaqueta dentro del exe)"),
    ("data/demo_operations.xlsx", "datos demo (se empaquetan dentro del exe)"),
    ("kyo", "codigo de la aplicacion"),
]


def stage_preflight(rep: Reporter) -> None:
    if sys.version_info[:2] < MIN_PYTHON:
        raise BuildError(
            "Python %d.%d o superior es necesario (este es %d.%d)"
            % (MIN_PYTHON[0], MIN_PYTHON[1], *sys.version_info[:2]),
            "Las dependencias actuales (numpy 2.5, pandas 3) no publican ruedas\n"
            "para Python %d.%d en Windows, asi que pip no puede resolverlas.\n\n"
            "Que hacer:\n"
            "  1. Instala Python %d.%d desde https://www.python.org/downloads/windows/\n"
            "     (elige 'Windows installer (64-bit)').\n"
            "  2. Marca 'Add python.exe to PATH' durante la instalacion.\n"
            "  3. Puedes dejar la version vieja instalada: build.bat elige sola la\n"
            "     que sirve.\n"
            "  4. Cierra esta ventana, abre una nueva y vuelve a correr build.bat."
            % (*sys.version_info[:2], MIN_PYTHON[0], MIN_PYTHON[1]),
        )
    if sys.version_info[:2] > MAX_PYTHON:
        raise BuildError(
            "Python %d.%d es mas nuevo de lo que este proyecto soporta (hasta %d.%d)"
            % (*sys.version_info[:2], MAX_PYTHON[0], MAX_PYTHON[1]),
            "PyInstaller y pythonnet aun no publican soporte para esta version.\n\n"
            "Que hacer: instala Python %d.%d (puedes tener varias a la vez;\n"
            "build.bat elige sola la que sirve) y vuelve a lanzar."
            % (MAX_PYTHON[0], MAX_PYTHON[1]),
        )
    if sys.maxsize <= 2 ** 32:
        raise BuildError(
            "Este Python es de 32 bits",
            "HE necesita Python de 64 bits (pandas/scikit-learn no caben en 32).\n"
            "Desinstala el de 32 bits e instala 'Windows installer (64-bit)'.",
        )
    rep.ok("Python %s (64-bit)" % sys.version.split()[0])
    rep.info("Interprete: %s" % sys.executable)

    missing = [(rel, why) for rel, why in REQUIRED_INPUTS if not (ROOT / rel).exists()]
    if missing:
        raise BuildError(
            "Faltan archivos del proyecto: " + ", ".join(rel for rel, _ in missing),
            "Estos archivos son entradas de la construccion:\n"
            + "\n".join("  %-32s %s" % (rel, why) for rel, why in missing)
            + "\n\nSi clonaste el repo a medias o borraste algo, recupera con:\n"
              "  git status\n  git checkout -- <archivo>",
        )
    rep.ok("Archivos del proyecto completos (%d entradas)" % len(REQUIRED_INPUTS))

    free = shutil.disk_usage(str(ROOT)).free
    if free < 2 * 1024 ** 3:
        raise BuildError(
            "Espacio libre insuficiente: %s" % fmt_size(free),
            "La construccion necesita ~3 GB entre el entorno virtual, la carpeta\n"
            "temporal build\\ y la salida dist\\. Libera espacio y reintenta.",
        )
    if free < 5 * 1024 ** 3:
        rep.warn("Poco espacio libre (%s). Se recomiendan 5 GB." % fmt_size(free))
    else:
        rep.ok("Espacio libre: %s" % fmt_size(free))

    # OneDrive sincroniza en segundo plano y bloquea archivos justo cuando
    # PyInstaller los esta escribiendo: el sintoma es un PermissionError
    # aleatorio a mitad del build, distinto en cada intento.
    if any("onedrive" in part.lower() for part in ROOT.parts):
        rep.warn("El proyecto esta dentro de OneDrive: %s" % ROOT)
        rep.info("OneDrive bloquea archivos al sincronizar y puede romper el build")
        rep.info("a la mitad, con errores de permisos distintos en cada intento.")
        rep.info("Si falla la etapa 6, pausa la sincronizacion de OneDrive o mueve")
        rep.info("el proyecto a una ruta local (por ejemplo C:\\dev\\HE).")

    # Windows corta rutas en 260 caracteres salvo que este habilitado el soporte
    # largo; PyInstaller genera rutas profundas debajo de build\.
    if len(str(ROOT)) > 120:
        rep.warn("La ruta del proyecto es larga (%d caracteres)." % len(str(ROOT)))
        rep.info("Si la etapa 6 falla por rutas invalidas, mueve el proyecto a C:\\dev\\HE.")


# --------------------------------------------------------------------------
# Etapa 2 — entorno virtual
# --------------------------------------------------------------------------
def _venv_works() -> bool:
    if not VENV_PY.exists():
        return False
    try:
        done = subprocess.run(
            [str(VENV_PY), "-c", "import sys; print(sys.version)"],
            capture_output=True, timeout=60,
        )
        return done.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def stage_venv(rep: Reporter) -> None:
    if _venv_works():
        rep.ok("Entorno virtual existente y funcional (.venv)")
        return

    if VENV.exists():
        rep.warn("El entorno virtual esta incompleto o roto: se recrea desde cero.")
        shutil.rmtree(str(VENV), ignore_errors=True)
        if VENV.exists():
            raise BuildError(
                "No se pudo borrar .venv",
                "Windows tiene archivos de .venv bloqueados. Cierra HE.exe, cualquier\n"
                "consola con el entorno activado y tu editor, y reintenta. Si sigue,\n"
                "borra la carpeta .venv a mano desde el Explorador.",
            )

    rep.info("Creando entorno virtual (.venv)...")
    done = subprocess.run([sys.executable, "-m", "venv", str(VENV)],
                          capture_output=True, text=True, errors="replace")
    rep.file_only(done.stdout + done.stderr)
    if done.returncode != 0 or not _venv_works():
        raise BuildError(
            "No se pudo crear el entorno virtual",
            "Salida de 'python -m venv':\n" + (done.stdout + done.stderr).strip()
            + "\n\nCausa habitual: el 'python' encontrado es el stub de Microsoft Store,\n"
              "que no es un interprete real. Instala Python desde python.org y marca\n"
              "'Add python.exe to PATH'.",
        )
    rep.ok("Entorno virtual creado")


# --------------------------------------------------------------------------
# Etapa 3 — certificados de Windows
# --------------------------------------------------------------------------
def stage_certificates(rep: Reporter) -> Path | None:
    """Exporta los certificados en los que Windows ya confia a un bundle PEM.

    Las redes con inspeccion TLS (Netskope, Zscaler, etc.) reemplazan el
    certificado de PyPI por uno propio. Windows confia en su raiz porque la
    empresa la instalo, pero pip trae su propia lista y no la ve. En vez de
    desactivar la verificacion, le pasamos lo que Windows ya considera valido.

    Se leen DOS almacenes: ROOT (raices) y CA (intermedios). El script anterior
    solo leia ROOT, y el certificado del proxy suele ser un intermedio.
    """
    import ssl

    if not hasattr(ssl, "enum_certificates"):
        rep.warn("Esta plataforma no expone el almacen de certificados de Windows.")
        return None

    pem_blocks: list[str] = []
    counts: dict[str, int] = {}
    for store in ("ROOT", "CA"):
        try:
            entries = ssl.enum_certificates(store)
        except Exception as exc:  # noqa: BLE001 - almacen ausente o sin permisos
            rep.warn("No se pudo leer el almacen %s: %s" % (store, exc))
            counts[store] = 0
            continue
        found = 0
        for der, encoding, trust in entries:
            if encoding != "x509_asn":
                continue
            # trust es True (sirve para todo) o un set de OIDs. Un set vacio
            # significa que Windows lo tiene explicitamente deshabilitado.
            if isinstance(trust, (set, frozenset)) and not trust:
                continue
            try:
                pem_blocks.append(ssl.DER_cert_to_PEM_cert(der))
                found += 1
            except Exception:  # noqa: BLE001 - certificado corrupto, se ignora
                continue
        counts[store] = found

    total = sum(counts.values())
    if total == 0:
        rep.warn("No se encontro ningun certificado en el almacen de Windows.")
        return None

    CA_BUNDLE.parent.mkdir(parents=True, exist_ok=True)
    CA_BUNDLE.write_text("".join(pem_blocks), encoding="ascii")
    rep.ok("Bundle de certificados: %d raiz + %d intermedios"
           % (counts.get("ROOT", 0), counts.get("CA", 0)))
    rep.info("Archivo: %s" % CA_BUNDLE.relative_to(ROOT))
    return CA_BUNDLE


# --------------------------------------------------------------------------
# Etapa 4 — dependencias
# --------------------------------------------------------------------------
def _pip_strategies(bundle: Path | None) -> list[tuple[str, list[str]]]:
    """Formas de llegar a PyPI, de la mas correcta a la mas permisiva."""
    options: list[tuple[str, list[str]]] = []
    if bundle is not None:
        options.append(("certificados de Windows", ["--cert", str(bundle)]))
    options.append(("configuracion por defecto", []))

    proxy = (os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
             or os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy"))
    if proxy:
        options.append(("proxy de la variable de entorno", ["--proxy", proxy]))

    # Ultimo recurso: no verificar el certificado de los hosts de PyPI. Los
    # paquetes siguen validandose por hash contra el indice, asi que el riesgo
    # es acotado, pero es lo ultimo que se intenta.
    options.append((
        "hosts de PyPI como confiables (sin verificar TLS)",
        ["--trusted-host", "pypi.org",
         "--trusted-host", "files.pythonhosted.org",
         "--trusted-host", "pypi.python.org"],
    ))
    return options


def _diagnose_pip(output: str) -> str:
    """Traduce el fallo de pip a una causa concreta y su siguiente paso."""
    low = output.lower()
    if "certificate_verify_failed" in low or "sslcertverificationerror" in low \
            or "sslerror" in low or "certificate verify failed" in low:
        return (
            "Causa: la red corporativa inspecciona TLS y pip rechaza su certificado.\n"
            "Que hacer:\n"
            "  1. Pide a Sistemas el certificado raiz de la empresa en formato .pem\n"
            "     y guardalo; luego corre en esta consola:\n"
            "       set PIP_CERT=C:\\ruta\\al\\certificado.pem\n"
            "     y vuelve a lanzar build.bat.\n"
            "  2. O conectate a una red sin inspeccion (hotspot del telefono) para\n"
            "     esta primera instalacion; despues ya no hace falta.\n"
            "  3. Si las dependencias YA estan instaladas, salta este paso:\n"
            "       build.bat --skip-deps"
        )
    if "403" in low and ("forbidden" in low or "proxy" in low):
        return (
            "Causa: el proxy corporativo esta bloqueando el acceso a PyPI (403).\n"
            "Que hacer: pide a Sistemas que habiliten pypi.org y\n"
            "files.pythonhosted.org, o corre build.bat conectado a otra red."
        )
    if "407" in low or "proxy authentication" in low:
        return (
            "Causa: el proxy exige autenticacion (407).\n"
            "Que hacer: define el proxy con tus credenciales antes de lanzar:\n"
            "  set HTTPS_PROXY=http://usuario:clave@proxy.empresa.com:8080\n"
            "  build.bat"
        )
    if "getaddrinfo failed" in low or "nameresolutionerror" in low \
            or "failed to resolve" in low or "no address associated" in low:
        return (
            "Causa: no hay resolucion DNS hacia PyPI (sin red, o VPN caida).\n"
            "Que hacer: verifica la conexion, conecta la VPN si tu red la exige,\n"
            "y reintenta."
        )
    if "readtimeouterror" in low or "timed out" in low or "connecttimeout" in low:
        return (
            "Causa: la conexion a PyPI agota el tiempo de espera.\n"
            "Que hacer: reintenta (a veces basta), o usa otra red. La descarga\n"
            "completa ronda los 300 MB."
        )
    if "resolutionimpossible" in low or "conflicting dependencies" in low:
        return (
            "Causa: pip no encontro un conjunto de versiones que encaje entre si.\n"
            "Casi siempre es la version de Python: numpy 2.5 y pandas 3 exigen\n"
            "Python %d.%d o superior, y en versiones anteriores pip retrocede entre\n"
            "decenas de combinaciones hasta rendirse.\n"
            "Que hacer:\n"
            "  1. Comprueba con que Python corrio (la linea 'Interprete:' arriba).\n"
            "  2. Si es anterior a %d.%d, instala esa version y relanza build.bat:\n"
            "     elige sola la que sirve entre las instaladas.\n"
            "  3. Si ya usa la correcta, prueba  build.bat --latest  por si un pin\n"
            "     de docs\\constraints-build.txt quedo viejo."
            % (MIN_PYTHON[0], MIN_PYTHON[1], MIN_PYTHON[0], MIN_PYTHON[1])
        )
    if "no matching distribution" in low or "could not find a version" in low:
        return (
            "Causa: PyPI no ofrece una version compatible con este Python.\n"
            "Que hacer: se necesita Python %d.%d-%d.%d. Instala esa version y\n"
            "relanza build.bat, que elige sola la que sirve entre las instaladas."
            % (MIN_PYTHON[0], MIN_PYTHON[1], MAX_PYTHON[0], MAX_PYTHON[1])
        )
    if "pythonnet" in low or "clr_loader" in low or "proxy_tools" in low \
            or "proxy-tools" in low:
        return (
            "Causa: fallo una dependencia de la ventana nativa (pywebview).\n"
            "Que hacer: nada. Esa parte es OPCIONAL y ya no detiene la\n"
            "construccion; el .exe abre el navegador del sistema, que es el modo\n"
            "por defecto de Human Edge. Si ves este mensaje como error fatal, el\n"
            "build es de una version anterior a esta separacion."
        )
    if "access is denied" in low or "winerror 5" in low or "permissionerror" in low:
        return (
            "Causa: Windows bloqueo un archivo mientras pip escribia.\n"
            "Que hacer: cierra HE.exe y los editores abiertos, pausa OneDrive si el\n"
            "proyecto esta dentro, y reintenta. Si persiste, agrega la carpeta del\n"
            "proyecto a las exclusiones de Windows Defender."
        )
    return (
        "No se reconocio la causa exacta. El detalle completo esta en el log:\n"
        "revisa las ultimas lineas y buscalas junto con 'pip'."
    )


def _surface_pip(line: str) -> str | None:
    stripped = line.strip()
    if stripped.startswith(("Collecting ", "Downloading ", "Building wheel", "ERROR:")):
        return stripped[:100]
    if stripped.startswith("Successfully installed"):
        return stripped[:100]
    return None


def stage_dependencies(rep: Reporter, bundle: Path | None) -> None:
    base = [
        str(VENV_PY), "-m", "pip", "install",
        "--disable-pip-version-check", "--no-input",
        "--timeout", "60", "--retries", "3",
        "-r", str(ROOT / "requirements.txt"),
        "-r", str(DOCS / "requirements-build.txt"),
    ]
    # Fijar las versiones exactas evita que pip retroceda entre decenas de
    # combinaciones (lo que hacia el build lento y fragil) y que dos builds del
    # mismo commit instalen cosas distintas con meses de diferencia.
    if CONSTRAINTS is not None and CONSTRAINTS.exists():
        base += ["--constraint", str(CONSTRAINTS)]
        rep.info("Versiones fijadas por %s (usa --latest para ignorarlas)"
                 % CONSTRAINTS.name)
    else:
        rep.warn("Sin fijar versiones: pip instalara lo mas nuevo publicado hoy.")
    strategies = _pip_strategies(bundle)

    # Probar primero la estrategia que funciono la vez pasada: en una red que
    # rompe pip, cada intento fallido cuesta un minuto largo de timeouts.
    if STRATEGY_MEMO.exists():
        try:
            remembered = STRATEGY_MEMO.read_text(encoding="utf-8").strip()
        except OSError:
            remembered = ""
        for index, (name, _) in enumerate(strategies):
            if name == remembered and index > 0:
                strategies.insert(0, strategies.pop(index))
                rep.info("Se probara primero lo que funciono la vez pasada: %s" % name)
                break

    last_output = ""
    for attempt, (name, extra) in enumerate(strategies, start=1):
        rep.info("Intento %d/%d: %s" % (attempt, len(strategies), name))
        code, lines = stream(base + extra, rep,
                             label="descargando e instalando...",
                             surface=_surface_pip)
        last_output = "\n".join(lines)
        if code == 0:
            try:
                STRATEGY_MEMO.write_text(name, encoding="utf-8")
            except OSError:
                pass
            rep.ok("Dependencias instaladas (%s)" % name)
            _install_optional_desktop(rep, extra)
            return
        rep.warn("Fallo con %s. Probando la siguiente forma de conectar..." % name)

    raise BuildError(
        "No se pudieron instalar las dependencias (%d intentos)" % len(strategies),
        _diagnose_pip(last_output)
        + "\n\nUltimas lineas de pip:\n"
        + "\n".join("  " + ln for ln in last_output.splitlines()[-12:]),
    )


def _install_optional_desktop(rep: Reporter, extra: list[str]) -> None:
    """Ventana nativa (pywebview). Su fallo NO puede detener la construccion.

    En Windows arrastra pythonnet (necesita .NET) y proxy-tools (sin wheel, hay
    que compilarlo desde el sdist). Cualquiera de los dos falla en redes
    corporativas, y antes eso mataba el build entero por una funcion opcional
    que el modo por defecto ni usa: launcher._run_browser abre el navegador del
    sistema con la stdlib.
    """
    req = ROOT / "requirements-desktop.txt"
    if not req.exists():
        return
    cmd = [
        str(VENV_PY), "-m", "pip", "install",
        "--disable-pip-version-check", "--no-input",
        "--timeout", "60", "--retries", "1",
        "-r", str(req),
    ] + extra
    code, _ = stream(cmd, rep, label="ventana nativa (opcional)...",
                     surface=_surface_pip)
    if code == 0:
        rep.ok("Ventana nativa disponible (pywebview)")
    else:
        rep.warn("No se instalo pywebview: el .exe abrira el navegador del sistema.")
        rep.info("Es el modo por defecto de Human Edge; no se pierde ninguna pantalla.")


def verify_toolchain(rep: Reporter) -> None:
    """Con --skip-deps hay que confirmar que las herramientas ya estan."""
    if not _venv_works():
        raise BuildError(
            "No hay entorno virtual utilizable",
            "--skip-deps asume que .venv ya tiene las dependencias. Lanza build.bat\n"
            "sin ese flag para crearlo e instalarlas.",
        )
    done = subprocess.run(
        [str(VENV_PY), "-c",
         "import PyInstaller, fastapi, pandas, sklearn; print(PyInstaller.__version__)"],
        capture_output=True, text=True, errors="replace",
    )
    rep.file_only(done.stdout + done.stderr)
    if done.returncode != 0:
        raise BuildError(
            "Faltan dependencias en el entorno virtual",
            "Se uso --skip-deps pero el entorno no tiene todo lo necesario:\n"
            + done.stderr.strip()
            + "\n\nLanza build.bat sin --skip-deps para instalarlas.",
        )
    rep.ok("Dependencias ya presentes (PyInstaller %s)" % done.stdout.strip())


# --------------------------------------------------------------------------
# Etapa 5 — limpieza y manifiesto de entradas
# --------------------------------------------------------------------------
def _purge_caches(rep: Reporter) -> None:
    removed_dirs = 0
    removed_files = 0
    for base in (ROOT / "build", ROOT / "dist"):
        if base.exists():
            shutil.rmtree(str(base), ignore_errors=True)
            if base.exists():
                raise BuildError(
                    "No se pudo borrar %s" % base.name,
                    "Windows tiene archivos bloqueados. Cierra HE.exe si esta corriendo\n"
                    "(incluida cualquier ventana de consola suya) y reintenta.",
                )
            rep.info("Borrado %s\\" % base.name)

    # Bytecode viejo: si un .pyc sobrevive a un cambio en el .py, PyInstaller
    # puede empaquetar la version anterior. Esta es la causa numero uno de
    # "construi de nuevo y mi cambio no aparece".
    for dirpath, dirnames, filenames in os.walk(str(ROOT)):
        if "__pycache__" in dirnames:
            shutil.rmtree(os.path.join(dirpath, "__pycache__"), ignore_errors=True)
            removed_dirs += 1
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if name.endswith((".pyc", ".pyo")):
                try:
                    os.remove(os.path.join(dirpath, name))
                    removed_files += 1
                except OSError:
                    pass
    rep.ok("Cache de Python borrada: %d carpetas __pycache__, %d archivos sueltos"
           % (removed_dirs, removed_files))


def _git(*args: str) -> str:
    try:
        done = subprocess.run(["git", *args], cwd=str(ROOT), capture_output=True,
                              text=True, errors="replace", timeout=20)
        return done.stdout.strip() if done.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _tree_stats(path: Path) -> tuple[int, float, str]:
    """(numero de archivos, mtime mas reciente, archivo mas reciente)."""
    count = 0
    newest = 0.0
    newest_name = ""
    if path.is_file():
        stat = path.stat()
        return 1, stat.st_mtime, path.name
    for dirpath, dirnames, filenames in os.walk(str(path)):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if name.startswith(".") or name.endswith((".pyc", ".pyo")):
                continue
            full = os.path.join(dirpath, name)
            try:
                mtime = os.path.getmtime(full)
            except OSError:
                continue
            count += 1
            if mtime > newest:
                newest = mtime
                newest_name = os.path.relpath(full, str(ROOT))
    return count, newest, newest_name


def stage_clean_and_manifest(rep: Reporter) -> dict:
    _purge_caches(rep)

    commit = _git("rev-parse", "--short", "HEAD") or "(sin git)"
    dirty = bool(_git("status", "--porcelain"))
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")

    rep.out("")
    rep.info("Codigo fuente que entra en ESTA construccion:")
    label = commit + (" + cambios sin confirmar" if dirty else "")
    if branch:
        label = "%s  [%s]" % (label, branch)
    rep.info("  %-14s %s" % ("commit git", label))

    newest_overall = 0.0
    for rel in ("kyo", "web", "launcher.py", "main.py"):
        target = ROOT / rel
        if not target.exists():
            continue
        count, mtime, name = _tree_stats(target)
        newest_overall = max(newest_overall, mtime)
        when = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M") if mtime else "?"
        if target.is_file():
            rep.info("  %-14s %s" % (rel, when))
        else:
            rep.info("  %-14s %4d archivos, ultimo cambio %s  (%s)"
                     % (rel + "\\", count, when, name))
    rep.out("")
    rep.info("Si tu cambio no aparece arriba, no lo guardaste o esta en otra carpeta.")
    return {"commit": commit, "dirty": dirty, "branch": branch,
            "newest_source": newest_overall}


# --------------------------------------------------------------------------
# Etapa 6 — PyInstaller
# --------------------------------------------------------------------------
# Hitos que se muestran en consola, la primera vez que aparecen. Se buscan como
# SUBCADENA y no con startswith a proposito: PyInstaller 6.x antepone los
# milisegundos transcurridos a cada linea ("1234 INFO: Analyzing ..."), asi que
# anclar al principio haria que ningun hito se mostrara nunca.
_MILESTONES = (
    ("INFO: Analyzing", "analizando imports..."),
    ("INFO: Building PYZ", "empaquetando modulos de Python"),
    ("INFO: Building PKG", "empaquetando recursos"),
    ("INFO: Building EXE", "generando HE.exe"),
    ("INFO: Building COLLECT", "copiando dependencias a dist\\HE (lo mas lento)"),
)
_HIDDEN_IMPORT_RE = re.compile(r'hidden import ["\']([^"\']+)["\'] not found', re.I)
_ERROR_LINE_RE = re.compile(r"(?:^|\s)ERROR:\s")


def stage_build(rep: Reporter) -> list[str]:
    seen_milestones: set[str] = set()
    missing_hidden: list[str] = []

    def surface(line: str) -> str | None:
        match = _HIDDEN_IMPORT_RE.search(line)
        if match:
            missing_hidden.append(match.group(1))
            return None
        if _ERROR_LINE_RE.search(line):
            return line.strip()[:120]
        for marker, text in _MILESTONES:
            if marker in line and marker not in seen_milestones:
                seen_milestones.add(marker)
                return "> " + text
        return None

    cmd = [
        str(VENV_PY), "-m", "PyInstaller", str(SPEC),
        "--noconfirm",
        "--clean",              # vacia la cache propia de PyInstaller en %LOCALAPPDATA%
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build"),
        "--log-level", "INFO",
    ]
    rep.info("Esto tarda varios minutos. El contador de abajo confirma que avanza.")
    code, lines = stream(cmd, rep, label="construyendo...", surface=surface)

    if code != 0:
        tail = "\n".join("  " + ln for ln in lines[-20:])
        raise BuildError(
            "PyInstaller termino con error (codigo %d)" % code,
            _diagnose_build("\n".join(lines)) + "\n\nUltimas lineas:\n" + tail,
        )
    exe = DIST / "HE.exe"
    if not exe.exists():
        raise BuildError(
            "PyInstaller no genero dist\\HE\\HE.exe",
            "Termino sin error pero no hay ejecutable. Revisa el log completo:\n  %s"
            % rep.log_path,
        )
    rep.ok("HE.exe generado (%s)" % fmt_size(exe.stat().st_size))
    return missing_hidden


def _diagnose_build(output: str) -> str:
    low = output.lower()
    if "access is denied" in low or "winerror 5" in low or "permissionerror" in low:
        return (
            "Causa: Windows bloqueo un archivo durante el empaquetado.\n"
            "Que hacer: cierra HE.exe si esta corriendo, pausa OneDrive si el proyecto\n"
            "esta dentro, y agrega la carpeta del proyecto a las exclusiones de\n"
            "Windows Defender (es lo que suele bloquear el .exe recien escrito)."
        )
    if "no space left" in low or "not enough space" in low:
        return "Causa: se acabo el espacio en disco a mitad del empaquetado."
    if "modulenotfounderror" in low or "importerror" in low:
        return (
            "Causa: falta un modulo al analizar el codigo.\n"
            "Que hacer: si el modulo es una dependencia nueva, agregala a\n"
            "requirements.txt y vuelve a lanzar build.bat sin --skip-deps."
        )
    if "filename or extension is too long" in low or "path too long" in low:
        return (
            "Causa: la ruta del proyecto es demasiado profunda para Windows.\n"
            "Que hacer: mueve el proyecto a una ruta corta, por ejemplo C:\\dev\\HE."
        )
    return (
        "El log completo tiene el detalle. Busca las lineas que empiezan con\n"
        "'ERROR:' cerca del final."
    )


# --------------------------------------------------------------------------
# Etapa 7 — prueba de arranque del ejecutable
# --------------------------------------------------------------------------
SMOKE_TIMEOUT = 300


def stage_smoke_test(rep: Reporter) -> None:
    """Arranca el HE.exe recien construido y exige que el servidor responda.

    launcher.py trae el hook HE_NO_WINDOW=1: levanta el servidor, espera a que
    /api/health conteste, imprime HE_READY=... y se apaga, sin abrir ventana.
    Es la unica forma de saber aqui -- y no en la maquina del usuario -- si al
    bundle le falta un import.
    """
    exe = DIST / "HE.exe"
    env = dict(os.environ)
    env["HE_NO_WINDOW"] = "1"

    rep.info("Arrancando HE.exe para verificar que funciona.")
    rep.info("La primera ejecucion es lenta: Windows Defender analiza el bundle.")

    with Heartbeat(rep, "probando el ejecutable..."):
        try:
            done = subprocess.run(
                [str(exe)], cwd=str(DIST), env=env,
                capture_output=True, text=True, errors="replace",
                timeout=SMOKE_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            _clean_smoke_leftovers(rep)
            raise BuildError(
                "HE.exe no respondio en %d segundos" % SMOKE_TIMEOUT,
                "El ejecutable arranco pero el servidor nunca contesto /api/health.\n"
                "Que hacer: corre a mano  dist\\HE\\HE.exe  y mira que dice la consola.",
            ) from None

    rep.file_only("--- salida de la prueba de arranque ---")
    rep.file_only(done.stdout)
    rep.file_only(done.stderr)
    combined = done.stdout + done.stderr
    _clean_smoke_leftovers(rep)

    if "HE_READY=True" in combined:
        rep.ok("El ejecutable arranca y el servidor responde")
        return

    missing = re.search(r"No module named ['\"]([\w.]+)['\"]", combined)
    if missing:
        module = missing.group(1)
        raise BuildError(
            "El ejecutable no arranca: falta el modulo '%s'" % module,
            "Al empaquetar se perdio un import que solo se resuelve en tiempo de\n"
            "ejecucion. Que hacer: abre docs\\HE.spec y agrega el modulo a la lista\n"
            "'hiddenimports':\n\n"
            "    hiddenimports += [\n"
            "        ...\n"
            "        '%s',\n"
            "    ]\n\n"
            "Luego vuelve a lanzar build.bat." % module,
        )
    tail = "\n".join("  " + ln for ln in combined.strip().splitlines()[-20:])
    raise BuildError(
        "El ejecutable no supero la prueba de arranque",
        "Se esperaba 'HE_READY=True' en la salida y no aparecio.\n"
        "Salida del ejecutable:\n" + (tail or "  (sin salida)"),
    )


def _clean_smoke_leftovers(rep: Reporter) -> None:
    """Borra el HE_data\\ que la prueba crea junto al .exe.

    Cuando esta empaquetado, kyo/settings.py apunta DATA_DIR a
    <carpeta del exe>\\HE_data. La prueba lo crea con una base vacia, y esa
    carpeta no debe viajar a los usuarios.
    """
    leftover = DIST / "HE_data"
    if leftover.exists():
        shutil.rmtree(str(leftover), ignore_errors=True)
        rep.file_only("Borrado el HE_data de la prueba: %s" % leftover)


# --------------------------------------------------------------------------
# Etapa 8 — informe
# --------------------------------------------------------------------------
def _dir_size(path: Path) -> int:
    total = 0
    for dirpath, _, filenames in os.walk(str(path)):
        for name in filenames:
            try:
                total += os.path.getsize(os.path.join(dirpath, name))
            except OSError:
                pass
    return total


def stage_report(rep: Reporter, timings: list[tuple[str, str, float]],
                 manifest: dict, missing_hidden: list[str], started: datetime) -> None:
    stamp = [
        "HE - informacion de construccion",
        "fecha    : %s" % started.strftime("%Y-%m-%d %H:%M:%S"),
        "commit   : %s%s" % (manifest.get("commit", "?"),
                             " + cambios sin confirmar" if manifest.get("dirty") else ""),
        "rama     : %s" % (manifest.get("branch") or "?"),
        "python   : %s" % sys.version.split()[0],
        "equipo   : %s" % os.environ.get("COMPUTERNAME", "?"),
    ]
    (DIST / "build-info.txt").write_text("\n".join(stamp) + "\n", encoding="utf-8")

    rep.out("")
    rep.info("Etapas:")
    for name, status, seconds in timings:
        rep.info("  %-4s %-38s %s" % (status, name, fmt_duration(seconds)))

    if missing_hidden:
        unique = sorted(set(missing_hidden))
        rep.out("")
        rep.warn("PyInstaller no encontro %d imports declarados en HE.spec." % len(unique))
        rep.info("No es un error si el ejecutable paso la prueba de arranque, pero")
        rep.info("conviene limpiarlos de docs\\HE.spec:")
        for module in unique[:10]:
            rep.info("  - %s" % module)
        if len(unique) > 10:
            rep.info("  ... y %d mas (lista completa en el log)" % (len(unique) - 10))

    rep.out("")
    rep.ok("Carpeta lista: dist\\HE\\  (%s)" % fmt_size(_dir_size(DIST)))
    rep.info("El usuario final abre dist\\HE\\HE.exe con doble clic.")
    rep.info("Sello de esta construccion: dist\\HE\\build-info.txt")
    rep.info("Log completo: %s" % rep.log_path)


# --------------------------------------------------------------------------
# Orquestacion
# --------------------------------------------------------------------------
def _rotate_logs() -> Path:
    """Deja sitio para el log nuevo conservando los KEEP_LOGS mas recientes."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    existing = sorted(LOG_DIR.glob("build-*.log"))
    for old in existing[:max(0, len(existing) - (KEEP_LOGS - 1))]:
        try:
            old.unlink()
        except OSError:
            pass
    return LOG_DIR / ("build-%s.log" % datetime.now().strftime("%Y%m%d-%H%M%S"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="build.bat",
        description="Construye dist\\HE\\HE.exe desde el codigo actual.",
    )
    parser.add_argument("--verbose", action="store_true",
                        help="vuelca toda la salida de pip y PyInstaller a la consola")
    parser.add_argument("--skip-deps", action="store_true",
                        help="no toca pip; usa el entorno virtual tal como esta")
    parser.add_argument("--latest", action="store_true",
                        help="ignora docs/constraints-build.txt e instala lo mas "
                             "nuevo publicado (para probar versiones nuevas)")
    args = parser.parse_args(argv)

    global CONSTRAINTS
    CONSTRAINTS = None if args.latest else (DOCS / "constraints-build.txt")

    started = datetime.now()
    rep = Reporter(_rotate_logs(), args.verbose)
    timings: list[tuple[str, str, float]] = []
    manifest: dict = {}
    missing_hidden: list[str] = []
    overall = time.monotonic()

    rep.out("=" * 64)
    rep.out("  HE - Construccion del ejecutable para Windows")
    rep.out("  Proyecto: %s" % ROOT)
    rep.out("  Inicio:   %s" % started.strftime("%Y-%m-%d %H:%M:%S"))
    rep.out("  Log:      %s" % rep.log_path)
    rep.out("=" * 64)

    if os.name != "nt":
        rep.out("")
        rep.warn("Esto no es Windows. PyInstaller no puede generar un .exe desde")
        rep.info("macOS ni Linux: hay que correr build.bat en una maquina Windows.")
        rep.close()
        return 2

    current = ""

    def run_stage(number: int, name: str, fn):
        nonlocal current
        current = name
        rep.step(number, name)
        begin = time.monotonic()
        try:
            result = fn()
        except BuildError:
            timings.append((name, "MAL", time.monotonic() - begin))
            raise
        timings.append((name, "OK", time.monotonic() - begin))
        return result

    try:
        run_stage(1, "Comprobaciones previas", lambda: stage_preflight(rep))
        run_stage(2, "Entorno virtual", lambda: stage_venv(rep))

        if args.skip_deps:
            rep.step(3, "Certificados de Windows")
            rep.info("Omitido por --skip-deps")
            timings.append(("Certificados de Windows", "--", 0.0))
            run_stage(4, "Dependencias", lambda: verify_toolchain(rep))
        else:
            bundle = run_stage(3, "Certificados de Windows",
                               lambda: stage_certificates(rep))
            run_stage(4, "Dependencias", lambda: stage_dependencies(rep, bundle))

        manifest = run_stage(5, "Limpieza y manifiesto de entradas",
                             lambda: stage_clean_and_manifest(rep)) or {}
        missing_hidden = run_stage(6, "Construccion del ejecutable",
                                   lambda: stage_build(rep)) or []
        run_stage(7, "Prueba de arranque del ejecutable",
                  lambda: stage_smoke_test(rep))
        run_stage(8, "Informe",
                  lambda: stage_report(rep, timings, manifest, missing_hidden, started))

    except BuildError as exc:
        rep.out("")
        rep.out("=" * 64)
        rep.out("  FALLO en la etapa: %s" % current)
        rep.out("  %s" % exc)
        rep.out("=" * 64)
        if exc.detail:
            rep.out("")
            for line in exc.detail.splitlines():
                rep.out("  " + line)
        rep.out("")
        rep.out("  Log completo (enviable tal cual para diagnostico):")
        rep.out("    %s" % rep.log_path)
        rep.out("")
        rep.close()
        return 1
    except KeyboardInterrupt:
        rep.out("")
        rep.out("  Cancelado por el usuario en la etapa: %s" % current)
        rep.close()
        return 130
    except Exception as exc:  # noqa: BLE001 - ultimo recurso, se reporta con traza
        import traceback
        rep.out("")
        rep.out("  ERROR inesperado en la etapa: %s" % current)
        rep.out("  %s: %s" % (type(exc).__name__, exc))
        rep.file_only(traceback.format_exc())
        rep.out("")
        rep.out("  Traza completa en: %s" % rep.log_path)
        rep.close()
        return 1

    rep.out("")
    rep.out("=" * 64)
    rep.out("  LISTO en %s" % fmt_duration(time.monotonic() - overall))
    rep.out("=" * 64)
    rep.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
