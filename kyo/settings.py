"""config.py — Constantes de Human Edge en un solo lugar."""

import sys
from pathlib import Path

# --- Rutas (compatibles con el ejecutable empaquetado por PyInstaller) ---
_FROZEN = getattr(sys, "frozen", False)

# BUNDLE_DIR: recursos de SOLO LECTURA empaquetados (web/, demo). En el .exe
# viven dentro del bundle (_MEIPASS); en desarrollo, junto al código.
ROOT_DIR = Path(__file__).resolve().parent.parent
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", ROOT_DIR))

# DATA_DIR: datos persistentes y ESCRIBIBLES (db, uploads, modelos, logs).
# En el .exe se guardan junto al ejecutable (carpeta "HE_data"), nunca dentro
# del bundle temporal que PyInstaller borra al cerrar.
if _FROZEN:
    new_data_dir = Path(sys.executable).parent / "HE_data"
    legacy_data_dir = Path(sys.executable).parent / "KYO_data"
    DATA_DIR = legacy_data_dir if legacy_data_dir.exists() and not new_data_dir.exists() else new_data_dir
else:
    DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)   # garantizar que exista (logs, db, ...)

WEB_DIR    = BUNDLE_DIR / "web"
DB_PATH    = DATA_DIR / "kyo_data.db"
LAST_UPLOAD_BIN  = DATA_DIR / "uploads" / "last_upload.bin"
LAST_UPLOAD_META = DATA_DIR / "uploads" / "last_upload.json"
FEATURED_MODEL_PATH = DATA_DIR / "featured_model.pkl"
FEATURED_CACHE_PATH = DATA_DIR / "featured_cache.json"
DEMO_PATH = BUNDLE_DIR / "data" / "demo_operations.xlsx"   # semilla de solo lectura (empaquetada)

PORT = 8502
GZIP_MIN_SIZE = 1_400

# --- ML ---
ML_MIN_ROWS     = 50
ML_MIN_CLIENTS  = 5
ML_MIN_PRODUCTS = 3

# --- Cotizador: calibración adaptativa ---
# Grilla de spread por cliente
SPREAD_HIST_MIN_TX = 8         # nº de transacciones para usar rango histórico propio
SPREAD_FLOOR_BPS   = 3.0       # piso global de cordura
SPREAD_CEIL_BPS    = 400.0     # techo global de cordura
SPREAD_GRID_POINTS = 13        # nº de candidatos discretos en la grilla por cliente

# Modelo de aceptación (P acepta)
ACCEPT_ML_MIN_LABELED    = 60  # quotes etiquetadas (ambas clases) para modo ML
ACCEPT_CALIB_MIN_LABELED = 15  # mínimo para calibrar la elasticidad global (1-D logístico)
ACCEPT_CLIENT_MIN        = 20  # quotes propias para dar peso al ajuste por cliente
ACCEPT_SHRINK_K          = 10.0  # constante de shrinkage por cliente
ACCEPT_LOGIT_SCALE       = 4.0  # escala residuo->logit en el offset por cliente
