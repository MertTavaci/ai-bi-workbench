"""Turn uploaded bytes into pandas DataFrames.

Deliberately knows nothing about Streamlit or DuckDB: it takes
(filename, bytes) and returns DataFrames. That keeps it unit-testable.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

import config


class IngestionError(Exception):
    """Raised for any user-facing upload problem (bad type, empty file, ...)."""


@dataclass
class IngestedTable:
    table_name: str          # sanitized, SQL-safe suggestion (uniqueness is the DB's job)
    df: pd.DataFrame
    source_file: str
    sheet_name: str | None = None
    notes: list[str] = field(default_factory=list)  # anything we changed or guessed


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


def _decode_csv(data: bytes) -> tuple[str, str]:
    for enc in config.CSV_ENCODINGS:
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise IngestionError("Could not decode the CSV with any supported encoding.")


def _read_csv(data: bytes) -> tuple[pd.DataFrame, list[str]]:
    text, enc = _decode_csv(data)
    notes = [f"Decoded as {enc}."]
    try:
        # sep=None makes pandas sniff the delimiter (handles ';' used in Turkish locales)
        df = pd.read_csv(io.StringIO(text), sep=None, engine="python")
    except (pd.errors.ParserError, csv.Error):
        df = pd.read_csv(io.StringIO(text))
        notes.append("Delimiter detection failed; assumed comma.")
    return df, notes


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
            df, notes = _read_csv(data)
            frames = [(None, df, notes)]
        else:
            sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, engine="openpyxl")
            frames = [(name, df, []) for name, df in sheets.items()]
    except IngestionError:
        raise
    except Exception as exc:  # pandas/openpyxl raise many types for corrupt files
        raise IngestionError(f"{filename}: could not be read ({exc}).") from exc

    for sheet, df, notes in frames:
        if df.empty and len(df.columns) == 0:
            continue  # blank sheet
        df = df.copy()
        df.columns, col_notes = make_columns_unique(df.columns)
        name = stem if sheet is None or len(frames) == 1 else f"{stem}_{sanitize_identifier(sheet, 'sheet')}"
        tables.append(IngestedTable(name, df, filename, sheet, notes + col_notes))

    if not tables:
        raise IngestionError(f"{filename}: no data found.")
    return tables
