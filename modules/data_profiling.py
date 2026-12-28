"""Descriptive profiling of a DataFrame. Pure pandas: no Streamlit, no DuckDB.

Design note: profiling runs in pandas on a table pulled from DuckDB. That is
simple and fine up to a few hundred thousand rows. If you later need to profile
millions of rows, the same metrics can be computed in SQL (DuckDB has SUMMARIZE).
"""
from __future__ import annotations

import difflib
import re
import unicodedata

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype, is_object_dtype, is_string_dtype

import config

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


# ---- text consistency ----
def normalize_text(text: str) -> str:
    """Grouping key for text: trim, collapse inner spaces, ignore case AND accents.
    Turkish I/İ/ı all map to 'i' and ş, ğ, ç, ö, ü lose their marks, so 'Eskişehir' and 'Eskisehir',
    or 'ISTANBUL', 'İstanbul' and 'istanbul', land in the same group. Groups are only SUGGESTIONS:
    a person decides which spelling to keep."""
    text = " ".join(text.split())  # split() also handles non-breaking spaces
    text = text.replace("İ", "i").replace("I", "i").replace("ı", "i").lower()
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


def text_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if is_object_dtype(df[c]) or is_string_dtype(df[c])]


def variant_groups(df: pd.DataFrame) -> list[dict]:
    """Groups of values that differ only by case, spaces or accents ('Antalya ' vs 'Antalya').
    Each group: {'column': name, 'variants': [(value, row_count), ...]} most frequent first."""
    groups = []
    for col in text_columns(df):
        by_key: dict[str, list[tuple[str, int]]] = {}
        for value, n in df[col].dropna().astype(str).value_counts().items():
            by_key.setdefault(normalize_text(value), []).append((value, int(n)))
        for items in by_key.values():
            if len(items) > 1:
                groups.append({"column": col, "variants": sorted(items, key=lambda x: -x[1])})
    return groups


def _not_a_typo_pair(a: str, b: str, target_is_allowed: bool) -> bool:
    """Look-alikes that are usually different real values: they differ only in digits (2026-Q1 / 2026-Q2,
    Şube 10 / Şube 11) or one is the other plus an ending (Kadıköy / Kadıköyü, Mağaza / Mağazalar). An ending is
    accepted as a typo when the target is in the allowed list: 'İstanbu' is then a cut-off 'İstanbul'."""
    if re.sub(r"\d", "", a) == re.sub(r"\d", "", b):
        return True
    return not target_is_allowed and (a.startswith(b) or b.startswith(a))


def typo_suggestions(df: pd.DataFrame, rules: dict | None = None) -> list[dict]:
    """Spellings that are probably typos of another value in the same column ('Yazılm' -> 'Yazılım').
    Values are first grouped by normalize_text, so 'Yazılım', 'yazılım' and 'YAZILIM' count as one value and
    case/space/accent differences are left to variant_groups. Only SUGGESTIONS: nothing changes until a person
    approves them.

    Direction: a value in the column's 'allowed values' rule is always the target; without a rule the more common
    value is. A chain (Muhsbe -> Muhasbe -> Muhasebe) points straight to the end. Each item: {'column', 'value',
    'spellings', 'rows', 'suggestion', 'suggestion_rows', 'similarity', 'why'}."""
    rules = rules or {}
    out = []
    for col in text_columns(df):
        counts = df[col].dropna().astype(str).value_counts()
        counts = counts[counts.index.str.strip() != ""]
        if not 1 < len(counts) <= config.TYPO_MAX_DISTINCT or counts.index.str.len().to_series().mean() > config.TYPO_MAX_LENGTH:
            continue
        rule = rules.get(col, {})
        allowed = set(rule.get("values", [])) if rule.get("type") == "allowed" else set()
        groups: dict[str, dict] = {}            # normalized key -> its spellings, total rows, display spelling
        for value, n in counts.items():         # most common spelling first, so it becomes the display one
            g = groups.setdefault(normalize_text(value), {"spellings": [], "rows": 0, "show": value})
            g["spellings"].append(value)
            g["rows"] += int(n)
            if value in allowed:
                g["show"] = value
        is_allowed = {k: any(v in allowed for v in g["spellings"]) for k, g in groups.items()}

        best: dict[str, tuple[str, float]] = {}
        for key, g in groups.items():
            if len(key) < config.TYPO_MIN_LENGTH or is_allowed[key]:
                continue
            for other, h in groups.items():
                if other == key or (allowed and not is_allowed[other]) or (not allowed and h["rows"] <= g["rows"]):
                    continue
                if _not_a_typo_pair(key, other, is_allowed[other]):
                    continue
                ratio = difflib.SequenceMatcher(None, key, other).ratio()
                if ratio >= config.TYPO_MIN_SIMILARITY and (key not in best or
                                                            (ratio, h["rows"]) > (best[key][1], groups[best[key][0]]["rows"])):
                    best[key] = (other, ratio)
        for key, (target, ratio) in best.items():
            while target in best:               # follow a chain to its end; counts only grow, so it ends
                target = best[target][0]
            g, h = groups[key], groups[target]
            ratio = difflib.SequenceMatcher(None, key, target).ratio()      # against the final target
            out.append({"column": col, "value": g["show"], "spellings": g["spellings"], "rows": g["rows"],
                        "suggestion": h["show"], "suggestion_rows": h["rows"], "similarity": round(ratio, 2),
                        "why": "in your allowed list" if allowed else "more common spelling"})
    return out


def find_text_variants(df: pd.DataFrame, groups: list[dict] | None = None) -> pd.DataFrame:
    """variant_groups as a table for display. SQL's GROUP BY sees separate categories;
    Power BI merges case and trailing-space differences but not accents (I / İ).
    Pass the groups if they are already known: finding them is slow on big tables."""
    rows = [{"column": g["column"],
             "variants (value: count)": ", ".join(f"{v!r}: {n}" for v, n in g["variants"]),  # repr shows spaces
             "rows_to_fix": sum(n for _, n in g["variants"][1:])}
            for g in (variant_groups(df) if groups is None else groups)]
    return pd.DataFrame(rows, columns=["column", "variants (value: count)", "rows_to_fix"])


def find_extra_spaces(df: pd.DataFrame) -> pd.DataFrame:
    """Text values with leading, trailing or doubled spaces."""
    rows = []
    for col in text_columns(df):
        s = df[col].dropna().astype(str)
        bad = s[s != s.map(lambda v: " ".join(v.split()))]
        if len(bad):
            rows.append({"column": col, "values_with_extra_spaces": len(bad),
                         "examples": ", ".join(repr(v) for v in bad.unique()[:3])})
    return pd.DataFrame(rows, columns=["column", "values_with_extra_spaces", "examples"])
