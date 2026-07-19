"""db/connection.py — SQLite singleton con auto-migraciones."""

from __future__ import annotations
import sqlite3
import logging
import threading
from contextlib import contextmanager
from functools import wraps
from pathlib import Path

logger = logging.getLogger("kyo.db")

_conn: sqlite3.Connection | None = None
_CONNECTION_LOCK = threading.RLock()
_LOCK_STATE = threading.local()


@contextmanager
def connection_lock(conn: sqlite3.Connection | None = None):
    """Serialize shared SQLite use and rollback an outer failed operation.

    Nested repository calls share the reentrant lock. Only the outer boundary
    rolls back, so an inner helper cannot undo a successful enclosing unit of
    work prematurely.
    """
    with _CONNECTION_LOCK:
        depth = getattr(_LOCK_STATE, "depth", 0)
        _LOCK_STATE.depth = depth + 1
        try:
            yield
        except Exception:
            if depth == 0 and conn is not None:
                conn.rollback()
            raise
        finally:
            _LOCK_STATE.depth = depth


def with_connection_lock(func):
    """Decorator for repository functions that access the shared connection."""
    @wraps(func)
    def locked(*args, **kwargs):
        conn = args[0] if args else kwargs.get("conn")
        with connection_lock(conn):
            return func(*args, **kwargs)
    return locked


@contextmanager
def connection_scope():
    """Yield the current connection while preventing close/reconnect races."""
    with _CONNECTION_LOCK:
        conn = _conn
        if conn is None:
            raise RuntimeError("DB not connected — call db.connect() first")
        with connection_lock(conn):
            yield conn


def connect(db_path: Path) -> None:
    global _conn
    with _CONNECTION_LOCK:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        new_conn = sqlite3.connect(
            str(db_path), check_same_thread=False, detect_types=sqlite3.PARSE_DECLTYPES
        )
        try:
            with connection_lock(new_conn):
                new_conn.row_factory = sqlite3.Row
                new_conn.execute("PRAGMA journal_mode=WAL")
                new_conn.execute("PRAGMA foreign_keys=ON")
                _run_migrations(new_conn)
                _cleanup_retired_marketpulse_leads(new_conn)
        except Exception:
            new_conn.rollback()
            new_conn.close()
            raise
        old_conn = _conn
        _conn = new_conn
        if old_conn is not None:
            old_conn.close()
        logger.info(f"[db] connected: {db_path}")


def get_conn() -> sqlite3.Connection:
    with connection_lock():
        if _conn is None:
            raise RuntimeError("DB not connected — call db.connect() first")
        return _conn


def close() -> None:
    global _conn
    with connection_lock():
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
    # Archivos de metas validados para Reporte FX. El contenido se conserva
    # localmente para poder regenerar el reporte después de recargar la UI.
    """CREATE TABLE IF NOT EXISTS report_targets (
      id TEXT PRIMARY KEY, content_hash TEXT NOT NULL UNIQUE,
      filename TEXT NOT NULL, content_type TEXT, content BLOB NOT NULL,
      source_schema TEXT NOT NULL, rows INTEGER NOT NULL, size_bytes INTEGER NOT NULL,
      created_at TEXT NOT NULL, last_used_at TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_report_targets_last_used ON report_targets(last_used_at DESC)",
    # Barras intradía (export Bloomberg/BQuant) para el motor de volatilidad.
    # Acumulativas por (pair, ts): re-subir una ventana que se solapa no duplica.
    """CREATE TABLE IF NOT EXISTS market_intraday_bars (
      pair TEXT NOT NULL, ts TEXT NOT NULL,
      open REAL, high REAL, low REAL, close REAL NOT NULL,
      PRIMARY KEY (pair, ts))""",
]


def _run_migrations(conn: sqlite3.Connection) -> None:
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS _migrations (id INTEGER PRIMARY KEY, sql TEXT)")
        applied = {r[0] for r in conn.execute("SELECT sql FROM _migrations").fetchall()}
        new = 0
        for sql in MIGRATIONS:
            norm = " ".join(sql.split())
            if norm not in applied:
                conn.execute(sql)
                conn.execute("INSERT INTO _migrations (sql) VALUES (?)", (norm,))
                new += 1
        if new:
            conn.commit()
            logger.info(f"[db] {new} migration(s) applied")
    except Exception:
        conn.rollback()
        raise


def _cleanup_retired_marketpulse_leads(conn: sqlite3.Connection) -> None:
    """Remove rows produced by the retired engine when the optional table exists."""
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'unified_leads'"
    ).fetchone()
    if not exists:
        return
    conn.execute(
        "DELETE FROM unified_leads WHERE lower(trim(tag)) IN ('market pulse', 'marketpulse')"
    )
    conn.commit()
