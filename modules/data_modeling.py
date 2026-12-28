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

# Words that make a column name look like an identifier. Short words must match a whole word, so 'notes'
# is not 'no'; longer words may carry a short suffix ('kodu', 'numarası', 'codes').
SHORT_ID_WORDS = ("id", "no", "nr", "key", "keys")       # not "keyif"
LONG_ID_WORDS = ("kod", "code", "number", "numara")


def _tokens(column: str) -> list[str]:
    name = str(column).strip()
    if re.fullmatch(r"[A-Z]{2,}ID", name) and name not in ("VALID", "PAID", "VOID"):
        name = name[:-2] + " ID"                                       # "ORDERID" -> "ORDER ID"
    name = re.sub(r"(?<=[a-zçğıöşü])(?=[A-ZÇĞİÖŞÜ])", " ", name)                  # "OrderID" -> "Order ID"
    return [t for t in re.split(r"[^a-z0-9]+", normalize_text(name)) if t]


def _is_id_word(token: str) -> bool:
    return token in SHORT_ID_WORDS or any(token.startswith(w) and len(token) - len(w) <= 3 for w in LONG_ID_WORDS)


def looks_like_id(column: str) -> bool:
    tokens = _tokens(column)
    return any(_is_id_word(t) for t in tokens)


def name_ends_like_id(column: str) -> bool:
    """Stricter: the last word is the ID word ('order_id', 'Müşteri No'), so 'number_of_children' is not one."""
    tokens = _tokens(column)
    return bool(tokens) and _is_id_word(tokens[-1])


def _can_be_a_key(s: pd.Series) -> bool:
    """Whole numbers or text. Decimals, dates and TRUE/FALSE are unique only by accident."""
    if is_bool_dtype(s):
        return False
    if is_integer_dtype(s) or is_object_dtype(s) or is_string_dtype(s):
        return True
    return is_float_dtype(s) and bool((s.dropna() % 1 == 0).all())


def _distinct_as_power_bi_sees_it(s: pd.Series) -> int:
    """Power BI matches text in relationships ignoring case and trailing spaces (seen in Power BI Desktop), but it does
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


TABLE_PREFIXES = {"dim", "fact", "tbl", "dw", "stg"}


def _stems(table: str) -> set[str]:
    """'customers' -> {'customer'}, 'musteriler' -> {'musteri'}, 'dim_customer' -> {'customer'}: what one row of
    the table is. Words shorter than 3 letters and prefixes such as dim_ / fact_ are skipped."""
    stems = set()
    for word in _tokens(table):
        if word in TABLE_PREFIXES or word.isdigit():
            continue
        for suffix in ("lar", "ler", "es", "s"):
            if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                word = word[: -len(suffix)]
                break
        if len(word) >= 3:
            stems.add(word)
    return stems


def _names_match(from_col: str, to_table: str, to_col: str) -> bool:
    """Values alone are not enough: small whole numbers (1, 2, 3) overlap by chance. The names must agree too.
    A generic key ('id', 'no', 'kod') needs a name that points to its table ('customer_id' -> customers.id);
    any other key needs the same ID-like name in both tables ('customer_id' in both)."""
    f, t = _tokens(from_col), _tokens(to_col)
    if not t:
        return False
    if all(_is_id_word(x) for x in t):
        stems = _stems(to_table)
        return looks_like_id(from_col) and any(
            not _is_id_word(x) and len(x) >= 3 and any(x == s or x.startswith(s) or s.startswith(x) for s in stems)
            for x in f)
    return f == t and looks_like_id(from_col)


def _match_values(s: pd.Series) -> pd.Series | None:
    """Values the way a Power BI relationship compares them: whole numbers as numbers, text ignoring case and
    leading/trailing spaces. None when the column cannot hold keys."""
    s = s.dropna()
    if is_bool_dtype(s):
        return None
    if is_integer_dtype(s) or (is_float_dtype(s) and bool((s % 1 == 0).all())):
        return s.astype("int64")
    if is_object_dtype(s) or is_string_dtype(s):
        return s.astype(str).str.strip().str.casefold().astype(object)   # object: sets and isin are far faster
    return None


def find_relationships(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Suggested many-to-one links: a column of one table whose values are found in a key of another table.
    Orphans are rows whose value is missing from the key table (like #N/A from XLOOKUP)."""
    found, seen, prepared = [], set(), {}

    def values_of(table: str, col: str) -> pd.Series | None:          # each column is prepared only once
        if (table, col) not in prepared:
            prepared[(table, col)] = _match_values(tables[table][col])
        return prepared[(table, col)]

    for to_table, to_df in tables.items():
        keys = key_candidates(to_df)
        for to_col in keys[keys["verdict"].isin([KEY, POSSIBLE])]["column"]:
            to_values = values_of(to_table, to_col)
            if to_values is None:
                continue
            key_set = set(to_values.unique())
            for from_table, from_df in tables.items():
                if from_table == to_table:
                    continue
                for from_col in from_df.columns:
                    pair = frozenset({(from_table, from_col), (to_table, to_col)})
                    if pair in seen or not _names_match(from_col, to_table, to_col):
                        continue
                    values = values_of(from_table, from_col)
                    if values is None or values.empty or (values.dtype == "int64") != (to_values.dtype == "int64"):
                        continue
                    distinct = set(values.unique())
                    matched = len(distinct & key_set) / len(distinct)
                    if matched < config.RELATIONSHIP_MIN_MATCH:
                        continue
                    seen.add(pair)
                    missing = ~values.isin(key_set)
                    orphans = values[missing]
                    examples = sorted(set(from_df[from_col].dropna()[missing].astype(str)))[:3]
                    found.append({
                        "from_table": from_table, "from_column": from_col, "to_table": to_table, "to_column": to_col,
                        "cardinality": "one-to-one" if values.nunique() == len(values) else "many-to-one",
                        "matched_pct": round(matched * 100, 1), "orphan_rows": len(orphans),
                        "orphan_examples": ", ".join(examples),
                        "reason": f"The names match and {matched:.0%} of the distinct {from_col} values are found in "
                                  f"{to_table}.{to_col}."})
    return pd.DataFrame(found, columns=REL_COLUMNS)


REL_KEY = ["from_table", "from_column", "to_table", "to_column"]


def undecided_relationships(rels: pd.DataFrame, decided: pd.DataFrame) -> pd.DataFrame:
    """Suggestions the user has not confirmed or rejected yet (decided: rows with the REL_KEY columns)."""
    done = set(decided[REL_KEY].itertuples(index=False, name=None))
    keep = [key not in done for key in rels[REL_KEY].itertuples(index=False, name=None)]
    return rels.loc[pd.Series(keep, index=rels.index, dtype=bool)].reset_index(drop=True)


FACT = "Fact"
DIMENSION = "Dimension"
SNOWFLAKE = "Dimension (snowflake)"
UNLINKED = "Not linked"
ROLE_COLUMNS = ["table", "role", "reason"]


def table_roles(tables: list[str], links: pd.DataFrame) -> pd.DataFrame:
    """Star schema roles from confirmed links (rows with the REL_KEY columns): a table that only points to others
    is a fact (events, like sales lines); one that is only pointed to is a dimension (who, what, where)."""
    points = set(links["from_table"])
    pointed_to = set(links["to_table"])
    rows = []
    for t in tables:
        targets = sorted(set(links.loc[links["from_table"] == t, "to_table"]))
        if t in points and t not in pointed_to:
            rows.append((t, FACT, "Points to " + ", ".join(targets) + "; its rows are the events to count and sum."))
        elif t in points:
            rows.append((t, SNOWFLAKE, "Is pointed to and points on to " + ", ".join(targets) + ". If it only "
                         "describes (products to categories), merging it into one dimension keeps a simple star; "
                         "if it holds events (an orders header for order lines), keep it as it is."))
        elif t in pointed_to:
            rows.append((t, DIMENSION, "Other tables point to it; use its columns to filter and group."))
        else:
            rows.append((t, UNLINKED, "No confirmed relationship; confirm one on the Data Model page, or keep it "
                                      "as a separate table."))
    order = {FACT: 0, SNOWFLAKE: 1, DIMENSION: 2, UNLINKED: 3}
    rows.sort(key=lambda r: order[r[1]])
    return pd.DataFrame(rows, columns=ROLE_COLUMNS)

