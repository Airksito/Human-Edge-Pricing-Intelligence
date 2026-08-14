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
                _ensure_agenda_columns(new_conn)
                _ensure_quote_fx_columns(new_conn)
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
      cu TEXT PRIMARY KEY, name TEXT, sector TEXT, segment TEXT, phone TEXT,
      updated_at TEXT)""",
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
    # Matriz editable 2025/2026 generada desde el detalle. Se guarda por banca
    # y dimensión (ejecutivo/trader/cartera), independiente del nombre físico
    # del Excel, para que una recarga mensual no obligue a digitarla otra vez.
    """CREATE TABLE IF NOT EXISTS report_target_matrices (
      portfolio_key TEXT NOT NULL, dimension TEXT NOT NULL,
      targets_json TEXT NOT NULL DEFAULT '{}', updated_at TEXT NOT NULL,
      PRIMARY KEY (portfolio_key, dimension))""",
    # Barras intradía (export Bloomberg/BQuant) para el motor de volatilidad.
    # Acumulativas por (pair, ts): re-subir una ventana que se solapa no duplica.
    """CREATE TABLE IF NOT EXISTS market_intraday_bars (
      pair TEXT NOT NULL, ts TEXT NOT NULL,
      open REAL, high REAL, low REAL, close REAL NOT NULL,
      PRIMARY KEY (pair, ts))""",
    # Agenda comercial personal. Es una entidad nueva porque un cliente puede
    # tener varias citas/promesas simultaneas; lead_tracking solo admite una.
    """CREATE TABLE IF NOT EXISTS agenda_items (
      id TEXT PRIMARY KEY,
      owner_id TEXT NOT NULL, owner_name TEXT NOT NULL,
      cu TEXT NOT NULL, client_name TEXT NOT NULL, title TEXT NOT NULL,
      kind TEXT NOT NULL CHECK(kind IN ('promised_operation','follow_up','meeting')),
      scheduled_date TEXT NOT NULL, scheduled_time TEXT, all_day INTEGER NOT NULL DEFAULT 1,
      status TEXT NOT NULL CHECK(status IN ('pending','completed','cancelled')),
      contact_state TEXT NOT NULL CHECK(contact_state IN
        ('required','contacted','no_answer','rescheduled','promise_confirmed','will_not_operate')),
      channel TEXT, product TEXT, direction TEXT, currency TEXT, volume_usd REAL,
      notes TEXT, location TEXT, intelligence_snapshot TEXT NOT NULL DEFAULT '{}',
      organizer_name TEXT, organizer_email TEXT, reminder_minutes INTEGER NOT NULL DEFAULT 15,
      ics_uid TEXT NOT NULL UNIQUE, sequence INTEGER NOT NULL DEFAULT 0,
      graph_provider TEXT, graph_event_id TEXT, graph_transaction_id TEXT, sync_status TEXT,
      completed_at TEXT, cancelled_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_agenda_items_owner_date ON agenda_items(owner_id, scheduled_date, status)",
    "CREATE INDEX IF NOT EXISTS idx_agenda_items_owner_cu ON agenda_items(owner_id, cu)",
    """CREATE TABLE IF NOT EXISTS agenda_contacts (
      id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
      scope TEXT NOT NULL CHECK(scope IN ('client','bank')), cu TEXT,
      name TEXT, email TEXT, phone TEXT, role TEXT, team TEXT,
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_agenda_contacts_owner_cu ON agenda_contacts(owner_id, cu, scope)",
    """CREATE TABLE IF NOT EXISTS agenda_participants (
      id TEXT PRIMARY KEY, item_id TEXT NOT NULL, contact_id TEXT,
      scope TEXT NOT NULL CHECK(scope IN ('client','bank')),
      name TEXT, email TEXT, role TEXT, team TEXT, created_at TEXT NOT NULL,
      FOREIGN KEY(item_id) REFERENCES agenda_items(id) ON DELETE CASCADE,
      FOREIGN KEY(contact_id) REFERENCES agenda_contacts(id) ON DELETE SET NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_agenda_participants_item ON agenda_participants(item_id)",
    """CREATE TABLE IF NOT EXISTS agenda_interactions (
      id TEXT PRIMARY KEY, item_id TEXT NOT NULL, owner_id TEXT NOT NULL,
      outcome TEXT NOT NULL CHECK(outcome IN
        ('contacted','no_answer','rescheduled','promise_confirmed','will_not_operate')),
      channel TEXT, notes TEXT, occurred_at TEXT NOT NULL, created_at TEXT NOT NULL,
      contact_id TEXT, contact_name TEXT, actor_name TEXT,
      FOREIGN KEY(item_id) REFERENCES agenda_items(id) ON DELETE CASCADE)""",
    "CREATE INDEX IF NOT EXISTS idx_agenda_interactions_item ON agenda_interactions(item_id, occurred_at DESC)",
    # Checklist del Calendario: a quien ya contacto/cotizo el trader ESE dia.
    # Entidad propia y no una interaccion de agenda porque una interaccion exige
    # un compromiso padre, y aqui la fila del calendario es un pronostico sin id.
    # La llave (owner_id, cu, fecha) es la misma identidad que ya usa la UI.
    # `contacted`/`quoted` admiten NULL a proposito: NULL en `quoted` significa
    # "usa la evidencia de la tabla quotes"; 0/1 es una decision explicita del
    # trader que vence a esa evidencia en ambos sentidos.
    """CREATE TABLE IF NOT EXISTS client_followups (
      owner_id TEXT NOT NULL, cu TEXT NOT NULL, followup_date TEXT NOT NULL,
      contacted INTEGER, quoted INTEGER, updated_at TEXT NOT NULL,
      PRIMARY KEY (owner_id, cu, followup_date))""",
    "CREATE INDEX IF NOT EXISTS idx_client_followups_owner_date ON client_followups(owner_id, followup_date)",
    # La evidencia automatica de "cotizado" barre `quotes` por rango de fecha y
    # hasta ahora el unico indice era por CU.
    "CREATE INDEX IF NOT EXISTS idx_quotes_fecha ON quotes(fecha)",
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


def _ensure_text_columns(conn: sqlite3.Connection, table: str, names: tuple[str, ...]) -> None:
    """Agrega columnas TEXT faltantes a ``table`` si la tabla ya existe.

    SQLite no ofrece ``ADD COLUMN IF NOT EXISTS``. Inspeccionar antes permite
    completar el esquema sin romper bases que ya recibieron la tabla inicial.
    """
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
    ).fetchone()
    if not exists:
        return
    columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    for name in names:
        if name not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} TEXT")


def _ensure_agenda_columns(conn: sqlite3.Connection) -> None:
    """Compatibilidad con bases abiertas antes de estos campos."""
    _ensure_text_columns(
        conn, "agenda_interactions", ("contact_id", "contact_name", "actor_name")
    )
    # Teléfono de contacto: se agregó después de la tabla original.
    _ensure_text_columns(conn, "agenda_contacts", ("phone",))
    _ensure_text_columns(conn, "client_overrides", ("phone",))
    columns = {row[1] for row in conn.execute("PRAGMA table_info(agenda_items)")}
    definitions = {
        "recurrence_series_id": "TEXT",
        "recurrence_rule": "TEXT",
        "recurrence_index": "INTEGER",
        "recurrence_generated_until": "TEXT",
    }
    for name, definition in definitions.items():
        if name not in columns:
            conn.execute(f"ALTER TABLE agenda_items ADD COLUMN {name} {definition}")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_agenda_items_owner_series "
        "ON agenda_items(owner_id, recurrence_series_id, scheduled_date)"
    )
    conn.commit()


def _ensure_quote_fx_columns(conn: sqlite3.Connection) -> None:
    """Migración aditiva de cotizaciones anteriores al Spot multimoneda."""
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'quotes'"
    ).fetchone()
    if not exists:
        return
    columns = {row[1] for row in conn.execute("PRAGMA table_info(quotes)")}
    definitions = {
        "volumen_div": "REAL",
        "tc_tr": "REAL",
        "usd_pen_reference": "REAL",
        "rof_pen": "REAL",
        "spread_source": "REAL",
        "quote_convention": "TEXT",
        "volume_basis": "TEXT",
        "quality_flags": "TEXT",
    }
    for name, sql_type in definitions.items():
        if name not in columns:
            conn.execute(f"ALTER TABLE quotes ADD COLUMN {name} {sql_type}")
    conn.commit()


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
