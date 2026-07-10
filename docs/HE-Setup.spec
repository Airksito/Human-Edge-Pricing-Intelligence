# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec del instalador de Human Edge.

Genera un único HE-Setup.exe (onefile, con GUI) que lleva la app Human Edge completa
adentro (carpeta payload "HEApp") y, al ejecutarse, la instala en el usuario y
crea los accesos directos.

Construir con:   .venv\\Scripts\\pyinstaller HE-Setup.spec --noconfirm
Salida:          dist\\HE-Setup.exe
Requisito:       la app debe estar construida antes en dist\\HE\\ (build.bat / HE.spec).
"""
import os
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
APP_SRC = ROOT / "dist" / "HE"

# Empaquetar TODO el árbol de la app bajo "HEApp" (excluyendo datos de usuario).
app_datas = [(str(ROOT / "docs" / "he.ico"), ".")]
for root, _dirs, files in os.walk(APP_SRC):
    parts = os.path.normpath(root).split(os.sep)
    if "KYO_data" in parts or "HE_data" in parts:
        continue
    for f in files:
        src = os.path.join(root, f)
        rel = os.path.relpath(root, APP_SRC)
        dest = "HEApp" if rel == "." else os.path.join("HEApp", rel)
        app_datas.append((src, dest))

a = Analysis(
    [str(ROOT / "installer" / "kyo_setup.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=app_datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # El instalador solo necesita stdlib + tkinter; fuera la pila pesada.
    excludes=["pandas", "numpy", "scipy", "sklearn", "matplotlib",
              "PyQt5", "PyQt6", "PySide2", "PySide6", "webview",
              "uvicorn", "fastapi", "openpyxl", "IPython", "notebook", "pytest"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

# Onefile: EXE incluye binaries + datas (sin COLLECT).
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="HE-Setup",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,          # instalador con GUI, sin consola
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "docs" / "he.ico"),
)
