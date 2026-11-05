"""Descriptive profiling of a DataFrame. Pure pandas: no Streamlit, no DuckDB.

Design note: profiling runs in pandas on a table pulled from DuckDB. That is
simple and fine up to a few hundred thousand rows. If you later need to profile
millions of rows, the same metrics can be computed in SQL (DuckDB has SUMMARIZE).
"""
from __future__ import annotations

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

IQR_MULTIPLIER = 1.5  # Tukey's rule: outside [Q1 - 1.5*IQR, Q3 + 1.5*IQR]


def table_summary(df: pd.DataFrame) -> dict:
    cells = df.size
    missing = int(df.isna().sum().sum())
    return {
        "rows": len(df),
        "columns": df.shape[1],
        "missing_cells": missing,
        "missing_pct": round(100 * missing / cells, 2) if cells else 0.0,
        "duplicate_rows": count_duplicate_rows(df),
        "memory_mb": round(df.memory_usage(deep=True).sum() / 1024**2, 2),
    }


def profile_columns(df: pd.DataFrame) -> pd.DataFrame:
    """One row per column: type, missing values, cardinality, sample values."""
    n = len(df)
    rows = []
    for col in df.columns:
        s = df[col]
        missing = int(s.isna().sum())
        unique = int(s.nunique(dropna=True))
        rows.append({
            "column": col,
            "dtype": str(s.dtype),
            "non_null": n - missing,
            "missing": missing,
            "missing_pct": round(100 * missing / n, 2) if n else 0.0,
            "unique": unique,
            "unique_pct": round(100 * unique / n, 2) if n else 0.0,
            "sample": ", ".join(map(str, s.dropna().unique()[:3])),
        })
    return pd.DataFrame(rows)


def count_duplicate_rows(df: pd.DataFrame) -> int:
    """Rows identical to an earlier row (the first occurrence is not counted)."""
    return int(df.duplicated().sum())


def find_duplicate_rows(df: pd.DataFrame, limit: int = 200) -> pd.DataFrame:
    """All rows that belong to a duplicate group, grouped together for inspection."""
    dup = df[df.duplicated(keep=False)]
    if dup.empty:
        return dup
    return dup.sort_values(list(df.columns), kind="stable").head(limit)


def numeric_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if is_numeric_dtype(df[c]) and not is_bool_dtype(df[c])]


def numeric_stats(df: pd.DataFrame) -> pd.DataFrame:
    cols = numeric_columns(df)
    if not cols:
        return pd.DataFrame()
    return df[cols].describe().T.round(3)


def outlier_summary(df: pd.DataFrame, k: float = IQR_MULTIPLIER) -> pd.DataFrame:
    """IQR-rule outliers per numeric column. These are *candidates* to review,
    not errors: a large order is an outlier but may be perfectly valid."""
    rows = []
    for col in numeric_columns(df):
        s = df[col].dropna()
        if len(s) < 4:
            continue
        q1, q3 = s.quantile(0.25), s.quantile(0.75)
        iqr = q3 - q1
        lower, upper = q1 - k * iqr, q3 + k * iqr
        count = int(((s < lower) | (s > upper)).sum())
        rows.append({
            "column": col, "q1": q1, "q3": q3, "lower_fence": lower, "upper_fence": upper,
            "outliers": count, "outlier_pct": round(100 * count / len(s), 2),
        })
    return pd.DataFrame(rows)
