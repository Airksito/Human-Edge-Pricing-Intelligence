"""config.py — Todos los constantes de KYO2 en un solo lugar."""

import sys
from pathlib import Path

# --- Rutas (compatibles con el ejecutable empaquetado por PyInstaller) ---
_FROZEN = getattr(sys, "frozen", False)

# BUNDLE_DIR: recursos de SOLO LECTURA empaquetados (web/, demo). En el .exe
# viven dentro del bundle (_MEIPASS); en desarrollo, junto al código.
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
ROOT_DIR   = Path(__file__).parent

# DATA_DIR: datos persistentes y ESCRIBIBLES (db, uploads, modelos, logs).
# En el .exe se guardan junto al ejecutable (carpeta "KYO_data"), nunca dentro
# del bundle temporal que PyInstaller borra al cerrar.
if _FROZEN:
    DATA_DIR = Path(sys.executable).parent / "KYO_data"
else:
    DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)   # garantizar que exista (logs, db, ...)

WEB_DIR    = BUNDLE_DIR / "web"
SRC_DIR    = BUNDLE_DIR / "src"
DB_PATH    = DATA_DIR / "kyo_data.db"
LAST_UPLOAD_BIN  = DATA_DIR / "uploads" / "last_upload.bin"
LAST_UPLOAD_META = DATA_DIR / "uploads" / "last_upload.json"
FEATURED_MODEL_PATH = DATA_DIR / "featured_model.pkl"
FEATURED_CACHE_PATH = DATA_DIR / "featured_cache.json"
MP_SUGGESTIONS_PATH = DATA_DIR / "mp_suggestions.json"
DEMO_PATH = BUNDLE_DIR / "data" / "demo_operations.xlsx"   # semilla de solo lectura (empaquetada)

PORT = 8502
GZIP_MIN_SIZE = 1_400

# --- Ingesta ---
COLUMN_MAP: dict[str, str] = {
    "fecha laboral": "fecha_laboral", "feclaboral": "fecha_laboral", "fecha": "fecha_laboral",
    "código único": "cu", "codigo unico": "cu", "codunico": "cu", "cu": "cu",
    "nombre cliente": "nombre_cliente", "nomcclie": "nombre_cliente", "cliente": "nombre_cliente",
    "producto": "producto", "moneda": "moneda",
    "tipo ope": "tipo_ope", "tipo_ope": "tipo_ope", "tipo op": "tipo_ope", "tipo_op": "tipo_ope",
    "volumen usd": "volumen_usd", "monto usd": "volumen_usd",
    "spread": "spread", "canal": "canal", "ticket": "ticket",
    "trader": "trader", "cartera actual": "cartera", "cartera": "cartera", "ejecutivo": "ejecutivo",
    "trader cartera actual": "cartera",
    "usd/pen": "usd_pen", "tc": "usd_pen", "tipo de cambio": "usd_pen",
    "level": "level", "level 2": "level2", "rof": "rof",
}
EXCLUDED_PRODUCTS = {"OPCIONES", "IRS", "NDF"}

PRODUCT_CATALOG = ["Spot", "Forward", "Swap", "TRADING"]
PRODUCTS        = ["Spot", "Forward", "Swap"]
CHANNELS        = ["Mesa de dinero", "Digital", "Telefónico"]
TRADERS         = ["Mesa FX"]
TIPO            = ["Compra", "Venta"]

# --- ML ---
ML_MIN_ROWS     = 50
ML_MIN_CLIENTS  = 5
ML_MIN_PRODUCTS = 3

# --- Pricing ---
SPREAD_CANDIDATES = [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 70, 80]

# --- Featured ---
FEATURED_NEG_RATIO    = 2
FEATURED_MAX_TRAIN    = 8_000
FEATURED_GB_STEP      = 12

# --- Risk detection ---
RISK_SILENCE_MULT  = 1.8
RISK_ONESHOT_MONTHS = 3

# --- MarketPulse ---
MP_SERPER_TIMEOUT = 10
MP_RSS_TIMEOUT    = 8

# --- TradeSense ---
TS_P1_DAYS = 7
TS_P2_DAYS = 21
TS_P3_DAYS = 60
