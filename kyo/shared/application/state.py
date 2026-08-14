"""state.py — Estado global tipado. Reemplaza los 3 dicts de web_server.py."""

from __future__ import annotations
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Any
import pandas as pd


class DataStatus(str, Enum):
    IDLE       = "idle"
    PROCESSING = "processing"
    READY      = "ready"
    ERROR      = "error"


class ModelStatus(str, Enum):
    UNTRAINED = "untrained"
    TRAINING  = "training"
    READY     = "ready"
    FAILED    = "failed"


@dataclass
class AppState:
    data_status:  DataStatus  = DataStatus.IDLE
    model_status: ModelStatus = ModelStatus.UNTRAINED
    filename:     str | None  = None
    error:        str | None  = None

    # Pipeline results (fase rápida)
    clean:           Any | None = None   # pd.DataFrame
    # Universo completo del detalle, sin el filtro comercial de canales. El
    # cotizador sigue consumiendo ``clean``; Reporte FX consume este snapshot
    # para no perder ROF de canales electrónicos, agencias u otros.
    report_clean:    Any | None = None   # pd.DataFrame
    tx_features:     Any | None = None   # pd.DataFrame
    client_features: Any | None = None   # pd.DataFrame
    profiles:        Any | None = None   # pd.DataFrame (con scores)
    payload:         dict | None = None  # JSON del frontend

    # ML / featured (fase background)
    model:         Any | None = None
    model_results: dict | None = None
    featured_model: Any | None = None
    featured_cache: dict | None = None
    acceptance_state: dict | None = None
    benchmark_index: dict | None = None

    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    # --- Propiedades de conveniencia ---
    @property
    def is_ready(self) -> bool:
        return self.data_status == DataStatus.READY

    def reset(self) -> None:
        with self._lock:
            self.data_status  = DataStatus.IDLE
            self.model_status = ModelStatus.UNTRAINED
            self.filename = self.error = None
            self.clean = self.report_clean = None
            self.tx_features = self.client_features = None
            self.profiles = self.payload = None
            self.model = self.model_results = None
            self.featured_model = self.featured_cache = None
            self.acceptance_state = None
            self.benchmark_index = None

    def to_status_dict(self) -> dict:
        meta = {}
        if isinstance(self.payload, dict):
            meta = self.payload.get("meta") or {}
        return {
            "status":       self.data_status.value,
            "model_status": self.model_status.value,
            "filename":     self.filename,
            "error":        self.error,
            "meta":         meta,
        }


app_state = AppState()
