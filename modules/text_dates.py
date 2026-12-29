"""Dates that are stored as text: find the columns, say which order (day or month first) fits, and read them.

Never guesses: when a column fits both orders the caller has to ask. Pure pandas, no Streamlit, no DuckDB.
"""
from __future__ import annotations

import datetime as dt
import re

import pandas as pd

import config
from modules.data_profiling import normalize_text, text_columns
from modules.dax_generator import is_iso_date_column

DAY_FIRST, MONTH_FIRST = "day first", "month first"

_TIME = r"(?:[ T]+(?P<h>[0-9]{1,2}):(?P<min>[0-9]{2})(?::(?P<s>[0-9]{2}))?)?"
_ISO = re.compile(r"(?P<y>[0-9]{4})([./-])(?P<m>[0-9]{1,2})\2(?P<d>[0-9]{1,2})" + _TIME)
_NUMERIC = re.compile(r"(?P<a>[0-9]{1,2})([./-])(?P<b>[0-9]{1,2})\2(?P<y>[0-9]{4})" + _TIME)
_NAMED = [re.compile(r"(?P<d>[0-9]{1,2})[ ./-]*(?P<name>[^\W\d_]+)[ .,/-]*(?P<y>[0-9]{4})" + _TIME),        # 15 Ocak 2026
          re.compile(r"(?P<name>[^\W\d_]+)[ .]*(?P<d>[0-9]{1,2})[ ,]+(?P<y>[0-9]{4})" + _TIME)]               # Jan 15, 2026
_MONTHS = {normalize_text(name): i + 1 for names in (
    "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık",
    "Oca Şub Mar Nis May Haz Tem Ağu Eyl Eki Kas Ara",
    "January February March April May June July August September October November December",
    "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec") for i, name in enumerate(names.split())}


def read_date(text: str, order: str) -> dt.datetime | None:
    """The date written in the text, or None when it is not one (31.02.2026, 'yok'). `order` only matters for dates
    like 03.04.2026."""
    text = text.strip()
    if match := _ISO.fullmatch(text):
        month, day = int(match["m"]), int(match["d"])
    elif match := _NUMERIC.fullmatch(text):
        day, month = (int(match["a"]), int(match["b"])) if order == DAY_FIRST else (int(match["b"]), int(match["a"]))
    elif match := next((m for p in _NAMED if (m := p.fullmatch(text))), None):
        day, month = int(match["d"]), _MONTHS.get(normalize_text(match["name"]), 0)
    else:
        return None
    if not config.DATE_MIN_YEAR <= int(match["y"]) <= config.DATE_MAX_YEAR:       # 0206 instead of 2026
        return None
    try:
        return dt.datetime(int(match["y"]), month, day, int(match["h"] or 0), int(match["min"] or 0), int(match["s"] or 0))
    except ValueError:                                                            # no such day or hour
        return None


def to_dates(s: pd.Series, order: str) -> pd.Series:
    """The column as real dates; blank where a value is blank or not a date."""
    read = {v: read_date(str(v), order) for v in s.dropna().unique()}
    return pd.to_datetime(s.map(read, na_action="ignore")).astype("datetime64[us]")


def find_text_dates(df: pd.DataFrame) -> list[dict]:
    """Text columns that hold dates, except those written like 2026-01-15: these sort and group correctly as text and
    the rest of the app already reads them as dates. One dict per column:
      column, filled (cells), order ('day first', 'month first', 'either': every value fits both,
      'mixed': some fit only one and some only the other, 'any': the order does not matter),
      proof (a value that fits only this order), unsure (a value that fits both), maybe_swapped"""
    found = []
    for col in text_columns(df):
        counts = df[col].dropna().astype(str).value_counts()
        counts = counts[counts.index.str.strip() != ""]
        if counts.empty or is_iso_date_column(df[col]):
            continue
        # names, IDs and comments are recognised from their first values, without reading all of them
        if not any(read_date(v, DAY_FIRST) or read_date(v, MONTH_FIRST) for v in counts.index[:config.DATE_SAMPLE]):
            continue
        reads = pd.DataFrame({"day": [read_date(v, DAY_FIRST) for v in counts.index],
                              "month": [read_date(v, MONTH_FIRST) for v in counts.index]}, index=counts.index, dtype=object)
        is_day, is_month = reads["day"].notna(), reads["month"].notna()
        if counts[(is_day | is_month).to_numpy()].sum() < config.DATE_MIN_SHARE * counts.sum():
            continue
        only_day, only_month = list(counts.index[is_day & ~is_month]), list(counts.index[is_month & ~is_day])
        unsure = list(counts.index[is_day & is_month & (reads["day"] != reads["month"])])
        order = ("mixed" if only_day and only_month else DAY_FIRST if only_day else MONTH_FIRST if only_month
                 else "either" if unsure else "any")
        real = [v for v in counts.index if _ISO.fullmatch(v.strip()) and reads.at[v, "day"]]
        # An Excel with the other date order turns 03/04/2026 into a real date with day and month swapped and leaves
        # 15/01/2026 as text. The trace: every text date has a day above 12, and no real date does.
        swapped = (order in (DAY_FIRST, MONTH_FIRST) and not unsure and counts[real].sum() >= config.DATE_SWAP_MIN_ROWS
                   and all(reads.at[v, "day"].day <= 12 for v in real))
        found.append({"column": col, "filled": int(counts.sum()), "order": order,
                      "proof": (only_day or only_month or [None])[0], "unsure": unsure[0] if unsure else None,
                      "maybe_swapped": bool(swapped)})
    return found
