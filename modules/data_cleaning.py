"""Cleaning steps. Pure pandas: every function returns a NEW table and a log of what changed.
The original DataFrame is never modified (the raw table stays as uploaded)."""
from __future__ import annotations

import pandas as pd

from modules.data_profiling import _normalize, _text_columns


def find_variant_groups(df: pd.DataFrame) -> list[dict]:
    """Groups of values that differ only by case or spaces, e.g. 'Antalya' and 'Antalya '.
    Each group: {'column': name, 'variants': [(value, row_count), ...]} most frequent first."""
    groups = []
    for col in _text_columns(df):
        counts = df[col].dropna().astype(str).value_counts()
        by_key: dict[str, list[tuple[str, int]]] = {}
        for value, n in counts.items():
            by_key.setdefault(_normalize(value), []).append((value, int(n)))
        for items in by_key.values():
            if len(items) > 1:
                groups.append({"column": col, "variants": sorted(items, key=lambda x: -x[1])})
    return groups


def find_trim_only(df: pd.DataFrame, groups: list[dict]) -> list[tuple[str, str, str, int]]:
    """Values with extra spaces that are NOT part of a variant group (no clean twin to merge with).
    Returns (column, old, new, row_count)."""
    in_group = {(g["column"], v) for g in groups for v, _ in g["variants"]}
    found = []
    for col in _text_columns(df):
        for value, n in df[col].dropna().astype(str).value_counts().items():
            collapsed = " ".join(value.split())
            if collapsed != value and (col, value) not in in_group:
                found.append((col, value, collapsed, int(n)))
    return found


def apply_fixes(df: pd.DataFrame, fixes: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """fixes: [{'column', 'old', 'new'}]. Exact-match replacement.
    Returns (cleaned_copy, log) where log has column_name, old_value, new_value, rows_affected."""
    cleaned = df.copy()
    log = []
    for fx in fixes:
        col, old, new = fx["column"], fx["old"], fx["new"]
        if old == new:
            continue
        mask = cleaned[col] == old          # NaN compares False, so blanks are never touched
        n = int(mask.sum())
        if n:
            cleaned.loc[mask, col] = new
            log.append({"column_name": col, "old_value": old, "new_value": new, "rows_affected": n})
    return cleaned, pd.DataFrame(log, columns=["column_name", "old_value", "new_value", "rows_affected"])
