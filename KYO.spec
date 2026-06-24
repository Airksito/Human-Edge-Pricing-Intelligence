# -*- mode: python ; coding: utf-8 -*-
"""Especificación de PyInstaller para empaquetar KYO en un único KYO.exe.

Construir con:   .venv\\Scripts\\pyinstaller KYO.spec --noconfirm
Salida:          dist\\KYO.exe   (un solo archivo, abre la ventana de KYO)
"""
from PyInstaller.utils.hooks import collect_all, collect_submodules

# Recursos de solo lectura que deben viajar dentro del .exe.
datas = [
    ('web', 'web'),                                  # frontend completo
    ('data/demo_operations.xlsx', 'data'),           # dataset demo (semilla)
    ('kyo.ico', '.'),                                # ícono (para acceso directo)
]
binaries = []
hiddenimports = []

# Paquetes pesados o con extensiones nativas: recolectar TODO (módulos, datos
# y binarios) para evitar imports faltantes en runtime.
for pkg in ['sklearn', 'scipy', 'pandas', 'numpy', 'joblib',
            'webview', 'pythonnet', 'clr_loader',
            'python_calamine', 'openpyxl', 'feedparser', 'uvicorn']:
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception as exc:           # noqa: BLE001
        print(f"[KYO.spec] aviso: collect_all({pkg}) falló: {exc}")

# Submódulos que se importan dinámicamente.
hiddenimports += collect_submodules('uvicorn')
hiddenimports += [
    'main', 'kyo.bootstrap', 'kyo.settings',
    'kyo.shared.application.state',
    'kyo.shared.infrastructure.database',
    'kyo.operations.application.orchestrator',
    'kyo.operations.presentation.api',
    'kyo.pricing.application.model',
    'kyo.pricing.domain.service',
    'kyo.pricing.presentation.api',
    'kyo.quotes.infrastructure.repository',
    'kyo.quotes.presentation.api',
    'kyo.market.application.pulse',
    'kyo.market.presentation.market_api',
    'kyo.market.presentation.marketpulse_api',
    'kyo.forecasting.application.service',
    'kyo.forecasting.presentation.api',
    'kyo.ai.infrastructure.local_provider',
    'kyo.ai.presentation.api',
]
hiddenimports += collect_submodules('kyo')
hiddenimports = sorted(set(hiddenimports))

a = Analysis(
    ['launcher.py'],
    pathex=[],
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
#     Produce dist\KYO\KYO.exe + dist\KYO\_internal\. Se distribuye como ZIP.
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='KYO',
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
    icon='kyo.ico',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='KYO',
)
