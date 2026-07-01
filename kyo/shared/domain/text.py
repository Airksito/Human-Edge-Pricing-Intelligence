"""Shared helper utilities for Human Edge."""

import unicodedata

import numpy as np
import pandas as pd


def strip_accents(text: str) -> str:
    """Remove accents/diacritics from a string."""
    if text is None:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(text))
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def clamp(value, low, high):
    """Clamp a value between low and high."""
    return max(low, min(high, value))


def coerce_numeric(series: pd.Series) -> pd.Series:
    """Coerce a pandas Series to numeric, cleaning thousands separators."""
    if series.dtype == object or pd.api.types.is_string_dtype(series):
        series = series.astype(str).map(_normalize_numeric_text).str.strip()
        series = series.replace({"": np.nan, "nan": np.nan, "None": np.nan})
    return pd.to_numeric(series, errors="coerce")


def _normalize_numeric_text(value) -> str:
    """Normalize US and LATAM formatted numeric strings before parsing."""
    text = str(value).strip()
    if not text or text in {"nan", "None"}:
        return text

    text = text.replace(" ", "")
    has_comma = "," in text
    has_dot = "." in text

    if has_comma and has_dot:
        # Last separator is usually the decimal mark.
        if text.rfind(",") > text.rfind("."):
            return text.replace(".", "").replace(",", ".")
        return text.replace(",", "")

    if has_comma:
        # Multiple commas means thousands separators in US style.
        if text.count(",") > 1:
            return text.replace(",", "")
        left, right = text.split(",", 1)
        # Treat a single comma followed by 1-2 digits as decimal comma.
        if right.isdigit() and 1 <= len(right) <= 2:
            return left + "." + right
        return text.replace(",", "")

    if has_dot and text.count(".") > 1:
        # LATAM thousands without decimals: 1.000.000
        return text.replace(".", "")

    return text

