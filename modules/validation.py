"""Validity rules and the check that applies them.

The check only REPORTS violations. It never changes or deletes data.
"""
import numpy as np
import pandas as pd


RULES = {
    "Memnuniyet (1-5)": {"type": "range", "min": 1, "max": 5},
    "Tavsiye (0-10)": {"type": "range", "min": 0, "max": 10},
    "Tekrar alım niyeti": {"type": "allowed", "values": ["Evet", "Hayır"]},
    "Yaş grubu": {"type": "allowed", "values": ["18-24", "25-34", "35-44", "45+"]},
}

REPORT_COLUMNS = ["excel_row", "column", "value", "rule_broken"]


def validate(df: pd.DataFrame, rules: dict = RULES) -> pd.DataFrame:
    """Return one row per violation: Excel row number, column, bad value, rule.

    Blank cells are skipped here (the Missing values tab already covers them).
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
            bad = present & ~s.isin(rule["values"])             # exact match: "evet" or "Evet " are flagged
            found.append(pd.DataFrame({"excel_row": excel_rows[bad.to_numpy()],
                                       "column": column, "value": s[bad].to_numpy(),
                                       "rule_broken": "not in allowed list"}))

    if not found:
        return pd.DataFrame(columns=REPORT_COLUMNS)
    report = pd.concat(found, ignore_index=True)
    return report.sort_values(["excel_row", "column"], na_position="first").reset_index(drop=True)[REPORT_COLUMNS]
