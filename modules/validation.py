"""Validity rules and the check that applies them.

The check only REPORTS violations. It never changes or deletes data.
"""
import csv
import io
import re

import numpy as np
import pandas as pd

from modules.data_cleaning import apply_operations

# EXAMPLE rules for the NPS survey file. Real rules are saved per table in the database
# (Rules tab); the app offers these as a one-click starting point.
RULES = {
    "Memnuniyet (1-5)": {"type": "range", "min": 1, "max": 5},
    "Tavsiye (0-10)": {"type": "range", "min": 0, "max": 10},
    "Tekrar alım niyeti": {"type": "allowed", "values": ["Evet", "Hayır"]},
    "Yaş grubu": {"type": "allowed", "values": ["18-24", "25-34", "35-44", "45+"]},
}

REPORT_COLUMNS = ["excel_row", "column", "value", "rule_broken"]


TRUE_WORDS = {"true", "evet", "yes", "1"}
FALSE_WORDS = {"false", "hayır", "hayir", "no", "0"}


def true_false_word(text: str) -> bool | None:
    """'Evet', 'TRUE', 'yes', '1' -> True; 'Hayır', 'false', 'no', '0' -> False; anything else -> None.
    Turkish casing aware: 'HAYIR' is 'hayır'."""
    word = (str(text) if text is not None else "").strip().replace("İ", "i").replace("I", "ı").lower()
    if word in TRUE_WORDS:
        return True
    if word in FALSE_WORDS:
        return False
    return None


def validate(df: pd.DataFrame, rules: dict = RULES) -> pd.DataFrame:
    """Return one row per violation: Excel row number, column, bad value, rule.

    Blank cells are skipped here (the Missing tab already covers them).
    Excel row = position in the data + 2: pandas starts at 0 and Excel's row 1 is the header.
    """
    excel_rows = np.arange(len(df)) + 2
    found = []

    for column, rule in rules.items():
        if column not in df.columns:
            found.append(pd.DataFrame({"excel_row": [None], "column": [column],
                                       "value": [None], "rule_broken": ["column not found in data"]}))
            continue

        s = df[column]
        present = s.notna()

        if rule["type"] == "range":
            numbers = pd.to_numeric(s, errors="coerce")        # text that is not a number -> NaN
            not_number = present & numbers.isna()
            out_of_range = numbers.notna() & ((numbers < rule["min"]) | (numbers > rule["max"]))
            for mask, label in [
                (not_number, "not a number"),
                (out_of_range, f"outside {rule['min']} to {rule['max']}"),
            ]:
                found.append(pd.DataFrame({"excel_row": excel_rows[mask.to_numpy()],
                                           "column": column, "value": s[mask].to_numpy(),
                                           "rule_broken": label}))

        elif rule["type"] == "allowed":
            if pd.api.types.is_bool_dtype(s):
                # a TRUE/FALSE column holds no text: compare with the words of the list read as TRUE/FALSE
                allowed = {b for b in map(true_false_word, rule["values"]) if b is not None}
                bad = present & ~s.isin(allowed)
            else:
                bad = present & ~s.isin(rule["values"])         # exact match: "evet" or "Evet " are flagged
            found.append(pd.DataFrame({"excel_row": excel_rows[bad.to_numpy()],
                                       "column": column, "value": s[bad].to_numpy(),
                                       "rule_broken": "not in allowed list"}))

    if not found:
        return pd.DataFrame(columns=REPORT_COLUMNS)
    report = pd.concat(found, ignore_index=True)
    return report.sort_values(["excel_row", "column"], na_position="first").reset_index(drop=True)[REPORT_COLUMNS]


def text_corrections(df: pd.DataFrame, report: pd.DataFrame, ops: list[dict], rules: dict) -> dict:
    """Violations that the approved Text check fixes already correct: {(excel_row, column): corrected value}.
    The report is made on the ORIGINAL table, so it still lists 'Hayir' after Text check has changed it to 'Hayır'."""
    text_ops = [o for o in ops if o["op"] == "replace_text"]
    if not text_ops or report.empty:
        return {}
    fixed, _ = apply_operations(df, text_ops)               # text fixes only: no row moves
    left = validate(fixed, rules)
    left = set(zip(left["excel_row"], left["column"]))
    return {(int(row), col): fixed[col].iloc[int(row) - 2]
            for row, col in zip(report["excel_row"], report["column"]) if (row, col) not in left}


# ---- rules editor helpers (pure functions, easy to test) ----
RULE_NUMBER = "Number range"
RULE_ALLOWED = "Allowed values"
EDITOR_COLUMNS = ["column", "rule", "min", "max", "allowed values"]


def _blank(v) -> bool:
    return v is None or (isinstance(v, float) and v != v) or (isinstance(v, str) and not v.strip())


def _num(x) -> int | float:
    x = float(x)
    return int(x) if x.is_integer() else x      # show 1 instead of 1.0 in messages


def _join_values(values: list[str]) -> str:
    """'a, b' for the editor; a value containing a comma or a quote is written in double quotes."""
    return ", ".join('"' + v.replace('"', '""') + '"' if any(ch in v for ch in ',"\n\r') else v for v in values)


def _split_values(text: str) -> list[str]:
    """Inverse of _join_values: comma-separated, and "İstanbul, Avrupa" in quotes stays one value.
    Raises csv.Error for a quote that is not closed or is followed by more text, and for a line break
    outside quotes (it would otherwise split the list and lose its second part)."""
    text = re.sub(r'"[ \t]+(?=,|$)', '"', text)          # '"a, b" , c': spaces after a closing quote are fine
    records = list(csv.reader(io.StringIO(text), skipinitialspace=True, strict=True))
    if len(records) != 1:
        raise csv.Error("line break outside quotes")
    return [v.strip() for v in records[0] if v.strip()]


def rules_to_rows(rules: dict) -> list[dict]:
    rows = []
    for col, r in rules.items():
        if r["type"] == "range":
            rows.append({"column": col, "rule": RULE_NUMBER, "min": r["min"], "max": r["max"], "allowed values": None})
        else:
            rows.append({"column": col, "rule": RULE_ALLOWED, "min": None, "max": None,
                         "allowed values": _join_values(r["values"])})
    return rows


def rules_from_rows(rows: list[dict], columns: list[str], true_false_columns=()) -> tuple[dict, list[str]]:
    """Turn the editor's rows into a rules dict. Returns (rules, error messages).
    true_false_columns: columns that hold TRUE/FALSE; they take only an allowed-values rule made of TRUE/FALSE words."""
    rules: dict = {}
    errors: list[str] = []
    for i, r in enumerate(rows, start=1):
        if all(_blank(r.get(k)) for k in EDITOR_COLUMNS):
            continue                                              # an empty row is ignored
        col, kind = r.get("column"), r.get("rule")
        if _blank(col):
            errors.append(f"Row {i}: choose a column.")
        elif col not in columns:
            errors.append(f"Row {i}: '{col}' is not a column of this table.")
        elif col in rules:
            errors.append(f"'{col}' appears twice: one rule per column.")
        elif kind == RULE_NUMBER and col in true_false_columns:
            errors.append(f"{col}: a TRUE/FALSE column cannot have a number range; use Allowed values (Evet, Hayır).")
        elif kind == RULE_NUMBER:
            lo, hi = r.get("min"), r.get("max")
            if _blank(lo) or _blank(hi):
                errors.append(f"{col}: enter both a minimum and a maximum.")
                continue
            try:
                lo, hi = _num(lo), _num(hi)
            except (TypeError, ValueError):
                errors.append(f"{col}: minimum and maximum must be numbers.")
                continue
            if lo > hi:
                errors.append(f"{col}: the minimum is larger than the maximum.")
                continue
            rules[col] = {"type": "range", "min": lo, "max": hi}
        elif kind == RULE_ALLOWED:
            raw = r.get("allowed values")
            try:
                values = _split_values(str(raw)) if not _blank(raw) else []
            except csv.Error as exc:
                errors.append(f"{col}: remove the line break, or put the value that contains it in double quotes."
                              if "line break" in str(exc) else
                              f'{col}: check the double quotes. Put a value in quotes only as a whole, like '
                              '"İstanbul, Avrupa", and write a quote inside it twice ("").')
                continue
            if not values:
                errors.append(f"{col}: list at least one allowed value, separated by commas.")
                continue
            unknown = [v for v in values if true_false_word(v) is None] if col in true_false_columns else []
            if unknown:
                errors.append(f"{col}: '{unknown[0]}' is not TRUE/FALSE. This column holds TRUE/FALSE, so list only "
                              "words such as Evet, Hayır, True, False, 1, 0.")
                continue
            rules[col] = {"type": "allowed", "values": list(dict.fromkeys(values))}
        else:
            errors.append(f"{col}: choose a rule type.")
    return rules, errors
