"""Build a Power BI-ready package (a .zip) from a table: data, Power Query script, DAX, documentation.

This does NOT create a .pbix or .pbip file. The README in the package explains the manual import steps.
Pure pandas and the standard library, so it is fully unit-tested without Power BI.
"""
from __future__ import annotations

import io
import re
import zipfile

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_float_dtype, is_integer_dtype

from modules.dax_generator import ISO_DATE, Measure, format_dax_file, is_iso_date_column

# ---------- Power Query (M) ----------
DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def m_type(s: pd.Series) -> str:
    if is_bool_dtype(s):
        return "type logical"
    if is_datetime64_any_dtype(s):
        return "type datetime"
    if is_integer_dtype(s):
        return "Int64.Type"
    if is_float_dtype(s):
        values = s.dropna()
        return "Int64.Type" if len(values) and (values % 1 == 0).all() else "type number"
    if is_iso_date_column(s):
        # "2026-09-01" -> date; "2026-09-01 10:30" has a time part that a date conversion rejects -> datetime.
        # Only a value WITH a time part decides; a stray non-date value does not.
        values = s.dropna().astype(str).str.strip()
        has_time = (values.str.match(ISO_DATE) & ~values.str.match(DATE_ONLY)).any()
        return "type datetime" if has_time else "type date"
    return "type text"


def _m_str(text: str) -> str:
    return '"' + text.replace('"', '""') + '"'


def build_power_query(df: pd.DataFrame, table: str, csv_name: str) -> str:
    types = ",\n        ".join(f"{{{_m_str(c)}, {m_type(df[c])}}}" for c in df.columns)
    return f"""// Power Query (M) script for table {table}.
// Power BI Desktop: Home > Get data > Blank query > Advanced Editor > paste this whole script.
// Then edit FilePath below to where you saved {csv_name}, and name the query "{table}"
// (the DAX measures refer to that table name).
let
    FilePath = "C:\\PATH\\TO\\{csv_name}",
    Source = Csv.Document(File.Contents(FilePath), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    // "en-US" so that 3.5 is read as 3.5 whatever your Windows language is
    Typed = Table.TransformColumnTypes(Headers, {{
        {types}
    }}, "en-US")
in
    Typed
"""


# ---------- documentation ----------
def _rule_text(rule: dict | None) -> str:
    if not rule:
        return ""
    if rule["type"] == "range":
        return f"{rule['min']} to {rule['max']}"
    return "one of: " + ", ".join(rule["values"])


def build_data_dictionary(df: pd.DataFrame, table: str, rules: dict, log: pd.DataFrame, version: str) -> str:
    lines = [f"# Data dictionary: {table}", "",
             f"- Version exported: **{version}**", f"- Rows: {len(df):,}", f"- Columns: {df.shape[1]}", "",
             "| Column | Power Query type | Blank cells | Distinct values | Validity rule |", "|---|---|---|---|---|"]
    for c in df.columns:
        lines.append(f"| {c} | {m_type(df[c])} | {int(df[c].isna().sum())} | {int(df[c].nunique())} | "
                     f"{_rule_text(rules.get(c))} |")
    lines += ["", "## Cleaning applied"]
    if log is None or log.empty:
        lines.append("None. This is the data as uploaded (original).")
    else:
        counts = log.groupby(log["action"].fillna("replace_text"))["rows_affected"].sum()
        for action, n in counts.items():
            lines.append(f"- {action}: {int(n)} change(s)")
        lines.append("")
        lines.append("Every individual change is listed in `cleaning_log.csv`. The original upload is never modified.")
    lines += ["", "## Measure, calculated column or table?",
              "- A **measure** is calculated when a visual asks for it, in the current filter context (the filters of the "
              "slicers, rows and columns of that visual). Use measures for averages, counts, percentages and NPS.",
              "- A **calculated column** is computed once per row when the data loads and stored. Use it for row-level labels.",
              "- A **calculated table** (like Date) is a whole table computed by DAX."]
    return "\n".join(lines)


def build_readme(table: str, has_parquet: bool, has_log: bool, has_model: bool = False) -> str:
    return f"""# Power BI package for {table}

Files
- `{table}.csv`: the data (UTF-8). {"`" + table + ".parquet` is the same data in Parquet." if has_parquet else "(No Parquet file: `pyarrow` is not installed, or a whole number does not fit Parquet's 64-bit integers; the CSV has every value.)"}
- `load_{table}.pq`: Power Query (M) script that loads the CSV with the right data types.
- `measures.dax`: DAX measures (and a Date table when the data has dates), each with an explanation.
- `data_dictionary.md`: columns, types, blanks, validity rules and what cleaning was applied.
{"- `cleaning_log.csv`: every change made to the original data." if has_log else ""}
{"- `model.md`: the relationships you confirmed on the Data Model page and how to create them in Power BI." if has_model else ""}

How to import (manual; this package does not create a .pbix or .pbip file)
1. Open Power BI Desktop. Home > Get data > Blank query > Advanced Editor. Paste the contents of `load_{table}.pq`,
   edit `FilePath` to where you saved `{table}.csv`, click Done, then name the query `{table}` and Close & Apply.
2. In `measures.dax`, create each measure with Modeling > New measure (copy one block at a time).
   For a calculated table (Date), use Modeling > New table, then follow the relationship note in its comments.
{"3. Import the other tables of `model.md` the same way (their own packages), then create its relationships." + chr(10) + "4" if has_model else "3"}. Build visuals from the measures and compare a few numbers with the app (SQL Workbench, or the Columns tab in Data Explorer).

Verify before trusting
- The DAX was NOT executed in Power BI by the generator. Check each measure against a number you know.
  If a measure name is rejected, rename it; the expression does not depend on the name.
"""


# ---------- the data model (relationships confirmed on the Data Model page) ----------
def _md(text) -> str:
    return str(text).replace("|", "\\|")          # a | in a name would split the markdown table


def build_model_doc(roles: pd.DataFrame, links: pd.DataFrame) -> str:
    """roles: data_modeling.table_roles; links: confirmed links with a 'found' column (False: the column is gone).
    Every link is advised as Many to one with a single direction: Power BI accepts that even when the values happen
    to be unique today, while One to one would fail at the next refresh that brings a repeat."""
    lines = ["# Data model", "",
             "Suggested from the relationships you confirmed in the app. Power BI may create some of these by itself",
             "when it loads the tables (Model view shows them); check each one against this list.", "",
             "## Tables", "", "| table | role | why |", "|---|---|---|"]
    lines += [f"| {_md(r.table)} | {r.role} | {_md(r.reason)} |" for r in roles.itertuples(index=False)]
    lines += ["", "## Relationships", "",
              "| from (many side) | to (one side) | cardinality | cross filter direction |", "|---|---|---|---|"]
    for r in links.itertuples(index=False):
        check = "" if r.found else " (check: the column is no longer in the table)"
        lines.append(f"| {_md(r.from_table)}[{_md(r.from_column)}] | {_md(r.to_table)}[{_md(r.to_column)}] | "
                     f"Many to one (*:1){check} | Single |")
    lines += ["", "How to create one: Model view > Manage relationships > New. Pick the 'from' table and column,",
              "then the 'to' table and column, and set the cardinality and direction shown above.",
              "Orphan rows (values missing from the 'to' table) appear under a blank item; the Data Model page",
              "in the app counts them."]
    pairs = links.groupby(["from_table", "to_table"]).size()
    for (f, t), n in pairs[pairs > 1].items():
        lines += ["", f"Note: {_md(f)} has {n} relationships to {_md(t)}. Power BI keeps only one of them active; "
                      "use USERELATIONSHIP in a measure to use another (for example ship date instead of order date)."]
    return "\n".join(lines) + "\n"


# ---------- the package ----------
def _parquet_bytes(df: pd.DataFrame) -> bytes | None:
    try:
        buffer = io.BytesIO()
        df.to_parquet(buffer, index=False)
        return buffer.getvalue()
    except (ImportError, OverflowError):      # pyarrow missing, or a whole number beyond int64: skip Parquet
        return None


def build_export_package(df: pd.DataFrame, table: str, rules: dict | None, log: pd.DataFrame | None,
                         measures: list[Measure], version: str = "original", model_doc: str | None = None) -> bytes:
    rules = rules or {}
    log = log if log is not None else pd.DataFrame()
    csv_name = f"{table}.csv"
    parquet = _parquet_bytes(df)
    has_log = not log.empty
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(csv_name, df.to_csv(index=False).encode("utf-8-sig"))   # BOM: Excel shows Turkish letters right
        if parquet is not None:
            z.writestr(f"{table}.parquet", parquet)
        z.writestr(f"load_{table}.pq", build_power_query(df, table, csv_name))
        z.writestr("measures.dax", format_dax_file(measures, table))
        z.writestr("data_dictionary.md", build_data_dictionary(df, table, rules, log, version))
        z.writestr("README.md", build_readme(table, parquet is not None, has_log, model_doc is not None))
        if model_doc is not None:
            z.writestr("model.md", model_doc)
        if has_log:
            z.writestr("cleaning_log.csv", log.to_csv(index=False).encode("utf-8-sig"))
    return buffer.getvalue()
