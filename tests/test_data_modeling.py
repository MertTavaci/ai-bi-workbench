import numpy as np
import pandas as pd

from modules import data_modeling as dm


def verdicts(df):
    return dict(zip(*[dm.key_candidates(df)[c] for c in ("column", "verdict")]))


def test_id_like_unique_columns_are_key_candidates():
    df = pd.DataFrame({"customer_id": [1, 2, 3, 4], "Kod": ["A1", "B2", "C3", "D4"], "city": ["X", "Y", "X", "Z"]})
    v = verdicts(df)
    assert v["customer_id"] == v["Kod"] == dm.KEY and "city" not in v


def test_blanks_repeats_decimals_dates_and_true_false_are_never_keys():
    df = pd.DataFrame({"id_blank": [1, 2, None, 4], "id_repeat": [1, 1, 2, 3], "price_id": [1.5, 2.25, 3.0, 4.75],
                       "created_id": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"]),
                       "ok_id": pd.array([True, False, None, True], dtype="boolean")})
    assert verdicts(df) == {}


def test_whole_number_floats_count_and_unique_non_id_names_are_only_possible():
    df = pd.DataFrame({"order_no": [10.0, 11.0, 12.0], "amount": [5.5, 7.25, 9.0], "email": ["a@x", "b@x", "c@x"]})
    v = verdicts(df)
    assert v["order_no"] == dm.KEY and v["email"] == dm.POSSIBLE and "amount" not in v


def test_note_like_names_are_not_mistaken_for_id_words():
    df = pd.DataFrame({"notes": ["a", "b", "c"], "Müşteri No": [7, 8, 9]})
    v = verdicts(df)
    assert v["notes"] == dm.POSSIBLE and v["Müşteri No"] == dm.KEY


def test_report_has_counts_and_puts_likely_keys_first():
    df = pd.DataFrame({"email": ["a", "b", "c"], "id": np.arange(3)})
    r = dm.key_candidates(df)
    assert list(r["column"]) == ["id", "email"] and list(r.columns) == ["column", "verdict", "rows", "distinct", "reason"]
    assert dm.key_candidates(pd.DataFrame()).empty
