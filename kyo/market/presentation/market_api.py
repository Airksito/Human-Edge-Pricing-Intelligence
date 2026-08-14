"""api/market.py — /api/market/* (delega a src/market_data.py)"""

from __future__ import annotations
from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict

from kyo.shared.application.state import app_state

router = APIRouter()

MAX_INTRADAY_BYTES = 60 * 1024 * 1024   # 140 días × 1-min en Excel cabe holgado
MAX_INTRADAY_FILES = 50                 # backfill de años = decenas de ventanas, no cientos


class TradeSenseRefreshRequest(BaseModel):
    """Inputs owned by TradeSense; retired signal-engine fields are rejected."""

    model_config = ConfigDict(extra="forbid")

    clients: list[dict] | None = None
    operations: list[dict] | None = None
    quotes: list[dict] | None = None


@router.post("/api/tradesense/refresh")
async def refresh_tradesense(data: TradeSenseRefreshRequest):
    payload = app_state.payload or {}
    clients = data.clients if data.clients is not None else payload.get("clients", [])
    operations = data.operations if data.operations is not None else payload.get("allQuotes", [])
    quotes = data.quotes if data.quotes is not None else []
    try:
        from kyo.market.application.tradesense import build_tradesense

        return build_tradesense(clients=clients, operations=operations, quotes=quotes)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@router.get("/api/market/context")
async def market_context(request: Request):
    pair = request.query_params.get("pair", "USD-PEN")
    try:
        from kyo.market.infrastructure.data_provider import get_market_context
        return get_market_context(pair)
    except Exception as exc:
        return {"error": str(exc), "usd_pen": None, "bcrp": None}


@router.get("/api/market/ticker")
async def ticker(request: Request):
    try:
        from kyo.market.infrastructure.data_provider import get_market_ticker
        return get_market_ticker()
    except Exception as exc:
        return {"error": str(exc), "ticker": []}


@router.get("/api/shell/init")
async def shell_init():
    """Single endpoint for shell bootstrap — replaces 3 separate fetches on page load."""
    try:
        from kyo.market.infrastructure.data_provider import get_market_context, get_market_ticker
        from kyo.quotes.infrastructure.repository import query_slim
        from kyo.shared.infrastructure.database import connection_scope
        market = get_market_context("USD/PEN")
        ticker_data = get_market_ticker().get("ticker", [])
        with connection_scope() as conn:
            quotes = [q for q in query_slim(conn) if q.get("source") != "upload"]
        pending = sum(1 for q in quotes if q.get("estado") in ("Pendiente", "Negociada", "En negociación"))
        return {"market": market, "ticker": ticker_data, "pendingCount": pending}
    except Exception as exc:
        return {"market": None, "ticker": [], "pendingCount": 0}


@router.post("/api/market/intraday")
async def upload_intraday(files: list[UploadFile] = File(...)):
    """Sube uno o varios exports intradía de Bloomberg/BQuant (USD/PEN, barras 1-min).

    Pensado también para el backfill histórico: el notebook de loop de BQuant
    (docs/notebooks/bquant_export_usdpen.ipynb) produce un CSV por ventana de
    ~140 días hábiles y acá se suben todos juntos. Cada archivo se valida y se
    registra en la bitácora por separado (un chunk corrupto no tumba el resto),
    pero las barras válidas se concatenan, se deduplican por timestamp y se
    insertan con UNA sola transacción SQLite. Al final se invalida la caché de
    volatilidad para que el HAR-RV tome la serie extendida de inmediato."""
    import pandas as pd

    from kyo.market.application import intraday as iq
    from kyo.market.infrastructure import intraday_repository as bars_repo
    from kyo.market.infrastructure.volatility_provider import invalidate_cache
    from kyo.shared.infrastructure import upload_history_repository as history_db
    from kyo.shared.infrastructure.database import connection_scope

    if len(files) > MAX_INTRADAY_FILES:
        raise HTTPException(413, f"Máximo {MAX_INTRADAY_FILES} archivos por carga.")

    parsed: list[tuple[str, pd.DataFrame, list[str]]] = []
    failed: list[tuple[str, str]] = []
    for file in files:
        filename = file.filename or "intraday.csv"
        content = await file.read()
        if len(content) > MAX_INTRADAY_BYTES:
            failed.append((filename, "El archivo supera el límite de 60 MB."))
            continue
        try:
            bars, warns = iq.parse_bars(content, filename)
            parsed.append((filename, bars, warns))
        except ValueError as exc:
            failed.append((filename, str(exc)))

    if not parsed:
        with connection_scope() as conn:
            for filename, error in failed:
                history_db.insert(conn, "intraday", filename, 0, status="error", message=error)
        detail = failed[0][1] if len(failed) == 1 else (
            "Ningún archivo pudo procesarse: " + " · ".join(f"{n}: {e}" for n, e in failed)
        )
        raise HTTPException(400, detail)

    combined = pd.concat([bars for _, bars, _ in parsed], ignore_index=True)
    combined = combined.drop_duplicates(subset="ts", keep="last").sort_values("ts").reset_index(drop=True)

    file_results = []
    with connection_scope() as conn:
        inserted = bars_repo.upsert_bars(conn, combined)
        status_row = bars_repo.status(conn)
        daily = iq.daily_realized_vol(combined)
        for filename, bars, warns in parsed:
            message = f"{len(bars):,} barras" + (f" · {warns[0]}" if warns else "")
            history_db.insert(conn, "intraday", filename, len(bars), status="processed", message=message)
            file_results.append({"filename": filename, "rows": len(bars), "status": "processed", "message": message})
        for filename, error in failed:
            history_db.insert(conn, "intraday", filename, 0, status="error", message=error)
            file_results.append({"filename": filename, "rows": 0, "status": "error", "message": error})
    invalidate_cache()

    warnings = [w for _, _, warns in parsed for w in warns]
    return {
        "ok": True, "rows": inserted, "daysInFile": int(len(daily)),
        "filesProcessed": len(parsed), "filesFailed": len(failed),
        "warnings": warnings, "store": status_row, "files": file_results,
    }


@router.get("/api/market/intraday/status")
async def intraday_status():
    """Resumen de la serie intradía persistida (para la card de Fuentes de datos)."""
    from kyo.market.infrastructure import intraday_repository as bars_repo
    from kyo.shared.infrastructure.database import connection_scope
    try:
        with connection_scope() as conn:
            return {"ok": True, **bars_repo.status(conn)}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "bars": 0, "days": 0}


@router.get("/api/market/vol")
async def vol(request: Request):
    """Contexto de volatilidad USD/PEN: realizada + pronóstico quant (GARCH/EWMA),
    régimen y prima en bps. Antes llamaba a un `get_vol` inexistente y devolvía
    siempre un error silencioso."""
    pair = request.query_params.get("pair", "USD/PEN")
    try:
        from kyo.market.infrastructure.volatility_provider import get_vol_context
        ctx = dict(get_vol_context())
        ctx.pop("history", None)  # la serie diaria completa no aporta a la UI
        ctx["pair"] = pair
        return ctx
    except Exception as exc:
        return {"error": str(exc), "pair": pair, "available": False}


@router.get("/api/market/fintech")
async def fintech():
    try:
        from kyo.market.infrastructure.data_provider import get_fintech_rates
        return get_fintech_rates()
    except Exception as exc:
        return {"error": str(exc), "rates": []}


@router.get("/api/market/pairs")
async def pairs():
    try:
        from kyo.market.infrastructure.data_provider import get_all_pairs
        return get_all_pairs()
    except Exception as exc:
        return {"error": str(exc), "pairs": []}


@router.get("/api/market/spot")
async def spot(request: Request):
    """TC de mercado sin fallback sintético para el Cotizador multimoneda."""
    pair = request.query_params.get("pair", "USD/PEN")
    from kyo.market.infrastructure.data_provider import get_spot_quote
    quote = get_spot_quote(pair)
    if quote.get("rate") is None:
        raise HTTPException(503, f"No hay una referencia de mercado disponible para {pair}.")
    return {"ok": True, **quote}
