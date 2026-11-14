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
