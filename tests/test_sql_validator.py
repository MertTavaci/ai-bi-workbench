import pytest

from modules.sql_validator import validate_sql

ALLOWED = {"survey", "survey_original"}


@pytest.mark.parametrize("sql", [
    "SELECT * FROM survey",
    "SELECT 1",
    "select sehir, avg(memnuniyet_1_5) from survey group by sehir order by 2 desc;",
    "WITH s AS (SELECT * FROM survey) SELECT count(*) FROM s",
    "SELECT a.x FROM survey a JOIN survey_original b ON a.x = b.x",
    "SELECT * FROM survey WHERE x IN (SELECT x FROM survey_original)",
    "SELECT * FROM survey -- a comment\nLIMIT 5",
    "SELECT x FROM survey UNION ALL SELECT x FROM survey_original",
])
def test_accepts_read_only_queries(sql):
    result = validate_sql(sql, ALLOWED)
    assert result.ok, result.error


@pytest.mark.parametrize("sql", [
    "DROP TABLE survey",
    "DELETE FROM survey",
    "DELETE FROM survey WHERE x = 1",
    "UPDATE survey SET x = 1",
    "INSERT INTO survey VALUES (1)",
    "ALTER TABLE survey ADD COLUMN y INT",
    "CREATE TABLE t AS SELECT * FROM survey",
    "TRUNCATE TABLE survey",
    "COPY survey TO 'out.csv'",
    "PRAGMA database_list",
    "ATTACH 'other.db'",
    "SELECT 1; DROP TABLE survey",
    "SELECT 1; SELECT 2",
])
def test_rejects_anything_that_is_not_one_select(sql):
    assert not validate_sql(sql, ALLOWED).ok


@pytest.mark.parametrize("sql", [
    "SELECT * FROM read_csv('C:/secret.csv')",
    "SELECT * FROM read_parquet('x.parquet')",
    "SELECT * FROM 'file.csv'",
    "SELECT * FROM glob('*')",
])
def test_rejects_file_access(sql):
    assert not validate_sql(sql, ALLOWED).ok


@pytest.mark.parametrize("sql", [
    "SELECT * FROM other_table",
    "SELECT * FROM raw.survey",
    "SELECT * FROM meta.datasets",
    "SELECT * FROM survey WHERE x IN (SELECT x FROM hidden)",
])
def test_rejects_unknown_or_prefixed_tables(sql):
    assert not validate_sql(sql, ALLOWED).ok


def test_empty_and_broken_sql_give_a_message_not_a_crash():
    for sql in ["", "   ", "SELEC * FRM survey", "SELECT * FROM"]:
        r = validate_sql(sql, ALLOWED)
        assert not r.ok and r.error


def test_unknown_table_message_lists_available_tables():
    r = validate_sql("SELECT * FROM nope", ALLOWED)
    assert "survey" in r.error
