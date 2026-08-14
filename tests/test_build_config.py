"""Contratos de la construccion del .exe para Windows.

La construccion se rompio porque su configuracion vivia en varios archivos que
se desincronizaron solos con el tiempo: `requirements.txt` sin techos derivaba a
majors nuevos, y el rango de Python estaba escrito en `build.bat` y en
`build.py` por separado. Nadie se enteraba hasta correr build.bat en Windows, a
diez minutos de distancia del error.

Estos tests corren en cualquier sistema operativo: leen los archivos, no
construyen nada.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BUILD_BAT = (ROOT / "docs" / "build.bat").read_text(encoding="utf-8")
BUILD_PY = (ROOT / "docs" / "build.py").read_text(encoding="utf-8")
SPEC = (ROOT / "docs" / "HE.spec").read_text(encoding="utf-8")
REQUIREMENTS = ROOT / "requirements.txt"
CONSTRAINTS = ROOT / "docs" / "constraints-build.txt"


def _requirements(path: Path) -> list[str]:
    lines = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        text = raw.split("#")[0].strip()
        if text:
            lines.append(text)
    return lines


def _name(requirement: str) -> str:
    return re.split(r"[<>=!\[]", requirement, 1)[0].strip().lower().replace("_", "-")


# --- El rango de Python vive en dos archivos y deben coincidir -------------

def _bat_range() -> tuple[tuple[int, int], tuple[int, int]]:
    major = int(re.search(r'set "PYMIN_MAJOR=(\d+)"', BUILD_BAT).group(1))
    low = int(re.search(r'set "PYMIN_MINOR=(\d+)"', BUILD_BAT).group(1))
    high = int(re.search(r'set "PYMAX_MINOR=(\d+)"', BUILD_BAT).group(1))
    return (major, low), (major, high)


def _py_range() -> tuple[tuple[int, int], tuple[int, int]]:
    low = re.search(r"^MIN_PYTHON = \((\d+), (\d+)\)", BUILD_PY, re.M)
    high = re.search(r"^MAX_PYTHON = \((\d+), (\d+)\)", BUILD_PY, re.M)
    return (int(low.group(1)), int(low.group(2))), (int(high.group(1)), int(high.group(2)))


def test_el_rango_de_python_es_el_mismo_en_el_bat_y_en_el_py():
    """Si divergen, el .bat elige un interprete que el build rechaza despues."""
    assert _bat_range() == _py_range()


def test_el_rango_de_python_es_coherente():
    low, high = _py_range()
    assert low <= high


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
    assert set(manuales) <= permitidos, f"modulos listados a mano: {sorted(set(manuales) - permitidos)}"


def test_el_spec_no_muere_por_un_paquete_opcional_ausente():
    assert "OPTIONAL_PKGS" in SPEC and "find_spec" in SPEC


def test_las_entradas_que_exige_el_preflight_existen():
    """El preflight aborta si falta cualquiera de estas rutas, asi que renombrar
    un archivo sin actualizar la lista rompe la construccion en la etapa 1."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("_he_build", ROOT / "docs" / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    faltan = [item for item, _ in module.REQUIRED_INPUTS if not (ROOT / item).exists()]
    assert not faltan, f"el preflight exige archivos que no estan: {faltan}"
