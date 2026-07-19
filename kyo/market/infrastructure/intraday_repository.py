"""Persistencia de barras intradía Bloomberg (BQuant) en SQLite.

Las barras se acumulan por (pair, ts) con INSERT OR REPLACE: re-subir un export
que se solapa con lo anterior actualiza sin duplicar, así el trader puede subir
su ventana de 140 días cada cierto tiempo y la historia se extiende sola.
"""

from __future__ import annotations

import sqlite3

import pandas as pd

from kyo.shared.infrastructure.database import with_connection_lock

DEFAULT_PAIR = "USD/PEN"


@with_connection_lock
def upsert_bars(conn: sqlite3.Connection, bars: pd.DataFrame, pair: str = DEFAULT_PAIR) -> int:
    rows = []
    for r in bars.itertuples(index=False):
        ts = pd.Timestamp(r.ts)
        rows.append((
            pair, ts.isoformat(),
            None if pd.isna(r.open) else float(r.open),
            None if pd.isna(r.high) else float(r.high),
            None if pd.isna(r.low) else float(r.low),
            float(r.close),
        ))
    conn.executemany(
        "INSERT OR REPLACE INTO market_intraday_bars (pair, ts, open, high, low, close) "
        "VALUES (?, ?, ?, ?, ?, ?)", rows,
    )
    conn.commit()
    return len(rows)


@with_connection_lock
def load_bars(conn: sqlite3.Connection, pair: str = DEFAULT_PAIR) -> pd.DataFrame:
    rows = conn.execute(
        "SELECT ts, open, high, low, close FROM market_intraday_bars WHERE pair = ? ORDER BY ts",
        (pair,),
    ).fetchall()
    return pd.DataFrame([dict(r) for r in rows], columns=["ts", "open", "high", "low", "close"])


@with_connection_lock
def status(conn: sqlite3.Connection, pair: str = DEFAULT_PAIR) -> dict:
    row = conn.execute(
        "SELECT COUNT(*) AS bars, MIN(ts) AS first_ts, MAX(ts) AS last_ts, "
        "COUNT(DISTINCT substr(ts, 1, 10)) AS days "
        "FROM market_intraday_bars WHERE pair = ?", (pair,),
    ).fetchone()
    return {
        "pair": pair,
        "bars": int(row["bars"] or 0),
        "days": int(row["days"] or 0),
        "firstTs": row["first_ts"],
        "lastTs": row["last_ts"],
    }


@with_connection_lock
def clear(conn: sqlite3.Connection, pair: str = DEFAULT_PAIR) -> int:
    cur = conn.execute("DELETE FROM market_intraday_bars WHERE pair = ?", (pair,))
    conn.commit()
    return int(cur.rowcount or 0)
