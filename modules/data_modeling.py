"""Data modeling helpers: key candidates (relationships come next, see docs/BACKLOG.md BL-034).

Nothing here changes data. Every result is a suggestion for a person to confirm.
"""
import re

import pandas as pd
from pandas.api.types import is_bool_dtype, is_float_dtype, is_integer_dtype, is_object_dtype, is_string_dtype

from modules.data_profiling import normalize_text

KEY = "Key candidate"
POSSIBLE = "Possible key"
REPORT_COLUMNS = ["column", "verdict", "rows", "distinct", "reason"]

# Words that make a column name look like an identifier. Two-letter words must match a whole word, so 'notes'
# is not 'no'; longer words may carry a short suffix ('kodu', 'numarası', 'codes').
SHORT_ID_WORDS = ("id", "no", "nr")
LONG_ID_WORDS = ("key", "kod", "code", "number", "numara")


def looks_like_id(column: str) -> bool:
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(column))           # "OrderID" -> "Order ID"
    tokens = [t for t in re.split(r"[^a-z0-9]+", normalize_text(name)) if t]
    return any(t in SHORT_ID_WORDS for t in tokens) or any(
        t.startswith(w) and len(t) - len(w) <= 3 for t in tokens for w in LONG_ID_WORDS)


def _can_be_a_key(s: pd.Series) -> bool:
    """Whole numbers or text. Decimals, dates and TRUE/FALSE are unique only by accident."""
    if is_bool_dtype(s):
        return False
    if is_integer_dtype(s) or is_object_dtype(s) or is_string_dtype(s):
        return True
    return is_float_dtype(s) and bool((s.dropna() % 1 == 0).all())


def key_candidates(df: pd.DataFrame) -> pd.DataFrame:
    """Columns that could identify each row: no blanks and no repeats. Likely keys (ID-like name) come first."""
    found = []
    if len(df) >= 2:
        for col in df.columns:
            s = df[col]
            if s.isna().any() or not _can_be_a_key(s) or s.nunique() != len(s):
                continue
            if looks_like_id(col):
                found.append((0, col, KEY, "No blanks, no repeats, and the name looks like an ID."))
            else:
                found.append((1, col, POSSIBLE, "No blanks and no repeats, but the name does not look like an ID: "
                                                "it may be unique only by chance in this data."))
    found.sort(key=lambda f: f[0])                                        # stable: keeps column order inside
    return pd.DataFrame([{"column": c, "verdict": v, "rows": len(df), "distinct": len(df), "reason": r}
                         for _, c, v, r in found], columns=REPORT_COLUMNS)
