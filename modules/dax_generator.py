"""Generate DAX measures from the shape of a table. Pure pandas: no Streamlit, no database.

Every measure carries: a name, the DAX expression, a plain-language explanation, the tables/columns it needs and the
assumptions behind it. The generator only proposes measures it can justify from the data (an ID column, a rating scale,
a yes/no column, a date column) instead of producing every possible measure.

IMPORTANT: this code has not been executed inside Power BI Desktop. Paste the measures into Power BI and check them
against the app's own numbers (see the 'verify' notes in the export README).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype, is_object_dtype, is_string_dtype

from modules.data_profiling import normalize_text

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
YES_WORDS = {"evet", "yes", "true", "e", "y"}
# Sales columns are recognised by name, after normalize_text ("SATIŞ TUTARI" -> "satis tutari"). A word matches a
# word of the column name exactly or with a short suffix ("Satışlar", "Tutarı", "amounts"), not as a longer word
# ("salesperson"). Guessing from names is a heuristic: every measure built on it says which column it used.
REVENUE_WORDS = ("revenue", "sales", "sale", "turnover", "gelir", "ciro", "satis", "tutar")
AMOUNT_WORDS = ("amount",)                     # weaker: only used when no revenue word matches
QUANTITY_WORDS = ("quantity", "qty", "units", "adet", "adedi", "miktar")
NOT_AN_AMOUNT = ("price", "fiyat", "birim", "discount", "indirim", "due", "paid", "odenen",
                 "id", "no", "nr", "num", "number", "kod", "code", "rep", "temsilci", "kanal", "channel",
                 "target", "hedef", "avg", "average", "ortalama", "per", "growth", "rank", "oran", "rate", "pct")
TAX_WORDS = ("tax", "kdv", "vergi")
TAX_QUALIFIERS = ("dahil", "haric", "incl", "excl", "including", "excluding")   # "Tutar (KDV dahil)" is still revenue
ORDER_WORDS = ("order", "siparis", "invoice", "fatura", "transaction")
ID_WORDS = ("id", "no", "nr", "num", "number", "numarasi", "kod", "code")
NO_WORDS = {"hayir", "hayır", "no", "false", "h", "n"}


@dataclass
class Measure:
    name: str
    dax: str
    explanation: str
    requires: list[str] = field(default_factory=list)
    assumptions: str = ""
    kind: str = "measure"            # 'measure' or 'table' (a calculated table)


# ---------- DAX quoting ----------
def dax_table(table: str) -> str:
    return "'" + table.replace("'", "''") + "'"


def dax_col(table: str, column: str) -> str:
    return f"{dax_table(table)}[{column.replace(']', ']]')}]"


def dax_ref(measure_name: str) -> str:
    return f"[{measure_name.replace(']', ']]')}]"


def dax_str(text: str) -> str:
    return '"' + text.replace('"', '""') + '"'


# ---------- column roles ----------
def _is_text(s: pd.Series) -> bool:
    return is_string_dtype(s) or is_object_dtype(s)


def is_iso_date_column(s: pd.Series) -> bool:
    if is_datetime64_any_dtype(s):
        return True
    if not _is_text(s):
        return False
    values = s.dropna().astype(str)
    return len(values) > 0 and values.str.match(ISO_DATE).mean() >= 0.9


def _id_column(df: pd.DataFrame) -> str | None:
    for c in df.columns:
        s = df[c].dropna()
        if _is_text(df[c]) and not is_iso_date_column(df[c]) and len(s) > 5 and s.nunique() / len(s) >= 0.9:
            return c
    return None


def _yes_no_column(s: pd.Series) -> str | None:
    """Returns the 'positive' label (as spelled in the data) if the column holds only yes/no values."""
    if not _is_text(s):
        return None
    values = [str(v) for v in s.dropna().unique()]
    if not 1 <= len(values) <= 2 or not all(v.strip().casefold() in YES_WORDS | NO_WORDS for v in values):
        return None
    positives = [v for v in values if v.strip().casefold() in YES_WORDS]
    return positives[0] if positives else None


def _name_has(column: str, words: tuple[str, ...]) -> bool:
    column = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(column))      # "OrderID" -> "Order ID"
    tokens = [tok for tok in re.split(r"[^a-z0-9]+", normalize_text(column)) if tok]
    return any(tok == w or (tok.startswith(w) and len(tok) - len(w) <= 3) for tok in tokens for w in words)


def _summable(column: str) -> str | None:
    """'revenue', 'amount' or 'quantity' when the name says the column can be added up, else None."""
    if "%" in str(column) or _name_has(column, NOT_AN_AMOUNT):
        return None
    if _name_has(column, TAX_WORDS) and not _name_has(column, TAX_QUALIFIERS):
        return None
    # quantity first: "Satış Adedi" is a number of items, not money
    for kind, words in (("quantity", QUANTITY_WORDS), ("revenue", REVENUE_WORDS), ("amount", AMOUNT_WORDS)):
        if _name_has(column, words):
            return kind
    return None


def _order_column(df: pd.DataFrame) -> str | None:
    """An order/invoice NUMBER column: an order word and an ID word in the name ("order_id", "Fatura No",
    "Sipariş Numarası"). "Order Status", "Order Total" or "Orders" are not."""
    for c in df.columns:
        if _name_has(c, ORDER_WORDS) and _name_has(c, ID_WORDS):
            return c
    return None


def _scale(df: pd.DataFrame, col: str, rules: dict) -> tuple[float, float, bool] | None:
    """(min, max, from_rule). Uses the saved validity rule when there is one, otherwise infers a small integer scale."""
    r = rules.get(col)
    if r and r.get("type") == "range":
        return float(r["min"]), float(r["max"]), True
    s = df[col].dropna()
    if len(s) and (s % 1 == 0).all() and s.min() >= 0 and s.max() <= 10:
        return float(s.min()), float(s.max()), False
    return None


# ---------- generator ----------
def generate_measures(df: pd.DataFrame, table: str, rules: dict | None = None) -> list[Measure]:
    rules = rules or {}
    T = dax_table(table)
    measures: list[Measure] = []
    used: set[str] = set()

    def add(name, dax, explanation, requires, assumptions="", kind="measure"):
        if name.casefold() in used:
            return
        used.add(name.casefold())
        measures.append(Measure(name, dax, explanation, requires, assumptions, kind))

    add("Total Rows", f"COUNTROWS({T})", "Number of rows in the table (one row per record).", [table])

    id_col = _id_column(df)
    if id_col:
        add(f"Distinct {id_col}", f"DISTINCTCOUNT({dax_col(table, id_col)})",
            f"Number of different values in {id_col}. Differs from Total Rows when an ID appears more than once.",
            [dax_col(table, id_col)], "Assumes this column identifies one record (looks like an ID: nearly all values are unique).")

    date_col = None
    for c in df.columns:
        if is_iso_date_column(df[c]):
            date_col = c
            break

    revenue_col, amount_col = None, None
    for c in df.columns:
        s = df[c]
        if c == id_col or c == date_col:
            continue
        col = dax_col(table, c)

        if is_numeric_dtype(s) and not is_bool_dtype(s):
            kind = _summable(c)
            if kind:
                add(f"Total {c}", f"SUM({col})", f"Sum of {c} over the rows in view (blanks count as nothing).", [col],
                    "Chosen because the column name looks like an amount or a quantity. Check that adding it up "
                    "makes sense (a running balance, for example, should not be summed).")
                if kind == "revenue" and revenue_col is None:
                    revenue_col = c
                if kind == "amount" and amount_col is None:
                    amount_col = c
            add(f"Average {c}", f"AVERAGE({col})",
                f"Average of {c}. Blank cells are ignored (they are not treated as 0), exactly like AVG in SQL.", [col],
                "Blank values are excluded from the average.")
            add(f"Responses with {c}", f"COUNT({col})", f"How many rows have a value in {c} (blanks not counted).", [col])
            if s.isna().any():
                add(f"Missing {c}", f"COUNTBLANK({col})", f"How many rows have no value in {c}.", [col])

            scale = _scale(df, c, rules)
            if scale:
                lo, hi, from_rule = scale
                note = ("Scale taken from the validity rule saved for this column." if from_rule else
                        "Scale INFERRED from the data (whole numbers up to 10); save a validity rule to make it explicit.")
                if lo == 0 and hi == 10:
                    base = f"FILTER({T}, NOT ISBLANK({col})"
                    add(f"Promoters % ({c})",
                        f"DIVIDE(CALCULATE(COUNTROWS({T}), {base} && {col} >= 9)), COUNT({col}))",
                        "Share of answered rows scoring 9-10 (promoters in NPS).", [col],
                        f"{note} Uses the standard NPS bands. The ISBLANK test matters: in DAX a blank compared with a "
                        "number behaves like 0, so without it blank rows would be counted as detractors.")
                    add(f"Detractors % ({c})",
                        f"DIVIDE(CALCULATE(COUNTROWS({T}), {base} && {col} <= 6)), COUNT({col}))",
                        "Share of answered rows scoring 0-6 (detractors in NPS).", [col], note)
                    add(f"NPS ({c})", f"({dax_ref(f'Promoters % ({c})')} - {dax_ref(f'Detractors % ({c})')}) * 100",
                        "Net Promoter Score: % promoters minus % detractors, on a -100 to +100 scale.",
                        [f"Promoters % ({c})", f"Detractors % ({c})"], "Depends on the two measures it references.")
                elif lo >= 0 and hi <= 5 and hi - lo >= 2:
                    top = int(hi) - 1
                    add(f"Top-box % ({c})",
                        f"DIVIDE(CALCULATE(COUNTROWS({T}), FILTER({T}, NOT ISBLANK({col}) && {col} >= {top})), COUNT({col}))",
                        f"Share of answered rows scoring {top} or {int(hi)} (the top two points of the scale).", [col],
                        f"{note} 'Top two boxes' is a common reporting convention; change {top} to redefine it.")
            continue

        if is_bool_dtype(s):
            add(f"True % ({c})", f"DIVIDE(CALCULATE(COUNTROWS({T}), {col} = TRUE()), COUNT({col}))",
                f"Share of answered rows where {c} is TRUE. Blank rows are left out of the denominator.", [col])
            continue

        positive = _yes_no_column(s)
        if positive:
            add(f"{positive} % ({c})",
                f"DIVIDE(CALCULATE(COUNTROWS({T}), {col} = {dax_str(positive)}), COUNTA({col}))",
                f"Share of answered rows where {c} is {positive}. Blank rows are left out of the denominator.", [col],
                "Assumes the exact spelling shown. Run the app's text check first so variants like 'evet ' do not split the count.")

    revenue_col = revenue_col or amount_col
    if revenue_col:
        total = f"Total {revenue_col}"
        order_col = _order_column(df)
        if order_col:
            add("Total Orders", f"DISTINCTCOUNT({dax_col(table, order_col)})",
                f"Number of different orders ({order_col}). An order with several lines is counted once.",
                [dax_col(table, order_col)], f"Assumes {order_col} identifies an order (chosen by its name).")
            add("Average Order Value", f"DIVIDE({dax_ref(total)}, {dax_ref('Total Orders')})",
                f"{total} divided by the number of orders. DIVIDE returns blank instead of an error when there are none.",
                [total, "Total Orders"], f"Revenue column ({revenue_col}) and order number column ({order_col}) "
                "were chosen by their names; check both.")
        else:
            add("Average Order Value", f"DIVIDE({dax_ref(total)}, {dax_ref('Total Rows')})",
                f"{total} divided by the number of rows.", [total, "Total Rows"],
                f"Revenue column ({revenue_col}) was chosen by its name. No order number column was found, so this "
                "assumes one row is one order. If an order can have several "
                "rows, add the order number column and use DISTINCTCOUNT instead.")

    if date_col:
        dcol = dax_col(table, date_col)
        months = pd.to_datetime(df[date_col], errors="coerce").dt.to_period("M").nunique()
        add("Date", (f"ADDCOLUMNS(CALENDAR(MIN({dcol}), MAX({dcol})), \"Year\", YEAR([Date]), "
                     "\"Month Number\", MONTH([Date]), \"Year-Month\", FORMAT([Date], \"yyyy-MM\"))"),
            "A calendar (date) table covering the first to the last date in your data, with year and month columns.",
            [dcol], f"{date_col} must have the Date data type (the Power Query script converts it). After creating this "
                    "table: create a many-to-one relationship from the table's date column to Date[Date], then "
                    "Table tools > Mark as date table.", kind="table")
        warn = "" if months > 1 else (f" Your data covers only {months} month, so this will show blank until a second month exists.")
        add("Rows Prev Month", f"CALCULATE({dax_ref('Total Rows')}, PREVIOUSMONTH('Date'[Date]))",
            "Total Rows in the previous calendar month (time intelligence).",
            ["Date", "Total Rows"], "Needs the Date table and its relationship, both described above." + warn)
        add("Rows MoM %", f"DIVIDE({dax_ref('Total Rows')} - {dax_ref('Rows Prev Month')}, {dax_ref('Rows Prev Month')})",
            "Month-over-month change in Total Rows. DIVIDE returns blank instead of an error when the previous month is 0.",
            ["Total Rows", "Rows Prev Month"], "Depends on Rows Prev Month." + warn)
        if revenue_col:
            total, prev = f"Total {revenue_col}", f"Total {revenue_col} Prev Month"
            add(prev, f"CALCULATE({dax_ref(total)}, PREVIOUSMONTH('Date'[Date]))",
                f"{total} in the previous calendar month.", ["Date", total],
                "Needs the Date table and its relationship." + warn)
            add(f"{total} MoM %", f"DIVIDE({dax_ref(total)} - {dax_ref(prev)}, {dax_ref(prev)})",
                f"Month-over-month change in {total}.", [total, prev], f"Depends on {prev}." + warn)
    return measures



def with_dependencies(measures: list[Measure], chosen: list[str]) -> list[Measure]:
    """The chosen measures plus every measure or calculated table they reference, directly or indirectly
    (NPS needs Promoters % and Detractors %). Without them the DAX file would not work. Keeps the generated order."""
    by_name = {m.name: m for m in measures}
    needed, todo = set(), [n for n in chosen if n in by_name]
    while todo:
        name = todo.pop()
        if name not in needed:
            needed.add(name)
            todo += [r for r in by_name[name].requires if r in by_name]
    return [m for m in measures if m.name in needed]


def format_dax_file(measures: list[Measure], table: str) -> str:
    """One text file with every measure (and calculated table), each preceded by comments."""
    out = [f"// DAX generated for table {table}. Create each item in Power BI Desktop:",
           "//   measures: Modeling > New measure;   calculated tables: Modeling > New table.",
           "// Not executed in Power BI by the generator: verify the numbers against the app's SQL/Statistics results.", ""]
    for m in measures:
        out.append(f"// {'Calculated table' if m.kind == 'table' else 'Measure'}: {m.name}")
        out.append(f"// What it does: {m.explanation}")
        out.append(f"// Requires: {', '.join(m.requires)}")
        if m.assumptions:
            out.append(f"// Assumptions: {m.assumptions}")
        out.append(f"{m.name} =\n    {m.dax}\n")
    return "\n".join(out)
