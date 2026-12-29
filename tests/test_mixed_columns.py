"""BL-040: Excel columns whose cells are of different kinds are loaded as text, with a warning."""
import datetime as dt
import io

import openpyxl
import pandas as pd
import pytest

from modules.data_ingestion import ingest_file
from modules.database_manager import DatabaseManager

T = pd.Timestamp


def _load(values, column="Puan"):
    buffer = io.BytesIO()
    book = openpyxl.Workbook()                    # not DataFrame.to_excel: it writes times as text
    book.active.append(["id", column])
    for i, value in enumerate(values):
        book.active.append([i, value])
    book.save(buffer)
    table = ingest_file("karisik.xlsx", buffer.getvalue())[0]
    db = DatabaseManager(":memory:")
    stored = db.get_table(db.load_dataframe(table.df, table.table_name, table.source_file))[column]
    return stored, table.warnings


def test_numbers_and_text_in_a_long_column():
    stored, warnings = _load(list(range(3000)) + [2.5, "yok"])          # DuckDB refused this column
    assert stored.tolist()[:2] == ["0", "1"] and stored.tolist()[-2:] == ["2.5", "yok"]
    assert len(warnings) == 1
    assert "'Puan'" in warnings[0] and "3,001 numbers, 1 text" in warnings[0]
    assert "row 3003" in warnings[0] and "yok" in warnings[0]           # Excel row of the odd cell


def test_dates_and_a_number():
    stored, warnings = _load([T("2026-01-01"), 5, T("2026-01-03 14:30")], "Tarih")
    assert stored.tolist() == ["2026-01-01", "5", "2026-01-03 14:30:00"]
    assert "2 dates, 1 number" in warnings[0] and "row 3" in warnings[0]


@pytest.mark.parametrize("values, expected", [
    ([1, None, "yok", 3], ["1", None, "yok", "3"]),                     # a blank stays blank
    ([True, "belki", False], ["TRUE", "belki", "FALSE"]),
    ([1.5, "1,5", 2.0], ["1.5", "1,5", "2"]),
])
def test_small_mixed_columns(values, expected):
    stored, warnings = _load(values)
    assert [None if pd.isna(v) else v for v in stored] == expected
    assert len(warnings) == 1 and "different kinds" in warnings[0]


@pytest.mark.parametrize("values", [
    [1, 2, None], [1, 2.5, 3], ["a", None, "b"], [T("2026-01-01"), None, T("2026-01-02")], [True, None, False],
])
def test_columns_of_one_kind_are_left_alone(values):
    assert _load(values)[1] == []


@pytest.mark.parametrize("values, expected, found", [
    ([T("2026-01-01"), T("2026-01-02"), dt.time(9, 30)], ["2026-01-01", "2026-01-02", "09:30:00"], "2 dates, 1 time"),
    ([dt.timedelta(hours=30), dt.timedelta(minutes=90), "yok"], ["30:00:00", "1:30:00", "yok"], "2 durations, 1 text"),
    ([123456789012345, 5, "x"], ["123456789012345", "5", "x"], "2 numbers, 1 text"),   # 15 digits: Excel's limit
])
def test_times_durations_and_long_numbers(values, expected, found):
    stored, warnings = _load(values)
    assert stored.tolist() == expected and found in warnings[0]


def test_a_cell_with_only_spaces_is_described():
    stored, warnings = _load([1, 2, " ", 4])
    assert stored.tolist() == ["1", "2", " ", "4"] and "row 4: a cell with only spaces" in warnings[0]


# ---------- BL-041: pandas turned TRUE into 1 without a word ----------
@pytest.mark.parametrize("values, expected, found", [
    ([1, 0, True, 5], ["1", "0", "TRUE", "5"], "3 numbers, 1 TRUE/FALSE"),
    ([True, False, True, 1], ["TRUE", "FALSE", "TRUE", "1"], "3 TRUE/FALSE, 1 number"),
    ([2.5, None, False, 4], ["2.5", None, "FALSE", "4"], "2 numbers, 1 TRUE/FALSE"),
    ([1, "N/A", True, 3], ["1", None, "TRUE", "3"], "2 numbers, 1 TRUE/FALSE"),
])
def test_true_false_among_numbers_is_not_turned_into_a_number(values, expected, found):
    stored, warnings = _load(values)
    assert [None if pd.isna(v) else v for v in stored] == expected
    mixed = [w for w in warnings if "different kinds" in w]
    assert len(mixed) == 1 and found in mixed[0] and not any("converted to numbers" in w for w in warnings)


def test_a_number_stored_as_text_next_to_true_is_not_reported_as_converted():
    stored, warnings = _load([1, "5", True])
    assert stored.tolist() == ["1", "5", "TRUE"]
    assert len(warnings) == 1 and "different kinds" in warnings[0]


def test_one_true_in_a_long_number_column():
    stored, warnings = _load([*range(3000), True])
    assert stored.iloc[-1] == "TRUE" and "row 3002: 'TRUE'" in warnings[0]
