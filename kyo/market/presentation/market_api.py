"""api/market.py — /api/market/* (delega a src/market_data.py)"""

from __future__ import annotations
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from kyo.shared.application.state import app_state

router = APIRouter()


class TradeSenseRefreshRequest(BaseModel):
    """Inputs owned by TradeSense; retired signal-engine fields are rejected."""

    model_config = ConfigDict(extra="forbid")

    clients: list[dict] | None = None
    operations: list[dict] | None = None
    quotes: list[dict] | None = None
    useAI: bool = True


@router.post("/api/tradesense/refresh")
async def refresh_tradesense(data: TradeSenseRefreshRequest):
    payload = app_state.payload or {}
    clients = data.clients if data.clients is not None else payload.get("clients", [])
    operations = data.operations if data.operations is not None else payload.get("allQuotes", [])
    quotes = data.quotes if data.quotes is not None else []
    try:
        from kyo.market.application.tradesense import build_tradesense

        return build_tradesense(
            clients=clients,
            operations=operations,
            quotes=quotes,
            use_ai=data.useAI,
        )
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


@router.get("/api/market/vol")
async def vol(request: Request):
    pair = request.query_params.get("pair", "USD/PEN")
    try:
        from kyo.market.infrastructure.volatility_provider import get_vol
        return get_vol(pair)
    except Exception as exc:
        return {"error": str(exc), "pair": pair, "vol": None}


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
