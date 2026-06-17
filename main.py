"""main.py — KYO2 FastAPI server.
Arranque: uvicorn main:app --port 8502 --reload
       o: python main.py
       o: run.bat
"""

from __future__ import annotations
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import config
from db.connection import connect as db_connect, close as db_close
from pipeline.orchestrator import restore_last_upload
from state import app_state

# Importar routers
from api import data, market, marketpulse, featured, quotes, pricing, ai

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(config.DATA_DIR / "kyo_server_out.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("kyo")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"[kyo] starting on port {config.PORT}")
    db_connect(config.DB_PATH)
    restore_last_upload()
    yield
    db_close()
    logger.info("[kyo] shutdown")


app = FastAPI(
    title="KYO2",
    description="Copiloto de pricing FX — Mesa Corporativa",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs",
)

app.add_middleware(GZipMiddleware, minimum_size=config.GZIP_MIN_SIZE)

# Registrar routers (ANTES del mount estático para que /api/* no sea interceptado)
app.include_router(data.router)
app.include_router(market.router)
app.include_router(marketpulse.router)
app.include_router(featured.router)
app.include_router(quotes.router)
app.include_router(pricing.router)
app.include_router(ai.router)

@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "data_status":  app_state.data_status.value,
        "model_status": app_state.model_status.value,
        "filename":     app_state.filename,
    }

# Frontend estático montado en raíz — actúa como fallback tras las rutas de API
if config.WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=str(config.WEB_DIR), html=True), name="web")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=config.PORT, reload=False)
