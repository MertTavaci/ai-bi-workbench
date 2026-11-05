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
