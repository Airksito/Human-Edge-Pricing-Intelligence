# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec del instalador de KYO.

Genera un único KYO-Setup.exe (onefile, con GUI) que lleva la app KYO completa
adentro (carpeta payload "KYOApp") y, al ejecutarse, la instala en el usuario y
crea los accesos directos.

Construir con:   .venv\\Scripts\\pyinstaller KYO-Setup.spec --noconfirm
Salida:          dist\\KYO-Setup.exe
Requisito:       la app debe estar construida antes en dist\\KYO\\ (build.bat / KYO.spec).
"""
import os

APP_SRC = "dist/KYO"

# Empaquetar TODO el árbol de la app bajo "KYOApp" (excluyendo datos de usuario).
app_datas = [("kyo.ico", ".")]
for root, _dirs, files in os.walk(APP_SRC):
    parts = os.path.normpath(root).split(os.sep)
    if "KYO_data" in parts:
        continue
    for f in files:
        src = os.path.join(root, f)
        rel = os.path.relpath(root, APP_SRC)
        dest = "KYOApp" if rel == "." else os.path.join("KYOApp", rel)
        app_datas.append((src, dest))

a = Analysis(
    ["installer/kyo_setup.py"],
    pathex=[],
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
    name="KYO-Setup",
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
    icon="kyo.ico",
)
