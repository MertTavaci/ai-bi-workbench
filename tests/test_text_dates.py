"""BL-053: dates stored as text are found, read in the right order and only converted on approval."""
import datetime as dt

import pandas as pd
import pytest

from modules import data_cleaning as clean
from modules import text_dates as td
from modules.database_manager import DatabaseManager

D, M = td.DAY_FIRST, td.MONTH_FIRST


def _find(values):
    found = td.find_text_dates(pd.DataFrame({"Tarih": pd.Series(values, dtype="object")}))
    return found[0] if found else None


@pytest.mark.parametrize("text, order, expected", [
    ("15.01.2026", D, (2026, 1, 15)), ("03.04.2026", D, (2026, 4, 3)), ("03/04/2026", M, (2026, 3, 4)),
    (" 5-1-2026 ", D, (2026, 1, 5)), ("2026-01-15", M, (2026, 1, 15)), ("2026/1/5", D, (2026, 1, 5)),
    ("15 Ocak 2026", M, (2026, 1, 15)), ("1 ŞUBAT 2026", D, (2026, 2, 1)), ("3 KASIM 2026", D, (2026, 11, 3)),
    ("3 Kas. 2026", D, (2026, 11, 3)), ("29 Ağu 2026", D, (2026, 8, 29)), ("10 Aralık 2026", D, (2026, 12, 10)),
    ("15-Jan-2026", D, (2026, 1, 15)), ("Jan 15, 2026", D, (2026, 1, 15)),
    ("15.01.2026 14:30", D, (2026, 1, 15, 14, 30)), ("2026-01-15T08:05:09", D, (2026, 1, 15, 8, 5, 9)),
])
def test_formats(text, order, expected):
    assert td.read_date(text, order) == dt.datetime(*expected)


@pytest.mark.parametrize("text", ["31.02.2026", "15.13.2026", "yok", "", "15.01.0206", "15.01.26", "15.01/2026",
                                  "15 Foo 2026", "1.2.3", "15.01.2026 25:00", "29.02.2025", "١٥.٠١.٢٠٢٦"])
def test_what_is_not_a_date_is_not_read(text):
    assert td.read_date(text, D) is None


@pytest.mark.parametrize("values, order", [
    (["03.04.2026", "15.01.2026"], D), (["03/04/2026", "01/15/2026"], M), (["03.04.2026", "05.06.2026"], "either"),
    (["15.01.2026", "01/15/2026"], "mixed"), (["15 Ocak 2026", "3 Mart 2026"], "any"), (["05.05.2026"], "any"),
])
def test_the_order_is_only_said_when_a_value_proves_it(values, order):
    assert _find(values)["order"] == order


def test_which_columns_are_offered():
    assert _find(["2026-01-15", "2026-02-01"]) is None                       # already a date for the whole app
    assert _find(["Ankara", "İzmir"]) is None and _find([None, None]) is None and _find(["1.5", "2.5"]) is None
    assert _find(["15.01.2026"] * 8 + ["yok"] * 2)["filled"] == 10           # 80%
    assert _find(["15.01.2026"] * 7 + ["yok"] * 3) is None
    assert td.find_text_dates(pd.DataFrame({"n": [1, 2], "d": pd.to_datetime(["2026-01-01", "2026-01-02"])})) == []


def test_day_and_month_swapped_by_excel():
    real = [f"2026-{m:02}-{d:02}" for m, d in [(3, 4), (5, 1), (7, 2), (9, 12), (1, 11)]]
    text = ["15/01/2026", "28/02/2026", "13/03/2026", "30/04/2026"]
    assert _find(real + text)["maybe_swapped"]
    assert not _find(real + text + ["2026-01-20"])["maybe_swapped"]          # a real date with a day above 12
    assert not _find(real + text + ["03/04/2026"])["maybe_swapped"]          # Excel would have converted this one
    assert not _find(real[:2] + text)["maybe_swapped"]                       # too few to say


def test_convert_log_and_replay():
    df = pd.DataFrame({"Tarih": ["15.01.2026", "03.04.2026", "31.02.2026", None, "yok"], "n": range(5)})
    ops = [{"op": "missing_fill", "row": 5, "column": "Tarih", "value": "20.05.2026"},
           {"op": "text_to_date", "column": "Tarih", "value": D}, {"op": "rule_drop", "row": 6, "column": "n"}]
    cleaned, log = clean.apply_operations(df, ops)
    assert list(cleaned["Tarih"].dt.strftime("%Y-%m-%d").fillna("")) == ["2026-01-15", "2026-04-03", "", "2026-05-20"]
    assert df["Tarih"][0] == "15.01.2026"                                    # the original is not changed
    assert set(log.loc[log["action"] == "date_blank", "old_value"]) == {"31.02.2026", "yok"}
    db = DatabaseManager(":memory:")
    name = db.load_dataframe(df, "t", "t.csv")
    db.save_cleaned(name, cleaned, log)
    again, _ = clean.apply_operations(db.get_table(name), clean.ops_from_log(db.list_transformations(name)))
    pd.testing.assert_frame_equal(again, cleaned, check_dtype=False)
    db.refresh_sql_views()
    assert db.run_select("SELECT month(tarih) AS m FROM t WHERE tarih IS NOT NULL ORDER BY 1")[0]["m"].tolist() == [1, 4, 5]


def test_a_column_that_is_blank_everywhere_can_be_replayed():
    cleaned, _ = clean.apply_operations(pd.DataFrame({"d": ["yok", None]}), [{"op": "text_to_date", "column": "d", "value": D}])
    assert cleaned["d"].isna().all() and cleaned["d"].dtype.kind == "M"
