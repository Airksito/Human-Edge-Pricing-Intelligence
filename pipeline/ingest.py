"""pipeline/ingest.py — Excel/CSV → DataFrame crudo. Sin limpiar."""

from __future__ import annotations
import io
import logging
from dataclasses import dataclass, field

import pandas as pd

logger = logging.getLogger("kyo.ingest")


@dataclass
class IngestResult:
    df: pd.DataFrame
    filename: str
    warnings: list[str] = field(default_factory=list)
    row_count: int = 0


def load(file_bytes: bytes, filename: str) -> IngestResult:
    name = filename.lower()
    warnings: list[str] = []
    if name.endswith(".csv"):
        df = _load_csv(file_bytes, warnings)
    else:
        df = _load_excel(file_bytes, warnings)
    return IngestResult(df=df, filename=filename, warnings=warnings, row_count=len(df))


def _load_excel(file_bytes: bytes, warnings: list[str]) -> pd.DataFrame:
    buf = io.BytesIO(file_bytes)
    for engine in ("calamine", "openpyxl", None):
        try:
            kw = {"engine": engine} if engine else {}
            df = pd.read_excel(buf, **kw)
            # Eliminar columnas duplicadas (mantener primera aparición)
            if df.columns.duplicated().any():
                n_dup = int(df.columns.duplicated().sum())
                warnings.append(f"{n_dup} columnas duplicadas eliminadas")
                df = df.loc[:, ~df.columns.duplicated(keep="first")]
            return df
        except Exception as exc:
            buf.seek(0)
            if engine is None:
                raise RuntimeError(f"Cannot read Excel: {exc}") from exc
            logger.debug(f"engine {engine} failed: {exc}")
    raise RuntimeError("All Excel engines failed")


def _load_csv(file_bytes: bytes, warnings: list[str]) -> pd.DataFrame:
    for sep in (",", ";", "\t", "|"):
        for enc in ("utf-8-sig", "latin-1", "cp1252"):
            try:
                df = pd.read_csv(
                    io.BytesIO(file_bytes), sep=sep, encoding=enc,
                    decimal="," if sep == ";" else ".",
                    thousands="." if sep == ";" else ",",
                )
                if len(df.columns) >= 3:
                    return df
            except Exception:
                continue
    raise RuntimeError("Cannot parse CSV — try saving as .xlsx instead")
