"""Cleaning steps. Pure pandas: every function returns a NEW table and a log of what changed.
The original DataFrame is never modified (the raw table stays as uploaded)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_integer_dtype, is_numeric_dtype

from modules.data_profiling import text_columns
from modules.data_profiling import variant_groups as find_variant_groups  # noqa: F401  (used by the UI and tests)
from modules.text_dates import to_dates


def find_trim_only(df: pd.DataFrame, groups: list[dict]) -> list[tuple[str, str, str, int]]:
    """Values with extra spaces that are NOT part of a variant group (no clean twin to merge with).
    Returns (column, old, new, row_count)."""
    in_group = {(g["column"], v) for g in groups for v, _ in g["variants"]}
    found = []
    for col in text_columns(df):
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


# ---- decisions: set a cell blank / replace a value / drop a row ----
# Each kind of decision has its own action name, so one tab can replace its decisions
# without erasing the ones made in another tab.
RULE_ACTIONS = {"rule_blank", "rule_replace", "rule_drop"}
MISSING_ACTIONS = {"missing_fill", "missing_drop"}
SET_ACTIONS = {"rule_blank", "rule_replace", "missing_fill"}
DUP_ACTIONS = {"dup_drop"}
DROP_ACTIONS = {"rule_drop", "missing_drop", "dup_drop"}
DATE_ACTIONS = {"text_to_date"}
LOG_COLUMNS = ["action", "column_name", "excel_row", "old_value", "new_value", "rows_affected"]


def apply_operations(df: pd.DataFrame, ops: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Replay decisions on the ORIGINAL table. Operations (dicts):
      {'op': 'replace_text', 'column', 'old', 'new'}
      {'op': 'rule_blank' | 'rule_replace' | 'missing_fill', 'row': excel_row, 'column', 'value'}
      {'op': 'rule_drop' | 'missing_drop', 'row': excel_row, 'column'}
      {'op': 'text_to_date', 'column', 'value': 'day first' | 'month first'}
    'row' is the Excel row number (header = row 1). Returns (cleaned_copy, log).
    Order: text replacements, cell changes, text to dates, then row drops, so row numbers always refer to the original."""
    text_ops = [{"column": o["column"], "old": o["old"], "new": o["new"]} for o in ops if o["op"] == "replace_text"]
    cleaned, text_log = apply_fixes(df, text_ops)
    log = [{"action": "replace_text", "excel_row": None, **r} for r in text_log.to_dict("records")]

    for op in ops:
        if op["op"] not in SET_ACTIONS:
            continue
        col, pos = op["column"], op["row"] - 2
        if col not in cleaned.columns or not 0 <= pos < len(cleaned):
            continue
        new = None if op["op"] == "rule_blank" else op["value"]
        if is_numeric_dtype(cleaned[col]) and not is_bool_dtype(cleaned[col]):
            if is_integer_dtype(cleaned[col]):
                cleaned[col] = cleaned[col].astype("float64")   # integers cannot hold a blank
            new = None if new is None else float(new)
        elif is_bool_dtype(cleaned[col]) and new is not None:
            if str(new) not in ("True", "False"):                # the UI stores exactly these; never guess
                raise ValueError(f"{col}: a TRUE/FALSE column takes True or False, not {new!r}")
            new = str(new) == "True"
        idx = cleaned.index[pos]
        old = cleaned.at[idx, col]
        cleaned.at[idx, col] = np.nan if new is None else new
        log.append({"action": op["op"], "column_name": col, "excel_row": op["row"],
                    "old_value": None if pd.isna(old) else str(old),
                    "new_value": None if op["op"] == "rule_blank" else str(op["value"]),
                    "rows_affected": 1})

    for op in ops:
        if op["op"] not in DATE_ACTIONS or op["column"] not in cleaned.columns:
            continue
        col, before = op["column"], cleaned[op["column"]]
        cleaned[col] = to_dates(before, op["value"])
        log.append({"action": op["op"], "column_name": col, "excel_row": None, "old_value": None,
                    "new_value": op["value"], "rows_affected": int(cleaned[col].notna().sum())})
        # what could not be read is blank now; logged for the reader, not replayed by ops_from_log
        for value, n in before[before.notna() & cleaned[col].isna()].astype(str).value_counts().items():
            log.append({"action": "date_blank", "column_name": col, "excel_row": None, "old_value": value,
                        "new_value": None, "rows_affected": int(n)})

    seen, drop_pos = set(), set()
    for op in ops:
        if op["op"] in DROP_ACTIONS and 0 <= op["row"] - 2 < len(cleaned):
            drop_pos.add(op["row"] - 2)
            key = (op["row"], op["op"], op["column"])
            if key not in seen:
                seen.add(key)
                log.append({"action": op["op"], "column_name": op["column"], "excel_row": op["row"],
                            "old_value": None, "new_value": None, "rows_affected": 1})
    if drop_pos:
        cleaned = cleaned.drop(index=cleaned.index[sorted(drop_pos)]).reset_index(drop=True)
    return cleaned, pd.DataFrame(log, columns=LOG_COLUMNS)


def ops_from_log(log: pd.DataFrame) -> list[dict]:
    """Rebuild the operations from the stored transformation log (so decisions persist)."""
    def present(v) -> bool:
        return v is not None and v == v      # False for None and NaN

    ops = []
    for r in log.to_dict("records"):
        action = r.get("action")
        if not isinstance(action, str):
            action = "replace_text"           # rows written before decisions existed
        if action == "replace_text":
            ops.append({"op": action, "column": r["column_name"], "old": r["old_value"], "new": r["new_value"]})
        elif action in DATE_ACTIONS:
            ops.append({"op": action, "column": r["column_name"], "value": r["new_value"]})
        elif action in SET_ACTIONS and present(r.get("excel_row")):
            ops.append({"op": action, "row": int(r["excel_row"]), "column": r["column_name"],
                        "value": r.get("new_value") if present(r.get("new_value")) else None})
        elif action in DROP_ACTIONS and present(r.get("excel_row")):
            ops.append({"op": action, "row": int(r["excel_row"]), "column": r["column_name"]})
    return ops


def find_duplicate_groups(df: pd.DataFrame) -> list[dict]:
    """Groups of rows identical in EVERY column. Each group: {'rows': [Excel row numbers, ascending],
    'preview': first few values}. The first row of a group is the one to keep if the repeats are dropped."""
    dup = df[df.duplicated(keep=False)]
    if dup.empty:
        return []
    group_id = dup.groupby(list(df.columns), dropna=False, sort=False).ngroup()
    groups = []
    for _, part in dup.groupby(group_id, sort=True):
        groups.append({"rows": [int(i) + 2 for i in part.index],
                       "preview": ", ".join(str(v) for v in part.iloc[0].tolist()[:3])})
    return groups
