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
# Control de errores de captura, no política de precio: el p99 real del libro
# es 6,830 bps. Con el techo anterior (400) el 50% de las operaciones quedaba
# recortado y la grilla colapsaba a un solo candidato para el 22% de clientes.
# El techo efectivo lo fija cada cliente vía max_spread + σ en spread_candidates.
SPREAD_CEIL_BPS    = 10000.0   # techo global de cordura
SPREAD_GRID_POINTS = 13        # nº de candidatos discretos en la grilla por cliente

# Benchmark condicionado por ticket y ponderado por recencia
BENCH_HALFLIFE_MONTHS   = 6.0     # vida media del decay: pondera, no filtra
# Elasticidad within-client con efecto fijo. NO usar la transversal (-0.277):
# está inflada por composición — los clientes chicos operan tickets chicos *y*
# pagan spreads anchos, dos efectos distintos. Sobre-corregir da +6.1% de mejora
# out-of-sample frente a +7.7% con esta. Es una trampa fácil de reintroducir.
BENCH_ELASTICITY_POOL   = -0.229
BENCH_SHRINK_K          = 10.0    # encogimiento de la elasticidad propia al pool
BENCH_MIN_TX_INDEX      = 3       # mínimo de operaciones para entrar al índice
# Operaciones EFECTIVAS tras el decay, no filas: N_ef = (Σw)²/Σw² (Kish).
# Tres operaciones repartidas en 18 meses dejan N_ef ≈ 1.9 y una sola carga el
# 68% del peso, así que el benchmark degenera en "lo que pagó la última vez".
# Quien no llega a este umbral baja al escalón de mediana plana, más robusto.
# El tope es 2.0 y no 3.0 porque con n=3 el máximo posible es exactamente 3:
# exigir 3 efectivas equivaldría a pedir n>=4 y dejaría fuera a un grupo
# legítimo de tres operaciones seguidas (N_ef ≈ 2.97).
BENCH_MIN_EFFECTIVE_N   = 2.0
BENCH_MIN_TX_ELASTICITY = 8       # mínimo para estimar elasticidad propia
BENCH_MIN_DISTINCT_VOL  = 4       # volúmenes distintos para que la pendiente exista
# Banda del régimen reciente: de dónde salen los límites de la grilla cuando el
# cliente tiene índice. Cuantiles ponderados por el mismo decay del benchmark,
# así la banda sigue al cliente que se abre o se cierra sin proyectar la
# pendiente hacia adelante (extrapolar degradaba la precisión).
BAND_LOW_QUANTILE          = 0.15
BAND_HIGH_QUANTILE         = 0.85
BAND_MIN_RELATIVE_MARGIN   = 0.25   # margen si el cliente tiene precio plano
BAND_EXPLORE_MARGIN        = 0.20   # cuánto explorar fuera de la banda observada

# Contrato comercial del Cotizador. Los tres puntos se calculan sobre la misma
# curva de aceptación para que Piso <= Recomendado <= Techo sea siempre cierto.
MINIMUM_CHARGEABLE_TARGET_PROB = 0.85
RECOMMENDED_MIN_PROB           = 0.66
MAXIMUM_CHARGEABLE_MIN_PROB    = 0.60
# Alias transitorio para consumidores externos del contrato anterior.
DEFENSIBLE_MIN_PROB            = MAXIMUM_CHARGEABLE_MIN_PROB

TREND_MIN_TX            = 8
TREND_MIN_SPAN_MONTHS   = 3.0
TREND_MIN_TSTAT         = 2.0     # sin esta puerta solo el 2.9% sale "estable"

# Oportunidad de Forward para Banca Empresa. La compresion debe superar ambos
# umbrales: evita llamar "fuerte" a un movimiento pequeño en terminos
# absolutos o irrelevante frente al nivel habitual del cliente.
FORWARD_COMPRESSION_MIN_BPS_PER_MONTH = 1.0
FORWARD_COMPRESSION_MIN_RELATIVE      = 0.08

# Modelo de aceptación (P acepta)
ACCEPT_ML_MIN_LABELED    = 60  # quotes etiquetadas (ambas clases) para modo ML
ACCEPT_CALIB_MIN_LABELED = 15  # mínimo para calibrar la elasticidad global (1-D logístico)
ACCEPT_CLIENT_MIN        = 20  # quotes propias para dar peso al ajuste por cliente
ACCEPT_SHRINK_K          = 10.0  # constante de shrinkage por cliente
ACCEPT_LOGIT_SCALE       = 4.0  # escala residuo->logit en el offset por cliente
