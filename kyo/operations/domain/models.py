"""Objetos del dominio de carga y normalización de operaciones."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd


@dataclass(slots=True)
class IngestResult:
    """Lote de operaciones leído desde una fuente externa."""

    df: pd.DataFrame
    filename: str
    warnings: list[str] = field(default_factory=list)
    row_count: int = 0


@dataclass(slots=True)
class CleanResult:
    """Lote de operaciones normalizado según el lenguaje ubicuo de Human Edge."""

    df: pd.DataFrame
    warnings: list[str] = field(default_factory=list)
    missing_columns: list[str] = field(default_factory=list)
    row_count: int = 0
    date_range: tuple[str, str] | None = None
    traders: list[str] = field(default_factory=list)
    carteras: list[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)
