"""The sentences are checked for what they claim: numbers worked out by hand, and no claim the test does not allow."""
import numpy as np
import pandas as pd
import pytest

from modules import interpretation as ex
from modules import statistics as st


def _text(answers):
    return " ".join(a for _, a in answers)


def test_one_extreme_row_is_named_with_the_correlation_without_it():
    x = [1, 2, 3, 4, 5, 6, 7, 8, 99]
    y = [5, 3, 6, 2, 5, 4, 6, 3, 900]
    df = pd.DataFrame({"quantity": x, "revenue": y})
    r = st.correlate(df, "quantity", "revenue")
    without = np.corrcoef(x[:-1], y[:-1])[0, 1]                         # the slow way: really leave the row out
    assert r["one_row"]["x"] == 99 and r["one_row"]["without"] == pytest.approx(without)
    text = _text(ex.explain_correlation(r, "quantity", "revenue"))
    assert "quantity is 99 and revenue is 900" in text and f"to {without:.2f}" in text and "Check that row" in text


def test_the_row_left_out_is_the_one_with_the_biggest_change():
    rng = np.random.default_rng(1)
    for _ in range(20):
        x, y = pd.Series(rng.normal(size=8)), pd.Series(rng.normal(size=8))
        full = np.corrcoef(x, y)[0, 1]
        slow = max((np.corrcoef(x.drop(i), y.drop(i))[0, 1] for i in x.index), key=lambda v: abs(v - full))
        one = st._one_row(x, y, full)
        assert (one["without"] == pytest.approx(slow)) if one else abs(slow - full) <= 0.2


def test_a_column_that_only_varies_in_one_row_gives_no_made_up_correlation():
    df = pd.DataFrame({"a": [0.1] * 9 + [5.0], "b": range(10)})
    one = st.correlate(df, "a", "b")["one_row"]
    assert one is None or abs(one["without"]) <= 1


def test_no_clear_result_is_never_sold_as_proof_of_no_difference():
    df = pd.DataFrame({"n": [1.5, 2.5, 3.5, 4.5] * 5, "g": ["a", "a", "b", "b"] * 5, "h": ["x", "y"] * 10,
                       "m": [4.1, 1.2, 1.3, 4.4] * 5})
    for answers in (ex.explain_groups(st.compare_groups(df, "m", "g"), "m", "g"),
                    ex.explain_correlation(st.correlate(df, "n", "m"), "n", "m"),
                    ex.explain_cross(st.cross_table(df, "g", "h"), "g", "h")):
        assert [q for q, _ in answers] == [ex.MEANING, ex.TRUST, ex.LIMITS, ex.NEXT]
        assert "does not show" in answers[0][1] and "not proof" in answers[2][1] and "rule chance out" in answers[1][1]


def test_groups_name_the_highest_and_lowest_average_and_leave_tiny_groups_out():
    df = pd.DataFrame({"pay": [10.5, 11.5, 12.5, 20.5, 21.5, 22.5, 30.5, 31.5, 32.5, 500.5], "team": list("aaabbbccc") + ["tiny"]})
    text = _text(ex.explain_groups(st.compare_groups(df, "pay", "team"), "pay", "team"))
    assert "highest for c (31.5) and lowest for a (11.5)" in text and "tiny" not in text
    assert "every group differs" in text and "team is the reason" in text


def test_cross_table_gives_the_widest_gap_and_ignores_rows_with_few_cases():
    df = pd.DataFrame({"city": ["A"] * 20 + ["B"] * 20 + ["C"], "again": ["yes"] * 15 + ["no"] * 5 + ["yes"] * 5 + ["no"] * 15 + ["yes"]})
    text = _text(ex.explain_cross(st.cross_table(df, "city", "again"), "city", "again"))
    assert "75% of the" in text and "25% of the" in text and "100%" not in text


def test_the_p_value_is_told_as_a_frequency():
    assert "3 of 100" in ex._chance(0.031) and "4 of 1,000" in ex._chance(0.0042) and "fewer than 1 of 1,000" in ex._chance(1e-9)


def test_impossible_results_have_no_meaning():
    df = pd.DataFrame({"a": [1, 1, 1], "b": [1, 2, 3], "g": ["x", "x", "x"]})
    assert ex.explain_correlation(st.correlate(df, "a", "b"), "a", "b") == []
    assert ex.explain_groups(st.compare_groups(df, "b", "g"), "b", "g") == []
    assert ex.explain_cross(st.cross_table(df, "g", "b"), "g", "b") == []
    assert ex.explain_number(st.describe(pd.Series([3.0])), "a", False) == []


def test_number_column_tells_blanks_and_outliers():
    text = _text(ex.explain_number(st.describe(pd.Series([10, 12, 11, 13, 12, 11, 1000, None])), "pay", False))
    assert "12 or less" in text and "12% of the cells are blank" in text and "unusual values (1)" in text


def _ratings(a, b):
    df = pd.DataFrame({"score": a + b, "team": ["A"] * len(a) + ["B"] * len(b)})
    return ex.explain_groups(st.compare_groups(df, "score", "team"), "score", "team")[0][1]


def test_ratings_name_the_group_that_the_rank_test_puts_higher():
    text = _ratings([4] * 22 + [0] * 8, [4] * 6 + [3] * 24)             # A ranks higher, B has the higher average
    assert "tend to be highest for A and lowest for B" in text and "averages point the other way" in text
    assert "2.933" in text and "3.2" in text
    text = _ratings([4, 5, 5, 4, 5] * 4, [1, 2, 1, 3, 2] * 4)
    assert "highest for A and lowest for B" in text and "other way" not in text


def test_equal_groups_are_not_called_highest_and_lowest():
    text = _ratings([4] * 24 + [0] * 6, [4] * 24 + [0] * 6)
    assert "highest" not in text and "about the same" in text and "does not show" in text


def test_a_p_value_next_to_the_limit_is_not_rounded_onto_it():
    assert "4.9 of 100" in ex._chance(0.049) and "5.1 of 100" in ex._chance(0.051)


def _pairs(df, method="pearson"):
    pairs = st.correlation_pairs(df, list(df.columns), method)[1]
    top = pairs.iloc[0]
    return pairs, st.correlate(df, top["column A"], top["column B"])["one_row"]


def test_matrix_counts_clear_pairs_and_names_both_directions():
    rng = np.random.default_rng(0)
    a = rng.normal(size=200)
    df = pd.DataFrame({"a": a, "up": a + rng.normal(size=200) / 5, "down": -a + rng.normal(size=200), "noise": rng.normal(size=200)})
    pairs, one = _pairs(df)
    text = _text(ex.explain_pairs(pairs, one))
    assert (pairs["corrected p"] < 0.05).sum() == 3 and "3 of the 6 pairs show" in text
    assert "a and up go up together (0.98, large)" in text and "a and down go in opposite directions most clearly" in text
    assert "about 0.3 would" in text and "One row" not in text and "causes" in text


def test_matrix_without_a_clear_link_does_not_claim_one():
    rng = np.random.default_rng(5)
    pairs, _ = _pairs(pd.DataFrame(rng.normal(size=(12, 5)), columns=list("abcde")))
    assert (pairs["corrected p"] >= 0.05).all()
    text = _text(ex.explain_pairs(pairs, None))
    assert "does not show a clear link" in text and "not proof" in text and "together" not in text


def test_matrix_with_one_pair_names_the_single_row_behind_it():
    df = pd.DataFrame({"q": [1, 2, 3, 4, 5, 6, 7, 8, 99], "r": [5, 3, 6, 2, 5, 4, 6, 3, 900]})
    text = _text(ex.explain_pairs(*_pairs(df)))
    assert "The two columns show a clear link" in text and "1,000 samples" in text and "Check that row" in text
    assert ex.explain_pairs(pd.DataFrame(), None) == []
