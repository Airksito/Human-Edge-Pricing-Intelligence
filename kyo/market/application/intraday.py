"""Intradía Bloomberg (BQuant) → volatilidad realizada y pronóstico HAR-RV.

El trader exporta barras de 1 minuto del USD/PEN desde BQuant (hasta ~140 días
hábiles) y las sube en Fuentes de datos. De ahí salen tres cosas que el CDN
diario no puede dar:

  1. **Volatilidad realizada por día** (RV_d = Σ r²_intradía) — un estimador
     mucho más preciso que el cierre-a-cierre diario.
  2. **Pronóstico HAR-RV** (Corsi 2009): regresión de RV_{t+1} sobre los
     promedios diario/semanal/mensual de RV — el estándar de la industria para
     pronosticar vol realizada; con datos intradía supera al GARCH.
  3. **Perfil horario**: a qué horas se concentra la varianza del día — insight
     de timing para cotizar.

Este módulo es pandas/numpy puro (sin FastAPI, sin SQLite) — testeable aislado.
"""

from __future__ import annotations

import io
import math
import re
import unicodedata

import numpy as np
import pandas as pd

# Sanidad de niveles para USD/PEN: descarta filas de otro par u otras unidades.
RATE_MIN, RATE_MAX = 1.5, 8.0
MIN_BARS_PER_DAY = 30       # menos barras que esto → el día no es representativo
HAR_MIN_DAYS = 30           # mínimo de días con RV para ajustar el HAR
ANNUALIZE = math.sqrt(252)

# Solo nombres que denotan fecha+hora COMBINADAS. "date"/"time" sueltos se
# tratan aparte: si vienen ambos se concatenan (export típico de BQuant).
_TS_ALIASES = {"datetime", "date time", "timestamp", "fecha hora",
               "index", "unnamed: 0", "ts", "bar time", "period"}
_CLOSE_ALIASES = {"close", "px last", "px_last", "last", "last price", "last_price",
                  "close px", "precio", "value", "mid", "px close", "close_price"}
_OPEN_ALIASES = {"open", "px open", "px_open", "open px", "first"}
_HIGH_ALIASES = {"high", "px high", "px_high", "max"}
_LOW_ALIASES = {"low", "px low", "px_low", "min"}


def _key(name: object) -> str:
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[\s_]+", " ", text).strip().lower()


def _read_table(content: bytes, filename: str) -> pd.DataFrame:
    lower = filename.lower()
    if lower.endswith((".xlsx", ".xlsm", ".xls")):
        buf = io.BytesIO(content)
        for engine in ("calamine", "openpyxl", None):
            try:
                kwargs = {"engine": engine} if engine else {}
                return pd.read_excel(buf, **kwargs)
            except Exception:
                buf.seek(0)
        raise ValueError(f"No se pudo leer el Excel {filename}.")
    for sep in (",", ";", "\t", "|"):
        for enc in ("utf-8-sig", "utf-8", "latin-1"):
            try:
                frame = pd.read_csv(io.BytesIO(content), sep=sep, encoding=enc)
                if len(frame.columns) >= 2:
                    return frame
            except Exception:
                continue
    raise ValueError(f"No se pudo leer el CSV {filename}; verifica separador y codificación.")


def _find_column(columns, aliases: set[str]) -> str | None:
    for col in columns:
        if _key(col) in aliases:
            return col
    return None


def parse_bars(content: bytes, filename: str) -> tuple[pd.DataFrame, list[str]]:
    """Bytes del export BQuant (CSV/Excel) → DataFrame [ts, open, high, low, close].

    Tolerante a las variantes típicas: timestamp como columna o como índice
    exportado, DATE + TIME separados, precios como PX_LAST/close/last/value,
    con o sin OHLC completo (si solo hay cierre, open/high/low quedan nulos).
    """
    raw = _read_table(content, filename)
    warnings: list[str] = []

    ts_col = _find_column(raw.columns, _TS_ALIASES)
    date_col = _find_column(raw.columns, {"date", "fecha", "dates"})
    time_col = _find_column(raw.columns, {"time", "hora"})
    if ts_col is None and date_col is not None and time_col is not None:
        raw["__ts"] = raw[date_col].astype(str).str.strip() + " " + raw[time_col].astype(str).str.strip()
        ts_col = "__ts"
    if ts_col is None and date_col is not None:
        # Última opción: una columna de fecha sola (si trae hora embebida sirve;
        # si es solo fecha, el mínimo de barras por día lo rechazará después).
        ts_col = date_col
    if ts_col is None:
        raise ValueError(
            "No se encontró la columna de fecha/hora. El export debe incluir una "
            "columna datetime (o DATE + TIME) — ver la plantilla BQuant."
        )

    close_col = _find_column(raw.columns, _CLOSE_ALIASES)
    if close_col is None:
        raise ValueError(
            "No se encontró la columna de precio (close / PX_LAST / last / value)."
        )

    out = pd.DataFrame({
        "ts": pd.to_datetime(raw[ts_col], errors="coerce"),
        "close": pd.to_numeric(raw[close_col], errors="coerce"),
    })
    for name, aliases in (("open", _OPEN_ALIASES), ("high", _HIGH_ALIASES), ("low", _LOW_ALIASES)):
        col = _find_column(raw.columns, aliases)
        out[name] = pd.to_numeric(raw[col], errors="coerce") if col is not None else np.nan

    source_rows = len(out)
    out = out[out["ts"].notna() & out["close"].notna()]
    sane = out["close"].between(RATE_MIN, RATE_MAX)
    if (~sane).any():
        warnings.append(f"{int((~sane).sum())} filas descartadas por precio fuera del rango USD/PEN ({RATE_MIN}–{RATE_MAX}).")
        out = out[sane]
    out = out.drop_duplicates(subset="ts", keep="last").sort_values("ts").reset_index(drop=True)
    dropped = source_rows - len(out)
    if dropped and not warnings:
        warnings.append(f"{dropped} filas descartadas por fecha o precio inválido.")
    if len(out) < MIN_BARS_PER_DAY:
        raise ValueError(f"El archivo solo tiene {len(out)} barras válidas — se esperan miles (1-min × varios días).")
    return out[["ts", "open", "high", "low", "close"]], warnings


# ---------------------------------------------------------------------------
# Volatilidad realizada diaria


def daily_realized_vol(bars: pd.DataFrame) -> pd.DataFrame:
    """RV por día: suma de retornos log al cuadrado de las barras intradía.
    Devuelve [date, rv, vol_daily, bars, close] solo para días representativos."""
    df = bars.copy()
    df["ts"] = pd.to_datetime(df["ts"], errors="coerce")
    df = df[df["ts"].notna() & (pd.to_numeric(df["close"], errors="coerce") > 0)].sort_values("ts")
    df["date"] = df["ts"].dt.date
    df["logp"] = np.log(df["close"].astype(float))
    df["ret"] = df.groupby("date")["logp"].diff()

    grouped = df.groupby("date").agg(
        rv=("ret", lambda s: float(np.nansum(np.square(s)))),
        bars=("ret", "count"),
        close=("close", "last"),
    ).reset_index()
    grouped = grouped[grouped["bars"] >= MIN_BARS_PER_DAY].reset_index(drop=True)
    grouped["vol_daily"] = np.sqrt(grouped["rv"])
    return grouped


def har_forecast(daily: pd.DataFrame) -> dict:
    """HAR-RV (Corsi): RV_{t+1} = β0 + βd·RV_t + βw·RV̄_5 + βm·RV̄_22 (OLS).
    Con menos de HAR_MIN_DAYS cae a un EWMA sobre la serie de RV."""
    rv = daily["rv"].astype(float).to_numpy()
    n = len(rv)
    if n < 10:
        return {"available": False, "reason": f"Solo {n} días con RV — se necesitan al menos 10."}

    def _ewma_rv() -> float:
        lam = 0.94
        var = rv[0]
        for x in rv[1:]:
            var = lam * var + (1 - lam) * x
        return float(var)

    if n < HAR_MIN_DAYS:
        forecast_rv, model, coefs, r2 = _ewma_rv(), "EWMA-RV(λ=0.94)", None, None
    else:
        rows, target = [], []
        for t in range(21, n - 1):
            rows.append([1.0, rv[t], rv[t - 4:t + 1].mean(), rv[t - 21:t + 1].mean()])
            target.append(rv[t + 1])
        X = np.asarray(rows)
        y = np.asarray(target)
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        pred_in = X @ beta
        ss_res = float(np.sum((y - pred_in) ** 2))
        ss_tot = float(np.sum((y - y.mean()) ** 2)) or 1e-18
        r2 = round(1 - ss_res / ss_tot, 3)
        x_now = np.array([1.0, rv[-1], rv[-5:].mean(), rv[-22:].mean()])
        forecast_rv = float(x_now @ beta)
        model, coefs = "HAR-RV", {"const": round(float(beta[0]), 8), "daily": round(float(beta[1]), 4),
                                  "weekly": round(float(beta[2]), 4), "monthly": round(float(beta[3]), 4)}
        if not np.isfinite(forecast_rv) or forecast_rv <= 0:
            forecast_rv, model, coefs, r2 = _ewma_rv(), "EWMA-RV(λ=0.94)", None, None

    daily_vol = math.sqrt(forecast_rv)
    recent = float(np.mean(rv[-5:]))
    window = float(np.mean(rv))
    ratio = math.sqrt(recent / window) if window > 0 else 1.0
    trend = "subiendo" if ratio > 1.15 else "bajando" if ratio < 0.87 else "estable"
    return {
        "available": True,
        "model": model,
        "forecastDailyVolPct": round(daily_vol * 100, 3),
        "forecastAnnualizedPct": round(daily_vol * ANNUALIZE * 100, 2),
        "volTrend": trend,
        "days": n,
        "harR2": r2,
        "harCoefficients": coefs,
    }


def hour_profile(bars: pd.DataFrame) -> dict:
    """Distribución de la varianza intradía por hora del día (hora de la data,
    normalmente Lima). Devuelve la lista completa y una etiqueta con el bloque
    de 2 horas consecutivas que concentra más varianza."""
    df = bars.copy()
    df["ts"] = pd.to_datetime(df["ts"], errors="coerce")
    df = df[df["ts"].notna() & (pd.to_numeric(df["close"], errors="coerce") > 0)].sort_values("ts")
    df["date"] = df["ts"].dt.date
    df["logp"] = np.log(df["close"].astype(float))
    df["ret2"] = df.groupby("date")["logp"].diff() ** 2
    by_hour = df.groupby(df["ts"].dt.hour)["ret2"].sum()
    total = float(by_hour.sum())
    if not total:
        return {"hours": [], "peakLabel": None, "peakSharePct": None}
    shares = {int(h): float(v) / total * 100 for h, v in by_hour.items()}
    hours = [{"hour": h, "sharePct": round(s, 1)} for h, s in sorted(shares.items())]
    best_start, best_share = None, -1.0
    for h in sorted(shares):
        window = shares.get(h, 0) + shares.get(h + 1, 0)
        if window > best_share:
            best_share, best_start = window, h
    label = f"{best_start:02d}:00–{best_start + 2:02d}:00" if best_start is not None else None
    return {"hours": hours, "peakLabel": label, "peakSharePct": round(best_share, 1) if best_start is not None else None}
