import pandas as pd
import pytest

from modules.database_manager import DatabaseManager, quote_ident


@pytest.fixture
def db():
    d = DatabaseManager(":memory:")
    yield d
    d.close()


def test_load_and_read_back(db):
    df = pd.DataFrame({"id": [1, 2], "name": ["a", "b"]})
    name = db.load_dataframe(df, "sales", "sales.csv")
    assert name == "sales"
    assert db.get_table("sales").shape == (2, 2)
    assert db.list_datasets().loc[0, "row_count"] == 2


def test_name_collision_gets_suffix(db):
    df = pd.DataFrame({"a": [1]})
    assert db.load_dataframe(df, "t", "a.csv") == "t"
    assert db.load_dataframe(df, "t", "b.csv") == "t_2"


def test_unknown_table_rejected(db):
    with pytest.raises(KeyError):
        db.get_table("x; DROP TABLE y")


def test_delete_removes_table_and_catalog_row(db):
    db.load_dataframe(pd.DataFrame({"a": [1]}), "t", "a.csv")
    db.delete_dataset("t")
    assert not db.table_exists("t") and db.list_datasets().empty


def test_quote_ident_escapes_quotes():
    assert quote_ident('we"ird') == '"we""ird"'


def test_bin_hides_and_restore_brings_back(db):
    db.load_dataframe(pd.DataFrame({"a": [1]}), "t", "a.csv")
    db.move_to_bin("t")
    assert db.list_datasets().empty
    assert list(db.list_bin()["table_name"]) == ["t"]
    assert db.table_exists("t")            # data is still there
    db.restore("t")
    assert list(db.list_datasets()["table_name"]) == ["t"] and db.list_bin().empty


def test_permanent_delete_from_bin_removes_everything(db):
    db.load_dataframe(pd.DataFrame({"a": [1]}), "t", "a.csv")
    db.move_to_bin("t")
    db.delete_dataset("t")
    assert not db.table_exists("t") and db.list_bin().empty and db.list_datasets().empty


def test_bin_rejects_unknown_and_double_bin(db):
    with pytest.raises(KeyError):
        db.move_to_bin("nope")
    db.load_dataframe(pd.DataFrame({"a": [1]}), "t", "a.csv")
    db.move_to_bin("t")
    with pytest.raises(KeyError):
        db.move_to_bin("t")
    with pytest.raises(KeyError):
        db.restore("nope")


def test_cleaned_copy_roundtrip_and_cascade_delete(db):
    raw = pd.DataFrame({"city": ["a ", "a"]})
    db.load_dataframe(raw, "t", "t.csv")
    cleaned = pd.DataFrame({"city": ["a", "a"]})
    log = pd.DataFrame([{"column_name": "city", "old_value": "a ", "new_value": "a", "rows_affected": 1}])
    db.save_cleaned("t", cleaned, log)
    assert db.has_cleaned("t")
    assert db.get_cleaned("t")["city"].tolist() == ["a", "a"]
    assert db.get_table("t")["city"].tolist() == ["a ", "a"]       # raw untouched
    assert db.list_transformations("t").loc[0, "rows_affected"] == 1
    db.delete_dataset("t")
    assert not db.has_cleaned("t") and db.list_transformations("t").empty


def test_cleaned_rebuild_replaces_old_log(db):
    db.load_dataframe(pd.DataFrame({"c": ["x "]}), "t", "t.csv")
    log = pd.DataFrame([{"column_name": "c", "old_value": "x ", "new_value": "x", "rows_affected": 1}])
    db.save_cleaned("t", pd.DataFrame({"c": ["x"]}), log)
    db.save_cleaned("t", pd.DataFrame({"c": ["x"]}), log)
    assert len(db.list_transformations("t")) == 1


def test_decision_log_columns_roundtrip(db):
    db.load_dataframe(pd.DataFrame({"sat": [4.0, 99.0]}), "t", "t.csv")
    log = pd.DataFrame([{"action": "rule_blank", "column_name": "sat", "excel_row": 3,
                         "old_value": "99.0", "new_value": None, "rows_affected": 1}])
    db.save_cleaned("t", pd.DataFrame({"sat": [4.0, None]}), log)
    out = db.list_transformations("t")
    assert out.loc[0, "action"] == "rule_blank" and out.loc[0, "excel_row"] == 3


def test_rules_are_saved_per_table_and_deleted_with_it(db):
    df = pd.DataFrame({"x": [1], "y": ["a"]})
    db.load_dataframe(df, "a", "a.csv")
    db.load_dataframe(df, "b", "b.csv")
    rules = {"x": {"type": "range", "min": 1, "max": 5}, "y": {"type": "allowed", "values": ["Evet", "Hayır"]}}
    db.save_rules("a", rules)
    assert db.get_rules("a") == rules and db.get_rules("b") == {}
    db.save_rules("a", {"x": {"type": "range", "min": 0, "max": 10}})        # saving replaces the old set
    assert db.get_rules("a") == {"x": {"type": "range", "min": 0, "max": 10}}
    db.delete_dataset("a")
    assert db.get_rules("a") == {}


def test_a_database_held_by_another_process_gives_a_clear_error(tmp_path):
    """Two app windows: the second process cannot open the DuckDB file. It must raise DatabaseLocked, not crash."""
    import subprocess
    import sys

    from modules.database_manager import DatabaseLocked

    path = tmp_path / "held.duckdb"
    holder = subprocess.Popen(
        [sys.executable, "-c", f"import duckdb, sys; c = duckdb.connect({str(path)!r}); print('ready', flush=True); "
                               "sys.stdin.read()"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "ready"
        with pytest.raises(DatabaseLocked) as err:
            DatabaseManager(path)
        assert "another" in str(err.value) and str(path) in str(err.value)
    finally:
        holder.stdin.close()
        holder.wait(timeout=10)
