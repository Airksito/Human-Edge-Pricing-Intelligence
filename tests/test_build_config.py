"""Contratos de la construccion del .exe para Windows.

La construccion se rompio varias veces porque su configuracion vivia repartida
en archivos que se desincronizaban solos: `requirements.txt` sin techos derivaba
a majors nuevos, y el rango de Python estaba escrito por duplicado. Nadie se
enteraba hasta correr build.bat en Windows, a diez minutos de distancia del
error.

Ahora todo el proceso vive en un unico `build.bat` en la raiz, y estos tests
protegen sus invariantes. Corren en cualquier sistema operativo: leen los
archivos, no construyen nada.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BUILD_DIR = ROOT / "tools" / "build"
BUILD_BAT = (BUILD_DIR / "build.bat").read_text(encoding="utf-8")
SPEC = (BUILD_DIR / "HE.spec").read_text(encoding="utf-8")
REQUIREMENTS = ROOT / "requirements.txt"
CONSTRAINTS = BUILD_DIR / "constraints-build.txt"


def _requirements(path: Path) -> list[str]:
    lines = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        text = raw.split("#")[0].strip()
        if text:
            lines.append(text)
    return lines


def _name(requirement: str) -> str:
    return re.split(r"[<>=!\[]", requirement, maxsplit=1)[0].strip().lower().replace("_", "-")


# --- El proceso de construccion vive en un solo archivo -------------------

def test_todo_el_build_vive_en_tools_build():
    """Un unico sitio para la construccion. Antes estaba repartida entre la raiz
    y docs/, y cada archivo se actualizaba por su cuenta."""
    for archivo in ("build.bat", "HE.spec", "constraints-build.txt",
                    "requirements-build.txt"):
        assert (BUILD_DIR / archivo).is_file(), f"falta tools/build/{archivo}"


def test_no_quedan_restos_del_constructor_anterior():
    """El build era un build.bat que delegaba en 1100 lineas de docs/build.py.
    Si alguno reaparece, hay dos procesos de construccion conviviendo."""
    for resto in (ROOT / "docs" / "build.py", ROOT / "docs" / "build.bat",
                  ROOT / "build.bat", ROOT / "docs" / "HE.spec",
                  ROOT / "docs" / "constraints-build.txt"):
        assert not resto.exists(), f"quedo un resto del build anterior: {resto}"
    assert "build.py" not in BUILD_BAT


def test_git_no_ignora_la_carpeta_de_construccion():
    """`.gitignore` traia un patron `build/` suelto, que casa a cualquier
    profundidad: dejaba tools/build/ entero fuera del repositorio."""
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    sueltos = [ln.strip() for ln in gitignore.splitlines()
               if ln.strip() in ("build/", "build")]
    assert not sueltos, (
        "un patron 'build/' sin barra inicial excluye tools/build/; "
        "usa '/build/' para limitarlo a la raiz"
    )


def test_el_spec_apunta_a_la_raiz_del_proyecto():
    """HE.spec vive dos niveles por debajo de la raiz (tools/build/). Si se
    mueve sin ajustar SPECPATH, empaqueta rutas que no existen."""
    assert "Path(SPECPATH).resolve().parent.parent" in SPEC


# --- Rango de Python ------------------------------------------------------

def _bat_range() -> tuple[int, int]:
    low = int(re.search(r'set "PYMIN=(\d+)"', BUILD_BAT).group(1))
    high = int(re.search(r'set "PYMAX=(\d+)"', BUILD_BAT).group(1))
    return low, high


def test_el_rango_de_python_es_coherente():
    low, high = _bat_range()
    assert low <= high


def test_el_piso_de_python_es_coherente_con_los_pines_nativos():
    """La maquina de construccion tiene Python 3.11, y el piso de numpy/scipy es
    justo lo que lo deja fuera:

        numpy  2.5.x  exige Python >=3.12
        scipy  1.18.x exige Python >=3.12

    Subir uno de esos pines sin subir tambien PYMIN rompe la construccion en el
    paso 3 con un "No matching distribution", a varios minutos de distancia del
    cambio que lo causo. Este test lo dice al instante."""
    packaging = pytest.importorskip("packaging")
    from packaging.version import Version

    low, _ = _bat_range()
    pinned = {}
    for item in _requirements(CONSTRAINTS):
        name, version = item.split("==")
        pinned[_name(name)] = Version(version)

    if low <= 11:
        assert pinned["numpy"] < Version("2.5"), (
            f"numpy=={pinned['numpy']} exige Python >=3.12, pero PYMIN es 3.{low}"
        )
        assert pinned["scipy"] < Version("1.18"), (
            f"scipy=={pinned['scipy']} exige Python >=3.12, pero PYMIN es 3.{low}"
        )
    assert low >= 11, "por debajo de 3.11 ningun pin nativo publica ruedas"


# --- La deteccion de interprete tiene salida de emergencia ----------------

def test_build_bat_acepta_una_ruta_de_python_a_mano():
    """El fallo mas comun era "no se encontro Python" en una maquina que SI lo
    tenia, instalado sin "Add to PATH" y sin lanzador `py`. Sin una forma de
    indicar la ruta a mano, ese usuario se queda sin salida."""
    assert "--python" in BUILD_BAT


def test_build_bat_busca_fuera_del_path():
    """El instalador de python.org sin "Add python.exe to PATH" deja el
    interprete en %LocalAppData%\\Programs\\Python. Si no se mira ahi, la
    deteccion falla en una maquina perfectamente valida."""
    assert "LocalAppData" in BUILD_BAT


def test_build_bat_ignora_el_stub_de_la_microsoft_store():
    """El python.exe de WindowsApps abre la Store en vez de ejecutar nada."""
    assert "WindowsApps" in BUILD_BAT


def test_build_bat_conserva_el_soporte_de_certificados_corporativos():
    """La red donde se construye inspecciona TLS: sin pasarle a pip los
    certificados raiz de Windows, la instalacion falla con SSLError."""
    assert "enum_certificates" in BUILD_BAT
    assert "PIP_CERT" in BUILD_BAT


def test_build_bat_no_borra_dist_antes_de_construir():
    """Si se borra dist\\ al empezar y el empaquetado falla, el usuario pierde
    tambien la version anterior que le funcionaba. --noconfirm ya sobrescribe."""
    assert "--noconfirm" in BUILD_BAT
    assert not re.search(r"rmdir\s+/s\s+/q\s+dist", BUILD_BAT, re.I)


# --- requirements.txt no puede volver a derivar ---------------------------

@pytest.mark.parametrize("requirement", _requirements(REQUIREMENTS))
def test_toda_dependencia_de_runtime_tiene_techo(requirement):
    """Sin techo, pip resuelve a lo mas nuevo publicado y un major nuevo rompe
    una maquina que no cambio nada. Asi paso numpy de 1.x a 2.5 (que exige
    Python 3.12) y pandas de 2.x a 3.x."""
    assert "<" in requirement, (
        f"'{requirement}' no tiene limite superior: agrega uno (por ejemplo <2)"
    )


def test_toda_dependencia_de_runtime_tiene_piso():
    for requirement in _requirements(REQUIREMENTS):
        assert ">=" in requirement, f"'{requirement}' no declara version minima"


def test_la_ventana_nativa_no_es_obligatoria():
    """pywebview arrastra pythonnet (necesita .NET) y proxy-tools (sin wheel).
    El modo por defecto usa `webbrowser` de la stdlib, asi que no puede estar en
    el set que detiene la construccion."""
    nombres = {_name(item) for item in _requirements(REQUIREMENTS)}
    assert "pywebview" not in nombres
    assert (ROOT / "requirements-desktop.txt").exists()
    opcionales = {_name(item) for item in _requirements(ROOT / "requirements-desktop.txt")}
    assert "pywebview" in opcionales


def test_el_launcher_sobrevive_sin_la_ventana_nativa():
    launcher = (ROOT / "launcher.py").read_text(encoding="utf-8")
    desktop = launcher[launcher.index("def _run_desktop"):]
    assert "except ImportError" in desktop and "_run_browser()" in desktop


# --- Los pines de construccion deben caber en los rangos ------------------

def test_las_versiones_fijadas_respetan_los_rangos_de_requirements():
    packaging = pytest.importorskip("packaging")
    from packaging.requirements import Requirement
    from packaging.version import Version

    pinned = {}
    for item in _requirements(CONSTRAINTS):
        name, version = item.split("==")
        pinned[_name(name)] = Version(version)

    for raw in _requirements(REQUIREMENTS):
        requirement = Requirement(raw)
        name = _name(requirement.name)
        if name in pinned:
            assert pinned[name] in requirement.specifier, (
                f"{name}=={pinned[name]} queda fuera de '{requirement.specifier}'"
            )


def test_cada_pin_esta_en_una_sola_version():
    nombres = [_name(item.split("==")[0]) for item in _requirements(CONSTRAINTS)]
    assert len(nombres) == len(set(nombres)), "hay un paquete fijado dos veces"


# --- El empaquetado no puede depender de listas escritas a mano -----------

def test_el_spec_descubre_los_modulos_de_kyo_solo():
    """Una lista de `kyo.*` a mano queda desfasada en cada refactor y el fallo
    aparece recien como ImportError dentro del .exe ya distribuido."""
    assert "collect_submodules('kyo')" in SPEC
    manuales = re.findall(r"'kyo\.[a-z_.]+'", SPEC)
    permitidos = {"'kyo.bootstrap'", "'kyo.settings'"}
    assert set(manuales) <= permitidos, (
        f"modulos listados a mano: {sorted(set(manuales) - permitidos)}"
    )


def test_el_spec_no_recolecta_a_mano_lo_que_ya_cubre_un_hook():
    """collect_all() sobre numpy/pandas/scipy/sklearn no anade nada que su hook
    no haga ya, y arrastra sus suites de test al bundle."""
    con_hook = ["numpy", "pandas", "scipy", "sklearn", "openpyxl", "webview"]
    recolectados = set(re.findall(r"NO_HOOK_PKGS = \[([^\]]*)\]", SPEC))
    lista = " ".join(recolectados)
    for paquete in con_hook:
        assert f"'{paquete}'" not in lista, (
            f"{paquete} tiene hook propio: no hace falta collect_all()"
        )


def test_las_entradas_que_empaqueta_el_spec_existen():
    """Renombrar un archivo sin actualizar el spec rompe la construccion recien
    en Windows. Aqui se ve al instante."""
    rutas = re.findall(r"ROOT / '([^']+)'(?: / '([^']+)')?", SPEC)
    faltan = []
    for primero, segundo in rutas:
        destino = ROOT / primero
        if segundo:
            destino = destino / segundo
        if not destino.exists():
            faltan.append(str(destino.relative_to(ROOT)))
    assert not faltan, f"el spec empaqueta rutas que no existen: {faltan}"
