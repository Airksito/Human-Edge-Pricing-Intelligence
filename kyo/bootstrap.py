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

from kyo import settings as config
from kyo.shared.infrastructure.database import connect as db_connect, close as db_close
from kyo.operations.application.orchestrator import restore_last_upload
from kyo.shared.application.state import app_state
from kyo.ai.infrastructure.local_provider import configure_environment, schedule_bootstrap_if_enabled

# Importar routers
from kyo.ai.presentation import api as ai_api
from kyo.forecasting.presentation import api as forecasting_api
from kyo.market.presentation import market_api, marketpulse_api
from kyo.operations.presentation import api as operations_api
from kyo.pricing.presentation import api as pricing_api
from kyo.quotes.presentation import api as quotes_api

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
    logger.info("[kyo] starting")
    db_connect(config.DB_PATH)
    configure_environment()
    if schedule_bootstrap_if_enabled():
        logger.info("[kyo] local AI bootstrap scheduled")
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


@app.middleware("http")
async def disable_frontend_cache(request, call_next):
    """La UI se transpila en el navegador; nunca servir JSX/HTML obsoleto."""
    response = await call_next(request)
    path = request.url.path.lower()
    if path == "/" or path.endswith((".html", ".jsx", ".js", ".css")):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response

# Registrar routers (ANTES del mount estático para que /api/* no sea interceptado)
app.include_router(operations_api.router)
app.include_router(market_api.router)
app.include_router(marketpulse_api.router)
app.include_router(forecasting_api.router)
app.include_router(quotes_api.router)
app.include_router(pricing_api.router)
app.include_router(ai_api.router)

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

