"""pipeline/orchestrator.py — Dos fases del upload."""

from __future__ import annotations
import json
import logging
import threading
import time

import config
from pipeline import ingest, clean, features, profile, payload
from state import app_state, DataStatus, ModelStatus

logger = logging.getLogger("kyo.pipeline")


def run_upload(file_bytes: bytes, filename: str) -> None:
    """Entry point desde api/data.py. Lanza ambas fases."""
    try:
        result = _fast_phase(file_bytes, filename)
        _persist_upload(file_bytes, filename)
        t = threading.Thread(target=_background_phase, args=(result,), daemon=True)
        t.start()
    except Exception as exc:
        logger.exception("[pipeline] fast phase FAILED")
        app_state.data_status = DataStatus.ERROR
        app_state.error = str(exc)
        raise


def restore_last_upload() -> None:
    """Llamado en startup; no bloquea (corre en hilo daemon)."""
    if not config.LAST_UPLOAD_BIN.exists():
        return

    def _restore():
        try:
            meta_file = config.LAST_UPLOAD_META
            filename = "last_upload.xlsx"
            if meta_file.exists():
                filename = json.loads(meta_file.read_text()).get("filename", filename)
            run_upload(config.LAST_UPLOAD_BIN.read_bytes(), filename)
            logger.info(f"[pipeline] restored: {filename}")
        except Exception:
            logger.exception("[pipeline] restore failed")

    threading.Thread(target=_restore, daemon=True).start()


# ------------------------------------------------------------------

def _fast_phase(file_bytes: bytes, filename: str) -> dict:
    app_state.data_status = DataStatus.PROCESSING
    app_state.filename    = filename
    t0 = time.perf_counter()

    t1 = time.perf_counter()
    ig = ingest.load(file_bytes, filename)
    logger.info(f"[pipeline] ingest {time.perf_counter()-t1:.2f}s rows={ig.row_count}")

    t1 = time.perf_counter()
    cl = clean.normalize(ig)
    logger.info(f"[pipeline] clean  {time.perf_counter()-t1:.2f}s rows={cl.row_count}")

    t1 = time.perf_counter()
    tx, clf = features.build(cl)
    logger.info(f"[pipeline] features {time.perf_counter()-t1:.2f}s")

    t1 = time.perf_counter()
    prof = profile.score(clf)
    logger.info(f"[pipeline] profile {time.perf_counter()-t1:.2f}s")

    placeholder_model = {
        "trained": False, "model": None, "model_type": "—",
        "message": "Entrenando...", "portfolio_median_spread": float(cl.df["spread"].median()) if "spread" in cl.df else 0.0,
        "client_median_lookup": {}, "features_used": [], "diagnostics": {},
    }

    t1 = time.perf_counter()
    pl = payload.build(filename, cl, tx, prof, placeholder_model)
    logger.info(f"[pipeline] payload {time.perf_counter()-t1:.2f}s")

    with app_state._lock:
        app_state.clean           = cl.df
        app_state.tx_features     = tx
        app_state.client_features = clf
        app_state.profiles        = prof
        app_state.payload         = pl
        app_state.data_status     = DataStatus.READY

    logger.info(f"[pipeline] fast phase DONE {time.perf_counter()-t0:.2f}s")
    return {"clean": cl, "tx": tx, "clf": clf, "prof": prof, "pl": pl}


def _background_phase(result: dict) -> None:
    cl, tx, clf, prof = result["clean"], result["tx"], result["clf"], result["prof"]

    # ML
    try:
        app_state.model_status = ModelStatus.TRAINING
        from services.ml import train_spread_benchmark_model
        mr = train_spread_benchmark_model(tx, prof)
        app_state.model         = mr.get("model")
        app_state.model_results = mr
        app_state.model_status  = ModelStatus.READY
        # Actualizar payload con modelo real
        app_state.payload = payload.build(app_state.filename, cl, tx, prof, mr)
        logger.info(f"[pipeline] ML trained R²={mr.get('r2')}")
    except Exception:
        logger.exception("[pipeline] ML training failed")
        app_state.model_status = ModelStatus.FAILED

    # SQLite quotes
    try:
        from db.quotes import upsert_from_df
        from db.connection import get_conn
        upsert_from_df(get_conn(), cl.df)
        logger.info("[pipeline] quotes upserted")
    except Exception:
        logger.exception("[pipeline] quote upsert failed")

    # Featured
    try:
        from src.featured import build_featured_predictions, load_or_train_featured_model
        fm = load_or_train_featured_model(cl.df, tx)
        app_state.featured_model = fm
        app_state.featured_cache = build_featured_predictions(cl.df, fm)
        logger.info("[pipeline] featured done")
    except Exception:
        logger.exception("[pipeline] featured failed")

    # MarketPulse (solo si no hay cache)
    if not app_state.marketpulse_cache:
        try:
            from src.marketpulse import build_marketpulse
            mp = build_marketpulse(app_state.payload.get("clients", []))
            app_state.marketpulse_cache = mp
            logger.info("[pipeline] marketpulse generated")
        except Exception:
            logger.exception("[pipeline] marketpulse failed")

    # TradeSense (solo si no hay cache)
    if not app_state.tradesense_cache:
        try:
            from src.tradesense import build_tradesense
            ts = build_tradesense(
                app_state.payload.get("clients", []),
                operations=[], quotes=app_state.payload.get("allQuotes", []),
            )
            app_state.tradesense_cache = ts
            logger.info("[pipeline] tradesense generated")
        except Exception:
            logger.exception("[pipeline] tradesense failed")


def _persist_upload(file_bytes: bytes, filename: str) -> None:
    try:
        config.LAST_UPLOAD_BIN.parent.mkdir(parents=True, exist_ok=True)
        config.LAST_UPLOAD_BIN.write_bytes(file_bytes)
        config.LAST_UPLOAD_META.write_text(json.dumps({"filename": filename}), encoding="utf-8")
    except Exception:
        logger.warning("Could not persist upload to disk", exc_info=True)
