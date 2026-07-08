"""db/connection.py — SQLite singleton con auto-migraciones."""

from __future__ import annotations
import sqlite3
import logging
from pathlib import Path

logger = logging.getLogger("kyo.db")

_conn: sqlite3.Connection | None = None


def connect(db_path: Path) -> None:
    global _conn
    db_path.parent.mkdir(parents=True, exist_ok=True)
    _conn = sqlite3.connect(str(db_path), check_same_thread=False, detect_types=sqlite3.PARSE_DECLTYPES)
    _conn.row_factory = sqlite3.Row
    _conn.execute("PRAGMA journal_mode=WAL")
    _conn.execute("PRAGMA foreign_keys=ON")
    _run_migrations()
    logger.info(f"[db] connected: {db_path}")


def get_conn() -> sqlite3.Connection:
    if _conn is None:
        raise RuntimeError("DB not connected — call db.connect() first")
    return _conn


def close() -> None:
    global _conn
    if _conn:
        _conn.close()
        _conn = None


MIGRATIONS = [
    """CREATE TABLE IF NOT EXISTS quotes (
      id TEXT PRIMARY KEY, fecha TEXT, cu TEXT, cliente TEXT, producto TEXT, moneda TEXT,
      tipo TEXT, volumen_usd REAL, spread REAL, tc REAL, estado TEXT, trader TEXT, canal TEXT,
      motivo_rechazo TEXT, spread_competidor REAL, contraoferta REAL, notas TEXT,
      sim_meta TEXT, source TEXT, created_at TEXT, updated_at TEXT)""",
    """CREATE TABLE IF NOT EXISTS chats (
      id TEXT PRIMARY KEY, cu TEXT, nombre_cliente TEXT, contenido TEXT, fecha TEXT, created_at TEXT)""",
    "CREATE INDEX IF NOT EXISTS idx_quotes_cu ON quotes(cu)",
    # Correcciones manuales por CU (nombre/sector/segmento) que sobreviven a
    # recargas y se aplican sobre el libro Excel/demo para TODOS los usuarios.
    """CREATE TABLE IF NOT EXISTS client_overrides (
      cu TEXT PRIMARY KEY, name TEXT, sector TEXT, segment TEXT, updated_at TEXT)""",
    # Bitácora de archivos cargados en Fuentes de Datos (Transacciones y
    # Cotizaciones rechazadas). Solo historial — no permite restaurar una
    # versión anterior como dataset activo.
    """CREATE TABLE IF NOT EXISTS upload_history (
      id TEXT PRIMARY KEY, dataset TEXT, filename TEXT, rows INTEGER,
      status TEXT, message TEXT, uploaded_at TEXT)""",
    "CREATE INDEX IF NOT EXISTS idx_upload_history_dataset ON upload_history(dataset)",
]


def _run_migrations() -> None:
    _conn.execute("CREATE TABLE IF NOT EXISTS _migrations (id INTEGER PRIMARY KEY, sql TEXT)")
    applied = {r[0] for r in _conn.execute("SELECT sql FROM _migrations").fetchall()}
    new = 0
    for sql in MIGRATIONS:
        norm = " ".join(sql.split())
        if norm not in applied:
            _conn.execute(sql)
            _conn.execute("INSERT INTO _migrations (sql) VALUES (?)", (norm,))
            new += 1
    if new:
        _conn.commit()
        logger.info(f"[db] {new} migration(s) applied")

