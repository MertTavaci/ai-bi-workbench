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
