"""api/market.py — /api/market/* (delega a src/market_data.py)"""

from __future__ import annotations
from fastapi import APIRouter, Request

router = APIRouter()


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
    symbol = request.query_params.get("symbol", "USDPEN")
    try:
        from kyo.market.infrastructure.data_provider import get_ticker
        return get_ticker(symbol)
    except Exception as exc:
        return {"error": str(exc), "symbol": symbol, "price": None}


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

