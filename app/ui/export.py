"""Spreadsheet export helpers for untrusted LMS text values."""

import pandas as pd

_FORMULA_PREFIXES = ("=", "+", "-", "@")


def escape_spreadsheet_cell(value):
    """Neutralize formula-leading text without changing typed numeric values."""
    if not isinstance(value, str):
        return value
    stripped = value.lstrip(" \t\r\n")
    if value.startswith(("\t", "\r")) or stripped.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def safe_export_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with spreadsheet-formula-leading text cells escaped."""
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("Spreadsheet exports require a pandas DataFrame.")
    result = frame.copy(deep=True)
    for column in result.columns:
        result[column] = result[column].map(escape_spreadsheet_cell)
    return result
