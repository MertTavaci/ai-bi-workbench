import pandas as pd

from modules import data_cleaning as c


def sample():
    return pd.DataFrame({"city": ["Antalya", "Antalya ", "Antalya", "İstanbul", "ISTANBUL ", "istanbul", "Bursa ", None]})


def test_groups_found_most_frequent_first():
    g = c.find_variant_groups(sample())
    assert len(g) == 2
    antalya = [x for x in g if x["variants"][0][0] == "Antalya"][0]
    assert antalya["variants"] == [("Antalya", 2), ("Antalya ", 1)]


def test_trim_only_excludes_values_already_in_a_group():
    df = sample()
    trims = c.find_trim_only(df, c.find_variant_groups(df))
    assert trims == [("city", "Bursa ", "Bursa", 1)]


def test_apply_fixes_returns_copy_and_log_and_keeps_original():
    df = sample()
    fixes = [{"column": "city", "old": "Antalya ", "new": "Antalya"},
             {"column": "city", "old": "ISTANBUL ", "new": "İstanbul"},
             {"column": "city", "old": "istanbul", "new": "İstanbul"}]
    cleaned, log = c.apply_fixes(df, fixes)
    assert df["city"].tolist()[1] == "Antalya "                 # original untouched
    assert cleaned["city"].tolist()[1] == "Antalya"
    assert cleaned["city"].isna().sum() == 1                     # blank stays blank
    assert log["rows_affected"].tolist() == [1, 1, 1]


def test_noop_fix_is_not_logged():
    _, log = c.apply_fixes(sample(), [{"column": "city", "old": "Bursa ", "new": "Bursa "}])
    assert log.empty


def _survey():
    return pd.DataFrame({"sat": [4.0, 99.0, 3.0, None], "rec": [7.0, 11.0, 5.0, 6.0], "city": ["a", "b", "c", "d"]})


def test_blank_replace_and_drop_use_excel_row_numbers():
    ops = [{"op": "rule_blank", "row": 3, "column": "sat"},                        # the 99 (pandas row 1)
           {"op": "rule_replace", "row": 3, "column": "rec", "value": "10"},       # the 11
           {"op": "missing_drop", "row": 5, "column": "sat"}]                      # the blank row
    df = _survey()
    cleaned, log = c.apply_operations(df, ops)
    assert df.loc[1, "sat"] == 99.0                                                # original untouched
    assert pd.isna(cleaned.loc[1, "sat"]) and cleaned.loc[1, "rec"] == 10.0
    assert len(cleaned) == 3 and cleaned["city"].tolist() == ["a", "b", "c"]
    assert sorted(log["action"]) == ["missing_drop", "rule_blank", "rule_replace"]
    assert log.loc[log["action"] == "rule_blank", "old_value"].iloc[0] == "99.0"


def test_ops_roundtrip_through_log_and_legacy_rows():
    ops = [{"op": "rule_blank", "row": 3, "column": "sat"},
           {"op": "rule_replace", "row": 3, "column": "rec", "value": "10"},
           {"op": "replace_text", "column": "city", "old": "a", "new": "A"}]
    _, log = c.apply_operations(_survey(), ops)
    back = c.ops_from_log(log)
    assert {o["op"] for o in back} == {"rule_blank", "rule_replace", "replace_text"}
    again, _ = c.apply_operations(_survey(), back)
    assert pd.isna(again.loc[1, "sat"]) and again.loc[0, "city"] == "A"
    legacy = pd.DataFrame([{"column_name": "city", "old_value": "a", "new_value": "A", "rows_affected": 1}])
    assert c.ops_from_log(legacy) == [{"op": "replace_text", "column": "city", "old": "a", "new": "A"}]


def test_integer_column_can_be_blanked_and_text_column_filled():
    df = pd.DataFrame({"n": [1, 2, 3], "t": ["x", None, "z"]})
    cleaned, _ = c.apply_operations(df, [{"op": "rule_blank", "row": 2, "column": "n"},
                                         {"op": "missing_fill", "row": 3, "column": "t", "value": "y"}])
    assert pd.isna(cleaned.loc[0, "n"]) and cleaned.loc[1, "t"] == "y"


def test_duplicate_groups_use_excel_rows_and_keep_first():
    df = pd.DataFrame({"id": ["R1", "R2", "R1", "R3", "R2", "R1"], "v": [1, 2, 1, 3, 2, 1]})
    groups = c.find_duplicate_groups(df)
    assert [g["rows"] for g in groups] == [[2, 4, 7], [3, 6]]       # pandas rows 0,2,5 and 1,4 (+2)
    ops = [{"op": "dup_drop", "row": r, "column": "(all columns)"} for g in groups for r in g["rows"][1:]]
    cleaned, log = c.apply_operations(df, ops)
    assert cleaned["id"].tolist() == ["R1", "R2", "R3"]
    assert len(log) == 3 and set(log["action"]) == {"dup_drop"}
    assert {o["row"] for o in c.ops_from_log(log)} == {4, 7, 6}


def test_no_duplicate_groups_on_clean_table():
    assert c.find_duplicate_groups(pd.DataFrame({"a": [1, 2, 3]})) == []


def test_blank_in_a_true_false_column_can_be_filled():
    df = pd.DataFrame({"ok": pd.array([True, None, False], dtype="boolean")})
    out, log = c.apply_operations(df, [{"op": "missing_fill", "row": 3, "column": "ok", "value": "False"}])
    assert str(out["ok"].dtype) == "boolean" and out["ok"].tolist() == [True, False, False]
    assert log["new_value"].tolist() == ["False"]


def test_true_false_column_accepts_only_true_or_false_and_never_guesses():
    df = pd.DataFrame({"ok": pd.array([True, None, False], dtype="boolean")})
    out, _ = c.apply_operations(df, [{"op": "rule_replace", "row": 2, "column": "ok", "value": "True"}])
    assert out["ok"].tolist()[0] is True
    import pytest
    with pytest.raises(ValueError):
        c.apply_operations(df, [{"op": "rule_replace", "row": 2, "column": "ok", "value": "Evet"}])


def test_true_false_fill_survives_saving_and_replaying_the_log():
    from modules.database_manager import DatabaseManager
    db = DatabaseManager(":memory:")
    name = db.load_dataframe(pd.DataFrame({"ok": pd.array([True, None, False], dtype="boolean")}), "t", "t.xlsx")
    ops = [{"op": "missing_fill", "row": 3, "column": "ok", "value": "True"}]
    cleaned, log = c.apply_operations(db.get_table(name), ops)
    db.save_cleaned(name, cleaned, log)
    replayed, _ = c.apply_operations(db.get_table(name), c.ops_from_log(db.list_transformations(name)))
    assert replayed["ok"].tolist() == [True, True, False]
    assert pd.api.types.is_bool_dtype(db.get_cleaned(name)["ok"])          # stored as BOOLEAN, not text


# ---------- BL-055: big tables ----------
def test_a_chain_of_fixes_and_blanks_give_the_same_log_as_one_by_one():
    df = pd.DataFrame({"a": ["x ", "x", None, "y", "x "], "n": [1, 2, 2, 3, None]})
    cleaned, log = c.apply_fixes(df, [{"column": "a", "old": "x ", "new": "x"}, {"column": "a", "old": "x", "new": "z"},
                                          {"column": "a", "old": "x ", "new": "q"}, {"column": "n", "old": 2, "new": 9}])
    assert [None if pd.isna(v) else v for v in cleaned["a"]] == ["z", "z", None, "y", "z"]
    assert cleaned["n"].tolist()[:4] == [1, 9, 9, 3]
    assert log["rows_affected"].tolist() == [2, 3, 2] and df["a"][0] == "x "


def test_many_decisions_on_a_big_table_are_quick():
    import time
    n = 200_000
    df = pd.DataFrame({"product": [f"item {i % 2000} " for i in range(n)], "id": [None, 1.0] * (n // 2)})
    ops = [{"op": "replace_text", "column": "product", "old": f"item {i} ", "new": f"item {i}"} for i in range(2000)]
    ops += [{"op": "missing_fill", "row": i + 2, "column": "id", "value": "0"} for i in range(0, n, 2)]
    start = time.perf_counter()
    cleaned, log = c.apply_operations(df, ops)
    assert time.perf_counter() - start < 5                               # row by row this takes far longer
    assert cleaned["product"][1999] == "item 1999" and cleaned["id"].sum() == n / 2 and len(log) == 2000 + n / 2
