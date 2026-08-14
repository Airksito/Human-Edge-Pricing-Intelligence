"""pipeline/orchestrator.py — Dos fases del upload."""

from __future__ import annotations
import json
import logging
import threading
import time

import pandas as pd

from kyo import settings as config
from kyo.operations.application import ingest, clean, features, profile, payload
from kyo.shared.application.state import app_state, DataStatus, ModelStatus
from kyo.shared.domain.channel import channel_key, channel_matches_selection

logger = logging.getLogger("kyo.pipeline")


def _fx_commercial_scope(
    selected_df: pd.DataFrame,
    all_channels_df: pd.DataFrame,
    selected_channels: object = None,
) -> pd.DataFrame:
    """Universo del cliente/cotizador: lo seleccionado + Divisas OA.

    OA es la mesa operativa de las filas ``DIVISAS`` del detalle Empresa, así
    que se suma aunque el trader no lo haya seleccionado. Lo que el trader SÍ
    seleccionó se conserva completo: recortarlo a USD/PEN borraba del perfil
    —ROF, cotizaciones y actividad— cada divisa operada por Mesa, y dejaba sin
    historial a los clientes que solo operan divisas.
    """
    selected = selected_df.copy() if selected_df is not None else pd.DataFrame()
    full = all_channels_df.copy() if all_channels_df is not None else pd.DataFrame()
    if len(full) == 0 or "moneda" not in full.columns:
        return selected
    # Con OA ya dentro de la selección, `selected` es el universo completo y
    # volver a agregarlo duplicaría cada operación en divisas.
    if channel_matches_selection("OA", selected_channels):
        return selected
    full_pair = full["moneda"].fillna("USD/PEN").astype(str).str.strip().str.upper()
    oa = full["canal"].apply(channel_key).eq("OA") if "canal" in full.columns else pd.Series(False, index=full.index)
    divisas_oa = full[(full_pair != "USD/PEN") & oa]
    return pd.concat([selected, divisas_oa], ignore_index=True, sort=False)


def run_upload(
    file_bytes: bytes,
    filename: str,
    schema: str = "auto",
    selected_channels: object = None,
) -> None:
    """Entry point desde api/data.py. Lanza ambas fases."""
    try:
        result = _fast_phase(file_bytes, filename, schema, selected_channels)
        _persist_upload(file_bytes, filename, schema, selected_channels)
        t = threading.Thread(target=_background_phase, args=(result,), daemon=True)
        t.start()
    except Exception as exc:
        logger.exception("[pipeline] fast phase FAILED")
        with app_state._lock:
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
            schema = "auto"
            selected_channels = None
            if meta_file.exists():
                meta = json.loads(meta_file.read_text(encoding="utf-8-sig"))
                filename = meta.get("filename", filename)
                schema = meta.get("schema", schema)
                selected_channels = meta.get("selected_channels")
            run_upload(
                config.LAST_UPLOAD_BIN.read_bytes(), filename, schema,
                selected_channels=selected_channels,
            )
            logger.info(f"[pipeline] restored: {filename}")
        except Exception:
            logger.exception("[pipeline] restore failed")

    threading.Thread(target=_restore, daemon=True).start()


# ------------------------------------------------------------------

def _fast_phase(
    file_bytes: bytes,
    filename: str,
    schema: str = "auto",
    selected_channels: object = None,
) -> dict:
    with app_state._lock:
        app_state.data_status = DataStatus.PROCESSING
        app_state.filename    = filename
        app_state.error       = None
        # Las predicciones del libro anterior no valen para este: sus CU no
        # existen en el roster nuevo y Home los filtraba a todos, quedándose en
        # "Sin clientes con probabilidad para hoy". El modelo se reentrena en la
        # fase de fondo, así que tampoco se conserva.
        app_state.featured_cache = None
        app_state.featured_model = None
    t0 = time.perf_counter()

    t1 = time.perf_counter()
    ig = ingest.load(file_bytes, filename)
    logger.info(f"[pipeline] ingest {time.perf_counter()-t1:.2f}s rows={ig.row_count}")

    t1 = time.perf_counter()
    cl = clean.normalize(
        ig, schema_hint=schema, selected_channels=selected_channels
    )
    logger.info(f"[pipeline] clean  {time.perf_counter()-t1:.2f}s rows={cl.row_count}")

    # Reporte FX es un control comercial del libro completo. Su ROF mensual y
    # sus gráficos no deben heredar la selección de canales usada por el
    # cotizador/calibración. Normalizamos el mismo ingest (sin releer Excel) y
    # conservamos todas las operaciones válidas de todos los canales.
    t1 = time.perf_counter()
    report_cl = clean.normalize(
        ig, schema_hint=schema, selected_channels={"todos"}
    )
    logger.info(
        f"[pipeline] report clean {time.perf_counter()-t1:.2f}s "
        f"rows={report_cl.row_count} channels=all"
    )
    fx_commercial = _fx_commercial_scope(
        cl.df, report_cl.df, selected_channels=selected_channels
    )
    logger.info(
        f"[pipeline] client FX scope rows={len(fx_commercial)} "
        "canales=seleccionados+divisas OA"
    )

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
    pl = payload.build(
        filename, cl, tx, prof, placeholder_model,
        history_df=fx_commercial,
    )
    logger.info(f"[pipeline] payload {time.perf_counter()-t1:.2f}s")

    with app_state._lock:
        app_state.clean           = cl.df
        app_state.report_clean    = report_cl.df
        app_state.tx_features     = tx
        app_state.client_features = clf
        app_state.profiles        = prof
        app_state.payload         = pl
        app_state.data_status     = DataStatus.READY

    logger.info(f"[pipeline] fast phase DONE {time.perf_counter()-t0:.2f}s")
    return {
        "clean": cl, "report_clean": report_cl, "fx_commercial": fx_commercial,
        "tx": tx, "clf": clf,
        "prof": prof, "pl": pl,
    }


def _background_phase(result: dict) -> None:
    cl, report_cl, fx_commercial, tx, clf, prof = (
        result["clean"], result["report_clean"], result["fx_commercial"], result["tx"],
        result["clf"], result["prof"],
    )

    # Benchmark condicionado por ticket. Va ANTES del RandomForest: es barato
    # (groupby + OLS por cliente) y es lo que fija el precio, mientras que el
    # bosque quedó como diagnóstico. Entrenarlo primero haría esperar a la mesa
    # por un modelo que no interviene en la cotización.
    try:
        from kyo.pricing.application.benchmark import build_benchmark_index
        app_state.benchmark_index = build_benchmark_index(fx_commercial)
        logger.info(f"[pipeline] benchmark index clients={len(app_state.benchmark_index)}")
    except Exception:
        logger.exception("[pipeline] benchmark index failed")
        app_state.benchmark_index = {}

    # ML
    try:
        app_state.model_status = ModelStatus.TRAINING
        from kyo.pricing.application.model import train_spread_benchmark_model
        mr = train_spread_benchmark_model(tx, prof)
        app_state.model         = mr.get("model")
        app_state.model_results = mr
        app_state.model_status  = ModelStatus.READY
        # Actualizar payload con modelo real
        app_state.payload = payload.build(
            app_state.filename, cl, tx, prof, mr,
            history_df=fx_commercial,
        )
        logger.info(f"[pipeline] ML trained R²={mr.get('r2')}")
    except Exception:
        logger.exception("[pipeline] ML training failed")
        app_state.model_status = ModelStatus.FAILED

    # Benchmark condicionado por ticket. Debe construirse antes del refit de
    # aceptación, que lo consume para valorar cada quote a su propio volumen.
    try:
        from kyo.pricing.application.benchmark import build_benchmark_index
        app_state.benchmark_index = build_benchmark_index(fx_commercial)
        logger.info(f"[pipeline] benchmark index clients={len(app_state.benchmark_index)}")
    except Exception:
        logger.exception("[pipeline] benchmark index failed")
        app_state.benchmark_index = {}

    # Recalibrar el modelo de aceptación con el estado ya actualizado.
    _refit_acceptance()

    # NOTE: las operaciones ejecutadas del libro NO se vuelcan a la tabla `quotes`.
    # Esa tabla es solo para cotizaciones capturadas a mano / por IA. Volcar las 80k
    # filas en cada restore inflaba la BD a >1M registros duplicados (ticket nulo →
    # uuid nuevo por arranque). El feed de ejecutadas viaja por el payload (allQuotes)
    # y el detalle completo por /api/operations (paginado).

    # Featured
    try:
        from kyo.forecasting.application.service import train_featured_models, predict_featured, save_cached_featured
        fm = train_featured_models(cl.df)
        app_state.featured_model = fm
        cache = predict_featured(cl.df, fm)
        app_state.featured_cache = cache
        save_cached_featured(cache)
        logger.info("[pipeline] featured done")
    except Exception:
        logger.exception("[pipeline] featured failed")


def _refit_acceptance() -> None:
    """Refita el modelo de aceptación desde la tabla `quotes` y el estado actual.
    No bloquea ni lanza: cualquier fallo deja el estado previo intacto."""
    try:
        from kyo.shared.infrastructure.database import connection_scope
        from kyo.quotes.infrastructure import repository as qdb
        from kyo.pricing.application.acceptance import fit_acceptance_model

        with connection_scope() as conn:
            quotes = qdb.query(conn)
        mr = app_state.model_results or {}
        state = fit_acceptance_model(
            quotes,
            client_median_lookup=mr.get("client_median_lookup", {}),
            portfolio_median=mr.get("portfolio_median_spread", 20.0),
            benchmark_index=app_state.benchmark_index,
        )
        app_state.acceptance_state = state
        logger.info(f"[pipeline] acceptance refit mode={state.get('mode')} "
                    f"n={state.get('n_labeled')}")
    except Exception:
        logger.exception("[pipeline] acceptance refit failed")


def _persist_upload(
    file_bytes: bytes,
    filename: str,
    schema: str = "auto",
    selected_channels: object = None,
) -> None:
    try:
        config.LAST_UPLOAD_BIN.parent.mkdir(parents=True, exist_ok=True)
        config.LAST_UPLOAD_BIN.write_bytes(file_bytes)
        config.LAST_UPLOAD_META.write_text(json.dumps({
            "filename": filename,
            "schema": schema,
            "selected_channels": (
                sorted(selected_channels) if selected_channels is not None else None
            ),
        }), encoding="utf-8")
    except Exception:
        logger.warning("Could not persist upload to disk", exc_info=True)
