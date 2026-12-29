"""Turn uploaded bytes into pandas DataFrames.

Deliberately knows nothing about Streamlit or DuckDB: it takes
(filename, bytes) and returns DataFrames. That keeps it unit-testable.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import numbers
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_integer_dtype, is_numeric_dtype

import config


class IngestionError(Exception):
    """Raised for any user-facing upload problem (bad type, empty file, ...)."""


@dataclass
class IngestedTable:
    table_name: str          # sanitized, SQL-safe suggestion (uniqueness is the DB's job)
    df: pd.DataFrame
    source_file: str
    sheet_name: str | None = None
    notes: list[str] = field(default_factory=list)     # things we changed or guessed (informational)
    warnings: list[str] = field(default_factory=list)  # values pandas changed silently (needs a look)


def sanitize_identifier(text: str, fallback: str = "table") -> str:
    """'Satış Verisi 2024.xlsx' -> 'satis_verisi_2024_xlsx'. Safe as an unquoted SQL name."""
    text = text.replace("ı", "i").replace("İ", "I")  # dotless i does not decompose in NFKD
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^0-9a-zA-Z]+", "_", text).strip("_").lower()
    if not text:
        return fallback
    if text[0].isdigit():
        text = f"t_{text}"
    return text


def friendly_column_names(columns) -> list[str]:
    """SQL-friendly aliases: 'Memnuniyet (1-5)' -> 'memnuniyet_1_5', 'Şehir' -> 'sehir'.
    Always unique, so two columns can never end up with the same alias."""
    result, seen = [], set()
    for i, col in enumerate(columns):
        base = sanitize_identifier(str(col), f"column_{i + 1}")
        name, n = base, 1
        while name in seen:
            n += 1
            name = f"{base}_{n}"
        seen.add(name)
        result.append(name)
    return result


def make_columns_unique(columns) -> tuple[list[str], list[str]]:
    """DuckDB identifiers are case-insensitive, so 'Name' and 'name' collide.
    Rename only when needed and report it. Returns (new_columns, notes)."""
    seen: set[str] = set()
    result, notes = [], []
    for i, col in enumerate(columns):
        name = str(col).strip() or f"column_{i + 1}"
        candidate, n = name, 1
        while candidate.lower() in seen:
            n += 1
            candidate = f"{name}_{n}"
        if candidate != str(col):
            notes.append(f"Column {col!r} renamed to {candidate!r} (blank or duplicate name).")
        seen.add(candidate.lower())
        result.append(candidate)
    return result, notes


def silent_change_warnings(parsed: pd.DataFrame, raw: pd.DataFrame, check_converted: bool) -> list[str]:
    """Compare pandas' parsed table with a raw read that keeps every cell as written,
    and report values pandas changed without telling anyone.

    - 'converted': a text cell (e.g. "5" stored as text) became a number. Excel files only;
      in a CSV every value is text, so conversion is expected there.
    - 'blanked': a non-empty text cell such as "N/A" was read as a missing value.
    Row numbers follow Excel/CSV numbering (header = row 1).
    """
    warnings: list[str] = []
    for col in parsed.columns:
        if col not in raw.columns:
            continue
        raw_col, new_col = raw[col], parsed[col]
        is_text = raw_col.map(lambda v: isinstance(v, str) and v.strip() != "").to_numpy(dtype=bool)
        if not is_text.any():
            continue
        became_blank = is_text & new_col.isna().to_numpy()
        became_number = np.zeros(len(parsed), dtype=bool)
        if check_converted and is_numeric_dtype(new_col) and not is_bool_dtype(new_col):
            became_number = is_text & new_col.notna().to_numpy()

        for mask, text in [
            (became_number, "text value(s) that look like numbers were converted to numbers"),
            (became_blank, "text value(s) were read as blank"),
        ]:
            if mask.any():
                positions = np.flatnonzero(mask)
                rows = ", ".join(str(p + 2) for p in positions[:5]) + (", ..." if len(positions) > 5 else "")
                examples = ", ".join(repr(v) for v in pd.unique(raw_col[mask])[:3])
                warnings.append(f"Column '{col}': {len(positions)} {text} "
                                f"(row {rows}; original values: {examples}).")
    return warnings


def _decode_csv(data: bytes) -> tuple[str, str]:
    for enc in config.CSV_ENCODINGS:
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise IngestionError("Could not decode the CSV with any supported encoding.")


# Turkish number format: "12,5", "-7,25", "1.234,50" (dot = thousands, comma = decimal). Dates such as 15.01.2026 do
# not match: thousands groups have exactly three digits.
TR_NUMBER = re.compile(r"[+-]?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?", re.ASCII)   # 0-9 only, not ١٢ or １２
# "1,234" is 1234 in an English file and 1.234 in a Turkish one: when every comma looks like this, we do not guess.
AMBIGUOUS_COMMA = re.compile(r"[+-]?\d{1,3},\d{3}", re.ASCII)


def decimal_comma_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str], list[str]]:
    """Text columns in which EVERY value is a number written the Turkish way, and at least one has a decimal comma,
    become numbers. A column with any other value is left as text. Returns (df, notes, warnings)."""
    notes, warnings = [], []
    for col in df.columns:
        if is_numeric_dtype(df[col]) or is_bool_dtype(df[col]):
            continue
        values = df[col].dropna().astype(str).str.strip()
        values = values[values != ""]
        if not len(values) or not values.str.contains(",", regex=False).any():
            continue
        if not values.map(lambda v: TR_NUMBER.fullmatch(v) is not None).all():
            continue
        with_comma = values[values.str.contains(",", regex=False)]
        if with_comma.map(lambda v: AMBIGUOUS_COMMA.fullmatch(v) is not None).all():
            warnings.append(f"Column '{col}': kept as text because a value like {with_comma.iloc[0]} could mean a "
                            "thousands separator or a decimal comma. Fix it in the file if it should be a number.")
            continue
        text = df[col].astype("string").str.strip()
        df[col] = pd.to_numeric(text.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
                                .replace("", pd.NA), errors="raise").astype("float64")
        example = values.iloc[0]
        notes.append(f"Column '{col}': read numbers with a decimal comma ({example} -> {df[col][values.index[0]]:.15g}).")
    return df, notes, warnings


# "2.500" or "1.250.000": a dot followed by exactly three digits, as many times as needed. The first group does not
# start with 0, so "0.500" stays a decimal.
THOUSANDS_DOT = re.compile(r"[+-]?[1-9]\d{0,2}(?:\.\d{3})+", re.ASCII)
PLAIN_INTEGER = re.compile(r"[+-]?\d+", re.ASCII)


def thousands_dot_columns(df: pd.DataFrame, raw: pd.DataFrame, turkish: bool) -> tuple[pd.DataFrame, list[str], list[str]]:
    """pandas reads "2.500" as 2.5 and leaves "1.250.000" as text. In a column where every value is a whole number
    and at least one is written with thousands dots, that reading is probably wrong. If the file is known to be
    Turkish (another column used a decimal comma), the column is read again as whole numbers; otherwise it is left
    as it is, with a warning. Returns (df, notes, warnings)."""
    notes, warnings = [], []
    for col in df.columns:
        if col not in raw.columns or is_bool_dtype(df[col]) or is_integer_dtype(df[col]):
            continue
        written = raw[col].fillna("").astype(str).str.strip()
        filled = written[written != ""]
        dotted = filled[filled.map(lambda v: THOUSANDS_DOT.fullmatch(v) is not None)]
        if not len(dotted) or not filled.map(lambda v: THOUSANDS_DOT.fullmatch(v) is not None
                                             or PLAIN_INTEGER.fullmatch(v) is not None).all():
            continue
        example, shown = dotted.iloc[0], df[col][dotted.index[0]]
        read_as = f"{shown:.15g}" if is_numeric_dtype(df[col]) else "text"
        if turkish:
            try:
                df[col] = pd.to_numeric(written.str.replace(".", "", regex=False).replace("", pd.NA)).astype("Int64")
            except (OverflowError, TypeError, ValueError):
                warnings.append(f"Column '{col}': has thousands dots ({example}) but a value is too large for a "
                                f"whole-number column, so it was kept as read ({read_as}).")
                continue
            notes.append(f"Column '{col}': dots read as thousands separators ({example} -> {df[col][dotted.index[0]]}), "
                         "because the file uses decimal commas.")
        else:
            warnings.append(f"Column '{col}': {example} was read as {read_as}. If the dot is a thousands separator, "
                            "fix the file (for example remove the dots) and upload it again.")
    return df, notes, warnings


def _read_csv(data: bytes) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Returns (parsed, raw_text, notes). raw_text keeps every cell as written.
    Blank lines inside the data become blank rows, so row numbers match the file (header = row 1)."""
    text, enc = _decode_csv(data)
    notes = [f"Decoded as {enc}."]
    lines = text.splitlines()
    leading = 0
    while lines and not lines[0].strip():          # blank lines before the header are not data
        lines.pop(0)
        leading += 1
    while lines and not lines[-1].strip():         # neither are blank lines at the end
        lines.pop()
    if leading:
        notes.append(f"Ignored {leading} blank line(s) before the header; row numbers count the header as row 1.")
    text = "\n".join(line if line.strip() else "" for line in lines) + "\n"   # "   " lines are blank too

    def read(**kwargs) -> pd.DataFrame:
        try:
            # sep=None makes pandas sniff the delimiter (handles ';' used in Turkish locales)
            return pd.read_csv(io.StringIO(text), sep=None, engine="python", **kwargs)
        except (pd.errors.ParserError, csv.Error):
            notes.append("Delimiter detection failed; assumed comma.")
            return pd.read_csv(io.StringIO(text), **kwargs)

    # Every line is read, so a blank line inside the data is a blank row and row numbers match the file.
    parsed = read(skip_blank_lines=False)
    raw = read(dtype=str, keep_default_na=False, skip_blank_lines=False)       # every cell, as written
    for col in parsed.columns:
        if not (parsed[col].isna().any() and parsed[col].notna().any()):
            continue                               # no blanks: pandas' own type is already right
        # A blank makes pandas store 1, 2, 3 as 1.0, NaN, 3.0. Decide from the TEXT instead: whole numbers
        # written without a decimal point become nullable Int64, and True/False becomes nullable boolean.
        written = raw[col].fillna("").astype(str).str.strip()
        written = written[written != ""]
        if is_numeric_dtype(parsed[col]) and written.str.fullmatch(r"[+-]?\d+").all():
            parsed[col] = parsed[col].astype("Int64")
        elif written.str.fullmatch(r"(?i)true|false").all():
            parsed[col] = parsed[col].astype("boolean")
    return parsed, raw, notes


WHOLE_NUMBER = re.compile(r"[+-]?\d+", re.ASCII)


def _is_blank(v) -> bool:
    return (isinstance(v, str) and not v.strip()) or (not isinstance(v, str) and pd.isna(v))


def huge_whole_number_columns(df: pd.DataFrame, raw: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """A whole-number column with a value outside the int64 range would come back from DuckDB as a rounded
    float. Keep such a column as text, digit for digit, and say so. Returns (df, warnings)."""
    warnings = []
    for col in df.columns:
        if col not in raw.columns:
            continue
        numbers = []
        for v in raw[col]:
            if _is_blank(v):
                continue
            if isinstance(v, int) and not isinstance(v, bool):
                numbers.append(v)
            elif isinstance(v, str) and WHOLE_NUMBER.fullmatch(v.strip()):
                numbers.append(int(v.strip()))
            else:
                break
        else:
            if numbers and any(not -2**63 <= n < 2**63 for n in numbers):
                df[col] = pd.Series([pd.NA if _is_blank(v) else str(v).strip() for v in raw[col]],
                                    index=df.index, dtype="object")
                warnings.append(f"'{col}': a whole number is too large for a number column (more than 19 digits), "
                                "so the column is kept as text to keep every digit.")
    return df, warnings


def excel_nullable_types(df: pd.DataFrame, raw: pd.DataFrame) -> pd.DataFrame:
    """A blank cell makes pandas store an Excel column of whole numbers as 1.0, NaN, 3.0, and TRUE/FALSE as 1.0/0.0.
    The raw read keeps each cell's own type, so decide from it: only whole-number cells -> nullable Int64, only
    TRUE/FALSE cells -> nullable boolean. A column with a text or decimal cell keeps pandas' type."""
    for col in df.columns:
        if col not in raw.columns or not (df[col].isna().any() and df[col].notna().any()):
            continue
        cells = [v for v in raw[col] if not (isinstance(v, str) and v.strip() == "") and not pd.isna(v)]
        if cells and all(isinstance(v, bool) for v in cells):
            df[col] = df[col].astype("boolean")
        elif cells and all(isinstance(v, int) and not isinstance(v, bool) and -2**63 <= v < 2**63 for v in cells):
            # values from the raw cells; one outside the Int64 range keeps the column as pandas read it
            df[col] = pd.array([v if isinstance(v, int) else pd.NA for v in raw[col]], dtype="Int64")
    return df


def restore_true_false(df: pd.DataFrame, raw: pd.DataFrame) -> pd.DataFrame:
    """pandas reads the cells 1, 0, TRUE, 5 as the numbers 1, 0, 1, 5. Put the cells of such a column back as they
    are in the file, so that mixed_columns() sees them. Cells that pandas read as blank stay blank."""
    for col in df.columns:
        if col not in raw.columns or not is_numeric_dtype(df[col]) or is_bool_dtype(df[col]):
            continue
        is_true_false = raw[col].map(lambda v: isinstance(v, (bool, np.bool_)))
        if is_true_false.any() and not is_true_false[df[col].notna()].all():
            df[col] = raw[col].astype(object).where(df[col].notna(), None)
    return df


def _cell_kind(v) -> str:
    if isinstance(v, (bool, np.bool_)):
        return "TRUE/FALSE"
    if isinstance(v, numbers.Number):
        return "number"
    if isinstance(v, dt.date):                            # datetime and Timestamp are dates too
        return "date"
    if isinstance(v, dt.time):
        return "time"
    if isinstance(v, dt.timedelta):
        return "duration"
    return "text"


def _cell_text(v) -> str:
    """The cell as text, close to what Excel shows: 2 (not 2.0), TRUE, 2026-01-01 (no 00:00:00)."""
    if isinstance(v, (bool, np.bool_)):
        return str(v).upper()
    if isinstance(v, dt.timedelta):                       # 30:00:00, not "1 day, 6:00:00"
        seconds = round(v.total_seconds())
        sign, seconds = "-" if seconds < 0 else "", abs(seconds)
        return f"{sign}{seconds // 3600}:{seconds % 3600 // 60:02}:{seconds % 60:02}"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, dt.datetime) and v.time() == dt.time():
        return v.date().isoformat()
    return str(v)


def mixed_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """An Excel column can hold numbers, dates and text at the same time; a database column cannot. DuckDB guesses
    the type from a sample, so it refuses the file when an odd cell is outside it. Keep such a column as text and
    name the odd cells. Returns (df, warnings)."""
    warnings = []
    for col in df.columns:
        if df[col].dtype != object:
            continue
        kinds = df[col].map(_cell_kind, na_action="ignore")
        counts = kinds.value_counts()
        if len(counts) < 2:
            continue
        odd = np.flatnonzero((kinds.notna() & (kinds != counts.index[0])).to_numpy())
        rows = ", ".join(str(p + 2) for p in odd[:5]) + (", ..." if len(odd) > 5 else "")
        df[col] = pd.Series([pd.NA if pd.isna(v) else _cell_text(v) for v in df[col]], index=df.index, dtype="object")
        examples = ", ".join(repr(v) if v.strip() else "a cell with only spaces"
                             for v in pd.unique(df[col].iloc[odd])[:3])
        found = ", ".join(f"{n:,} {k}" + ("s" if n > 1 and k in ("number", "date", "time", "duration") else "") for k, n in counts.items())
        warnings.append(f"Column '{col}': kept as text because its cells are of different kinds ({found}). Look at "
                        f"row {rows}: {examples}. If this should be a number or date column, fix those cells in the "
                        "file and upload it again.")
    return df, warnings


def blank_rows(df: pd.DataFrame, raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Drop completely blank rows at the END (they are not data) and keep blank rows in between, so that row
    numbers still match the file (header = row 1). Returns (df, raw, warnings) with a warning for the kept ones."""
    blank = df.isna().all(axis=1).to_numpy()
    filled = np.flatnonzero(~blank)
    end = filled[-1] + 1 if len(filled) else 0
    df, raw, blank = df.iloc[:end], raw.iloc[:end], blank[:end]
    if not blank.any():
        return df, raw, []
    positions = np.flatnonzero(blank)
    rows = ", ".join(str(p + 2) for p in positions[:5]) + (", ..." if len(positions) > 5 else "")
    return df, raw, [f"{len(positions)} completely blank row(s) (row {rows}). They are kept so that row numbers "
                     "match the file; drop them in Duplicates or Missing if they are not data."]


def ingest_file(filename: str, data: bytes) -> list[IngestedTable]:
    """Validate and parse one uploaded file. CSV -> 1 table, Excel -> 1 table per non-empty sheet."""
    ext = Path(filename).suffix.lower()
    if ext not in config.ALLOWED_EXTENSIONS:
        raise IngestionError(
            f"{filename}: unsupported type {ext or '(none)'}. "
            f"Allowed: {', '.join(sorted(config.ALLOWED_EXTENSIONS))}."
        )
    if len(data) == 0:
        raise IngestionError(f"{filename}: file is empty.")
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise IngestionError(f"{filename}: larger than {config.MAX_UPLOAD_MB} MB.")

    stem = sanitize_identifier(Path(filename).stem)
    tables: list[IngestedTable] = []

    try:
        if ext == ".csv":
            df, raw, notes = _read_csv(data)
            frames = [(None, df, raw, notes, False)]
        else:
            book = pd.ExcelFile(io.BytesIO(data), engine="openpyxl")   # open the workbook once, parse it twice
            sheets = pd.read_excel(book, sheet_name=None)
            raws = pd.read_excel(book, sheet_name=None, dtype=object, keep_default_na=False)
            frames = [(name, df, raws[name], [], True) for name, df in sheets.items()]
    except IngestionError:
        raise
    except Exception as exc:  # pandas/openpyxl raise many types for corrupt files
        raise IngestionError(f"{filename}: could not be read ({exc}).") from exc

    for sheet, df, raw, notes, check_converted in frames:
        if df.empty and len(df.columns) == 0:
            continue  # blank sheet
        df, raw, blank_warnings = blank_rows(df, raw)
        if check_converted:
            df = restore_true_false(df, raw)
        warnings = blank_warnings + silent_change_warnings(df, raw, check_converted)  # BEFORE renaming columns
        if check_converted:                       # Excel
            df = excel_nullable_types(df, raw)
        df, huge_warnings = huge_whole_number_columns(df, raw)
        warnings += huge_warnings
        if check_converted:
            df, mixed_warnings = mixed_columns(df)
            warnings += mixed_warnings
        if ext == ".csv":
            df, comma_notes, comma_warnings = decimal_comma_columns(df)
            df, dot_notes, dot_warnings = thousands_dot_columns(df, raw, turkish=bool(comma_notes))
            notes, warnings = notes + comma_notes + dot_notes, warnings + comma_warnings + dot_warnings
        df = df.copy()
        df.columns, col_notes = make_columns_unique(df.columns)
        name = stem if sheet is None or len(frames) == 1 else f"{stem}_{sanitize_identifier(sheet, 'sheet')}"
        tables.append(IngestedTable(name, df, filename, sheet, notes + col_notes, warnings))

    if not tables:
        raise IngestionError(f"{filename}: no data found.")
    return tables
