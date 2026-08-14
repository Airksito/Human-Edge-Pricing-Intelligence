# -*- mode: python ; coding: utf-8 -*-
"""Receta de PyInstaller para empaquetar Human Edge.

Construir con:   tools\\build\\build.bat       (Windows, proceso completo)
A mano:          .venv\\Scripts\\pyinstaller tools\\build\\HE.spec --noconfirm
Salida:          dist\\HE\\HE.exe  +  dist\\HE\\_internal\\
"""
import importlib.util
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

# SPECPATH es tools\build; la raiz del proyecto esta dos niveles mas arriba.
ROOT = Path(SPECPATH).resolve().parent.parent

# Recursos de solo lectura que viajan dentro del bundle.
datas = [
    (str(ROOT / 'web'), 'web'),
    (str(ROOT / 'data' / 'demo_operations.xlsx'), 'data'),
    (str(ROOT / 'docs' / 'he.ico'), '.'),
]
binaries = []
hiddenimports = []

# PyInstaller ya trae hooks -- propios y de pyinstaller-hooks-contrib -- para
# numpy, pandas, scipy, sklearn, openpyxl, uvicorn y webview. Esos hooks saben
# exactamente que datos y extensiones nativas necesita cada paquete.
#
# Antes se llamaba a collect_all() sobre todos ellos "por si acaso". Eso no
# anadia nada que el hook no hiciera ya, y ademas arrastraba sus suites de test
# y sus datos de ejemplo: cientos de MB extra en dist\HE\ y varios minutos mas
# de empaquetado. Aqui solo se recolectan a mano los paquetes SIN hook.
NO_HOOK_PKGS = ['joblib', 'python_calamine']

for pkg in NO_HOOK_PKGS:
    if importlib.util.find_spec(pkg) is None:
        raise SystemExit(
            f"[HE.spec] ERROR: falta el paquete '{pkg}'.\n"
            f"          Instala las dependencias con:  build.bat"
        )
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

# uvicorn elige su implementacion de protocolo por NOMBRE en tiempo de ejecucion
# ("h11", "httptools", ...), asi que el analisis estatico no las ve.
hiddenimports += collect_submodules('uvicorn')

# collect_submodules recorre el paquete entero: un modulo nuevo de kyo entra
# solo, sin lista a mano que actualizar. La lista manual que habia aqui quedaba
# desfasada en cada refactor y el fallo se veia recien como ImportError dentro
# del .exe ya distribuido.
hiddenimports += collect_submodules('kyo')
hiddenimports += ['main', 'kyo.bootstrap', 'kyo.settings']
hiddenimports = sorted(set(hiddenimports))

# El icono .ico solo lo entiende el build de Windows. Dejarlo condicionado
# permite validar este spec en macOS/Linux (analisis e imports) aunque el .exe
# final solo se pueda generar en Windows.
icon = str(ROOT / 'docs' / 'he.ico') if sys.platform == 'win32' else None

a = Analysis(
    [str(ROOT / 'launcher.py')],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'PyQt5', 'PyQt6', 'PySide2', 'PySide6',
              'test', 'tests', 'pytest', 'IPython', 'notebook'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

# Modo CARPETA (onedir): arranca en segundos y no descomprime nada en cada uso.
# Produce dist\HE\HE.exe + dist\HE\_internal\, que se distribuye como ZIP.
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='HE',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,            # consola con logs; el launcher abre el navegador
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='HE',
)
