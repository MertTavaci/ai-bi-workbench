import pandas as pd
import pytest

from modules import sql_engine
from modules.database_manager import DatabaseManager


@pytest.fixture
def db():
    d = DatabaseManager(":memory:")
    df = pd.DataFrame({"Şehir": ["a", "b", "a"], "Memnuniyet (1-5)": [4.0, None, 2.0]})
    d.load_dataframe(df, "survey", "s.csv")
    yield d
    d.close()


def test_views_use_friendly_column_names(db):
    m = db.refresh_sql_views()
    assert list(m["sql_column"]) == ["sehir", "memnuniyet_1_5"]
    assert list(m["original_column"]) == ["Şehir", "Memnuniyet (1-5)"]
    assert set(m["view"]) == {"survey"}


def test_average_ignores_blank_cells(db):
    r = sql_engine.run_user_query(db, "SELECT AVG(memnuniyet_1_5) AS m, COUNT(*) AS n FROM survey")
    assert r.error is None
    assert r.df.loc[0, "m"] == 3.0 and r.df.loc[0, "n"] == 3      # 4 and 2 averaged; the blank is left out


def test_write_statements_are_blocked_and_data_survives(db):
    for sql in ["DELETE FROM survey", "DROP TABLE survey", "UPDATE survey SET sehir = 'x'"]:
        r = sql_engine.run_user_query(db, sql)
        assert r.error and r.df is None
    assert len(db.get_table("survey")) == 3


def test_manager_guard_rejects_non_select_even_without_the_validator(db):
    db.refresh_sql_views()
    with pytest.raises(ValueError):
        db.run_select("DROP VIEW survey")


def test_cleaned_copy_is_what_the_view_reads(db):
    cleaned = pd.DataFrame({"Şehir": ["a", "b", "a"], "Memnuniyet (1-5)": [4.0, None, None]})
    db.save_cleaned("survey", cleaned, pd.DataFrame())
    m = db.refresh_sql_views()
    assert set(m["view"]) == {"survey", "survey_original"}
    assert sql_engine.run_user_query(db, "SELECT AVG(memnuniyet_1_5) AS m FROM survey").df.loc[0, "m"] == 4.0
    assert sql_engine.run_user_query(db, "SELECT AVG(memnuniyet_1_5) AS m FROM survey_original").df.loc[0, "m"] == 3.0


def test_deleted_dataset_disappears_from_sql(db):
    db.refresh_sql_views()
    db.delete_dataset("survey")
    assert db.refresh_sql_views().empty
    assert sql_engine.run_user_query(db, "SELECT * FROM survey").error


def test_result_is_truncated_at_the_row_limit(db):
    db.load_dataframe(pd.DataFrame({"n": range(1500)}), "big", "big.csv")
    r = sql_engine.run_user_query(db, "SELECT * FROM big")
    assert len(r.df) == 1000 and r.truncated


def test_history_and_saved_queries(db):
    sql_engine.run_user_query(db, "SELECT 1 AS one")
    sql_engine.run_user_query(db, "SELECT * FROM nope")
    h = db.list_history(10)
    assert list(h["succeeded"]) == [False, True]                 # newest first
    db.save_query("first", "SELECT 1")
    db.save_query("first", "SELECT 2")                           # same name replaces
    s = db.list_saved_queries()
    assert len(s) == 1 and s.loc[0, "sql_text"] == "SELECT 2"
    db.delete_saved_query("first")
    assert db.list_saved_queries().empty
