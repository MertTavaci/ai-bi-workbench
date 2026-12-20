"""Data modeling helpers: key candidates and relationships between tables.

Nothing here changes data. Every result is a suggestion for a person to confirm.
"""
import re

import pandas as pd
from pandas.api.types import is_bool_dtype, is_float_dtype, is_integer_dtype, is_object_dtype, is_string_dtype

import config
from modules.data_profiling import normalize_text

KEY = "Key candidate"
POSSIBLE = "Possible key"
NOT_IN_POWER_BI = "Not unique in Power BI"
REPORT_COLUMNS = ["column", "verdict", "rows", "distinct", "reason"]

# Words that make a column name look like an identifier. Two-letter words must match a whole word, so 'notes'
# is not 'no'; longer words may carry a short suffix ('kodu', 'numarası', 'codes').
SHORT_ID_WORDS = ("id", "no", "nr")
LONG_ID_WORDS = ("key", "kod", "code", "number", "numara")


def _tokens(column: str) -> list[str]:
    name = str(column).strip()
    if re.fullmatch(r"[A-Z]{2,}ID", name) and name not in ("VALID", "PAID", "VOID"):
        name = name[:-2] + " ID"                                       # "ORDERID" -> "ORDER ID"
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)                  # "OrderID" -> "Order ID"
    return [t for t in re.split(r"[^a-z0-9]+", normalize_text(name)) if t]


def _is_id_word(token: str) -> bool:
    return token in SHORT_ID_WORDS or any(token.startswith(w) and len(token) - len(w) <= 3 for w in LONG_ID_WORDS)


def looks_like_id(column: str) -> bool:
    tokens = _tokens(column)
    return any(_is_id_word(t) for t in tokens)


def _can_be_a_key(s: pd.Series) -> bool:
    """Whole numbers or text. Decimals, dates and TRUE/FALSE are unique only by accident."""
    if is_bool_dtype(s):
        return False
    if is_integer_dtype(s) or is_object_dtype(s) or is_string_dtype(s):
        return True
    return is_float_dtype(s) and bool((s.dropna() % 1 == 0).all())


def _distinct_as_power_bi_sees_it(s: pd.Series) -> int:
    """Power BI matches text in relationships ignoring case (and, very likely, leading/trailing spaces), but it does
    tell accents apart, so 'A ' and 'a' are one value there while 'Şile' and 'Sile' are two."""
    if is_integer_dtype(s) or is_float_dtype(s):
        return s.nunique()
    return s.astype(str).str.strip().str.casefold().nunique()


def key_candidates(df: pd.DataFrame) -> pd.DataFrame:
    """Columns that could identify each row: no blanks and no repeats. Likely keys (ID-like name) come first;
    text that is unique only because of case or spaces is listed last, so the person sees why it is not a key."""
    found = []
    if len(df) >= 2:
        for col in df.columns:
            s = df[col]
            if s.isna().any() or not _can_be_a_key(s) or s.nunique() != len(s):
                continue
            distinct = _distinct_as_power_bi_sees_it(s)
            if distinct != len(s):
                found.append((2, col, NOT_IN_POWER_BI, distinct,
                              "Unique as typed, but some values differ only by case or spaces ('a' and 'A '), and "
                              "Power BI counts those as the same value. Fix the spellings first (Data Explorer, "
                              "Text check)."))
            elif looks_like_id(col):
                found.append((0, col, KEY, distinct, "No blanks, no repeats, and the name looks like an ID."))
            else:
                found.append((1, col, POSSIBLE, distinct,
                              "No blanks and no repeats, but the name does not look like an ID: "
                              "it may be unique only by chance in this data."))
    found.sort(key=lambda f: f[0])                                        # stable: keeps column order inside
    return pd.DataFrame([{"column": c, "verdict": v, "rows": len(df), "distinct": d, "reason": r}
                         for _, c, v, d, r in found], columns=REPORT_COLUMNS)


# ---------- relationships ----------
REL_COLUMNS = ["from_table", "from_column", "to_table", "to_column", "cardinality", "matched_pct", "orphan_rows",
               "orphan_examples", "reason"]


def _stem(table: str) -> str:
    """'customers' -> 'customer', 'musteriler' -> 'musteri': the thing one row of the table is."""
    word = "".join(_tokens(table))
    for suffix in ("lar", "ler", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def _names_match(from_col: str, to_table: str, to_col: str) -> bool:
    """Values alone are not enough: small whole numbers (1, 2, 3) overlap by chance. The names must agree too:
    the same name ('customer_id' in both), or a generic key ('id', 'kod') whose table the other name points to
    ('customer_id' -> customers.id)."""
    f, t = _tokens(from_col), _tokens(to_col)
    if f and f == t:
        return True
    if t and all(_is_id_word(x) for x in t) and looks_like_id(from_col):
        stem = _stem(to_table)
        return any(not _is_id_word(x) and len(x) >= 3 and (x == stem or x.startswith(stem) or stem.startswith(x))
                   for x in f)
    return False


def _match_values(s: pd.Series) -> pd.Series | None:
    """Values the way a Power BI relationship compares them: whole numbers as numbers, text ignoring case and
    leading/trailing spaces. None when the column cannot hold keys."""
    s = s.dropna()
    if is_bool_dtype(s):
        return None
    if is_integer_dtype(s) or (is_float_dtype(s) and bool((s % 1 == 0).all())):
        return s.astype("int64")
    if is_object_dtype(s) or is_string_dtype(s):
        return s.astype(str).str.strip().str.casefold()
    return None


def find_relationships(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Suggested many-to-one links: a column of one table whose values are found in a key of another table.
    Orphans are rows whose value is missing from the key table (like #N/A from XLOOKUP)."""
    found, seen = [], set()
    for to_table, to_df in tables.items():
        keys = key_candidates(to_df)
        for to_col in keys[keys["verdict"].isin([KEY, POSSIBLE])]["column"]:
            to_values = _match_values(to_df[to_col])
            if to_values is None:
                continue
            key_set = set(to_values)
            for from_table, from_df in tables.items():
                if from_table == to_table:
                    continue
                for from_col in from_df.columns:
                    pair = frozenset({(from_table, from_col), (to_table, to_col)})
                    if pair in seen or not _names_match(from_col, to_table, to_col):
                        continue
                    values = _match_values(from_df[from_col])
                    if values is None or values.empty or (values.dtype == "int64") != (to_values.dtype == "int64"):
                        continue
                    distinct = set(values)
                    matched = len(distinct & key_set) / len(distinct)
                    if matched < config.RELATIONSHIP_MIN_MATCH:
                        continue
                    seen.add(pair)
                    orphans = values[~values.isin(key_set)]
                    examples = sorted(set(from_df[from_col].dropna()[~values.isin(key_set)].astype(str)))[:3]
                    found.append({
                        "from_table": from_table, "from_column": from_col, "to_table": to_table, "to_column": to_col,
                        "cardinality": "one-to-one" if values.nunique() == len(values) else "many-to-one",
                        "matched_pct": round(matched * 100, 1), "orphan_rows": len(orphans),
                        "orphan_examples": ", ".join(examples),
                        "reason": f"The names match and {matched:.0%} of the distinct {from_col} values are found in "
                                  f"{to_table}.{to_col}."})
    return pd.DataFrame(found, columns=REL_COLUMNS)
