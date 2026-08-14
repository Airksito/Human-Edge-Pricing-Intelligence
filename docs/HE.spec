# -*- mode: python ; coding: utf-8 -*-
"""Especificación de PyInstaller para empaquetar Human Edge en HE.exe.

Construir con:   .venv\\Scripts\\pyinstaller docs\\HE.spec --noconfirm
Salida:          dist\\HE\\HE.exe
"""
import importlib.util
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).resolve().parent

# Recursos de solo lectura que deben viajar dentro del .exe.
datas = [
    (str(ROOT / 'web'), 'web'),
    (str(ROOT / 'data' / 'demo_operations.xlsx'), 'data'),
    (str(ROOT / 'docs' / 'he.ico'), '.'),
]
binaries = []
hiddenimports = []

# Paquetes pesados o con extensiones nativas: recolectar TODO (módulos, datos
# y binarios) para evitar imports faltantes en runtime.
REQUIRED_PKGS = ['sklearn', 'scipy', 'pandas', 'numpy', 'joblib',
                 'python_calamine', 'openpyxl', 'uvicorn']
# Opcionales: solo existen si se instaló requirements-desktop.txt. Su ausencia
# es normal y no debe ensuciar el log con avisos que parecen errores.
OPTIONAL_PKGS = ['webview', 'pythonnet', 'clr_loader']

for pkg in REQUIRED_PKGS + OPTIONAL_PKGS:
    if pkg in OPTIONAL_PKGS and importlib.util.find_spec(pkg) is None:
        print(f"[HE.spec] {pkg} no instalado (opcional): se omite")
        continue
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception as exc:           # noqa: BLE001
        if pkg in OPTIONAL_PKGS:
            print(f"[HE.spec] {pkg} no empaquetado (opcional): {exc}")
        else:
            raise SystemExit(
                f"[HE.spec] ERROR: {pkg} es obligatorio y no se pudo recolectar: {exc}\n"
                f"          Instala las dependencias:  build.bat  (sin --skip-deps)"
            )

# Submódulos que se importan dinámicamente. `collect_submodules('kyo')` recorre
# el paquete entero, así que un módulo nuevo entra solo: no hay lista a mano que
# actualizar (la que había aquí quedaba desfasada en cada refactor y el fallo se
# veía recién en runtime, como un ImportError dentro del .exe ya distribuido).
hiddenimports += collect_submodules('uvicorn')
hiddenimports += collect_submodules('kyo')
hiddenimports += ['main', 'kyo.bootstrap', 'kyo.settings']
hiddenimports = sorted(set(hiddenimports))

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

# --- Modo CARPETA (onedir): arranca en segundos, sin descomprimir en cada uso.
#     Produce dist\HE\HE.exe + dist\HE\_internal\. Se distribuye como ZIP.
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
    console=True,            # consola con logs (modo run.bat: server + navegador)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / 'docs' / 'he.ico'),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='HE',
)
