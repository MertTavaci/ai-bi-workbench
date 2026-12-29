"""Results are compared with numbers worked out by hand or from the textbook formula, not with the same scipy call."""
import math
import warnings

import numpy as np
import pandas as pd
import pytest

from modules import statistics as st


def test_describe_matches_hand_calculation():
    d = st.describe(pd.Series([2, 4, 4, 4, 5, 5, 7, 9, None]))
    assert (d["n"], d["missing"], d["mean"], d["median"]) == (8, 1, 5, 4.5)
    assert d["sd"] == pytest.approx(math.sqrt(32 / 7))
    half = 2.364624 * math.sqrt(32 / 7) / math.sqrt(8)                  # t table, 7 degrees of freedom
    assert (d["ci_low"], d["ci_high"]) == pytest.approx((5 - half, 5 + half), abs=1e-5)


def test_describe_handles_one_value_constant_infinite_and_nullable_columns():
    assert math.isnan(st.describe(pd.Series([3.0]))["ci_low"])
    constant = st.describe(pd.Series([0.1] * 7))
    assert math.isnan(constant["skewness"]) and constant["outliers"] == 0
    d = st.describe(pd.Series([1, 2, np.inf, None], dtype="float64"))
    assert (d["n"], d["missing"], d["max"]) == (2, 2, 2)                # infinity is not a usable value
    assert st.describe(pd.Series([1, None, 3], dtype="Int64"))["mean"] == 2


def test_outliers_flag_the_big_value_and_the_whisker_stops_before_it():
    d = st.describe(pd.Series([10, 12, 11, 13, 12, 11, 1000]))
    assert d["outliers"] == 1 and d["whisker_high"] == 13 and st.describe(pd.Series(range(7)))["outliers"] == 0


def test_columns_are_split_by_what_they_mean():
    df = pd.DataFrame({
        "Çalışan No": range(40), "puan": [1, 2, 3, 4] * 10, "Şehir": ["İzmir", "Ankara"] * 20,
        "aktif": [True, False] * 20, "Tarih": pd.date_range("2026-01-01", periods=40).strftime("%Y-%m-%d"),
        "yorum": [f"y{i}" for i in range(40)], "boş": [None] * 40, "ülke": ["TR"] * 40})
    numbers, categories, left_out = st.split_columns(df)
    assert numbers == ["puan"] and categories == ["Şehir", "aktif"]
    assert set(left_out) == {"Çalışan No", "Tarih", "yorum", "boş", "ülke"} and "ID" in left_out["Çalışan No"]
    assert "Çalışan No" in st.split_columns(df, {"Çalışan No": {"type": "range", "min": 0, "max": 99}})[0]


def test_rule_violations_can_be_left_out_without_touching_the_data():
    df = pd.DataFrame({"puan": [1, 99, 5, 0], "s": ["Evet", "evet", "Hayır", None]})
    rules = {"puan": {"type": "range", "min": 1, "max": 5}, "s": {"type": "allowed", "values": ["Evet", "Hayır"]},
             "silinmiş": {"type": "range", "min": 1, "max": 5}}
    out, n = st.without_violations(df, rules)
    assert n == 3 and out["puan"].dropna().tolist() == [1, 5] and out["s"].dropna().tolist() == ["Evet", "Hayır"]
    assert df["puan"].tolist() == [1, 99, 5, 0]


def test_frequencies_order_and_shares():
    f = st.frequencies(pd.Series([5, 1, 5, 10, None]))
    assert f["value"].tolist() == ["1", "5", "10"] and f["percent"].tolist() == [25, 50, 25]     # 10 after 5
    assert f["cumulative %"].iloc[-1] == 100
    assert st.frequencies(pd.Series(["b", "a", "b"]))["value"].tolist() == ["b", "a"]
    assert st.frequencies(pd.Series([True, None, True], dtype="boolean"))["count"].tolist() == [2]


def test_histogram_counts_every_value_once_and_stays_small():
    h = st.histogram(pd.Series([0.0] * 5000 + [1.0] * 5000 + [1e9]))
    assert h["count"].sum() == 10_001 and len(h) <= 61


def test_one_outlier_does_not_squeeze_the_histogram():
    h = st.histogram(pd.Series(list(range(1, 11)) * 24 + [99]))
    assert (h["count"] > 0).sum() > 5 and h["count"].sum() == 241
    whole = st.histogram(pd.Series(range(20)))
    assert ((whole["to"] - whole["from"]) % 1 == 0).all() and whole["from"][0] == -0.5
    for values in ([5], [5.5, 5.5], [0.1, 0.2, 0.7], [1e-9, 2e-9, 3e-9]):
        assert st.histogram(pd.Series(values))["count"].sum() == len(values)


def test_two_groups_welch_by_formula():
    a, b = [10.0, 12, 14, 16, 18], [20.0, 21, 22, 23, 30]
    df = pd.DataFrame({"v": a + b, "g": ["A"] * 5 + ["B"] * 5})
    r = st.compare_groups(df, "v", "g")
    t = (np.mean(a) - np.mean(b)) / math.sqrt(np.var(a, ddof=1) / 5 + np.var(b, ddof=1) / 5)
    assert r["tests"]["statistic"][0] == pytest.approx(t)
    # Mann-Whitney: every A is below every B, exact p = 2 / C(10,5)
    assert r["tests"]["p-value"][1] == pytest.approx(2 / 252) and r["tests"]["value"][1] == -1
    assert "differs between" in r["headline"] and "A minus B: -9.2" in r["headline"]


def test_equal_groups_show_no_difference():
    df = pd.DataFrame({"v": list(range(20)) * 2, "g": ["A"] * 20 + ["B"] * 20})
    r = st.compare_groups(df, "v", "g")
    assert "No clear difference" in r["headline"] and r["tests"]["value"].abs().max() < 1e-9


def test_three_groups_eta_and_pairs():
    df = pd.DataFrame({"v": [1.5, 2, 3, 2, 3, 4.5, 11, 12, 13, 12], "g": list("AAABBBCCC") + ["A"]})
    df = df.iloc[:9]
    r = st.compare_groups(df, "v", "g")
    grand, means = df["v"].mean(), df.groupby("g")["v"].transform("mean")
    eta = ((means - grand) ** 2).sum() / ((df["v"] - grand) ** 2).sum()
    assert r["tests"]["value"][0] == pytest.approx(eta)
    pairs = r["pairs"].set_index(["group A", "group B"])["corrected p"]
    assert len(pairs) == 3 and pairs["A", "C"] < 0.05 < pairs["A", "B"]
    # Holm: the smallest p-value times 3, the largest unchanged
    single = [st.compare_groups(df[df["g"].isin(list(g))], "v", "g")["tests"]["p-value"][0] for g in ("AC", "AB")]
    assert [pairs["A", "C"], pairs["A", "B"]] == pytest.approx([single[0] * (3 if pairs["A", "C"] == pairs.min() else 2), single[1]])


def test_a_rating_is_judged_by_the_rank_test():
    df = pd.DataFrame({"puan": [1, 2, 2, 3, 1, 2, 4, 5, 5, 4, 5, 3], "g": ["A"] * 6 + ["B"] * 6})
    assert "Mann-Whitney" in st.compare_groups(df, "puan", "g")["headline"]
    assert "Welch" in st.compare_groups(df.assign(puan=df["puan"] + .5), "puan", "g")["headline"]


@pytest.mark.parametrize("v, g, text", [
    ([1, 2, 3, 4], ["A", "A", "A", "B"], "Not enough groups"),
    ([5] * 8, list("AAAABBBB"), "Every value is the same"),
    ([None] * 8, list("AAAABBBB"), "Not enough groups"),
])
def test_impossible_comparisons_say_so(v, g, text):
    r = st.compare_groups(pd.DataFrame({"v": pd.Series(v, dtype="float64"), "g": g}), "v", "g")
    assert text in r["headline"] and r["tests"].empty


def test_groups_without_variation_do_not_crash_or_invent_a_p_value():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for groups in ("AAAABBBB", "AAAABBCC"):
            r = st.compare_groups(pd.DataFrame({"v": [1.] * 4 + [2.] * 4, "g": list(groups)}), "v", "g")
            assert "nan" not in r["headline"]
        r = st.compare_groups(pd.DataFrame({"v": [1.] * 4 + [2.] * 4 + [3.] * 4, "g": list("AAAABBBBCCCC")}), "v", "g")
    assert "nan" not in r["headline"] and any("No variation" in n for n in r["notes"])


def test_correlation_by_formula_and_direction():
    df = pd.DataFrame({"x": [1.5, 2, 3, 4, 5, None], "y": [10, 8, 7, 3, 1, 5]})
    r = st.correlate(df, "x", "y")
    x, y = df["x"][:5], df["y"][:5]
    expected = ((x - x.mean()) * (y - y.mean())).sum() / math.sqrt(((x - x.mean()) ** 2).sum() * ((y - y.mean()) ** 2).sum())
    assert r["n"] == 5 and r["tests"]["value"].tolist() == pytest.approx([expected, -1])
    assert "tends to go down" in r["headline"]
    assert "Not possible" in st.correlate(df.assign(y=1), "x", "y")["headline"]


@pytest.mark.parametrize("method, row", [("pearson", 0), ("spearman", 1)])
def test_matrix_agrees_with_the_single_pair_and_corrects_p_values(method, row):
    rng = np.random.default_rng(1)
    df = pd.DataFrame(rng.normal(size=(40, 3)), columns=list("abc"))
    df["b"] += df["a"]
    df.loc[3, "a"], df["sabit"] = None, 1
    matrix, pairs = st.correlation_pairs(df, ["a", "b", "c", "sabit"], method)
    one = st.correlate(df, "a", "b")["tests"].iloc[row]
    top = pairs.iloc[0]
    assert (top["value"], top["p-value"]) == pytest.approx((one["value"], one["p-value"])) and top["n"] == 39
    assert (pairs["corrected p"] >= pairs["p-value"]).all() and matrix["sabit"].isna().all() and len(pairs) == 3


def test_cross_table_chi_squared_by_formula():
    df = pd.DataFrame({"a": ["x"] * 50 + ["y"] * 50, "b": ["E"] * 30 + ["H"] * 20 + ["E"] * 15 + ["H"] * 35})
    r = st.cross_table(df, "a", "b")
    chi = 100 * (30 * 35 - 20 * 15) ** 2 / (50 * 50 * 45 * 55)
    assert r["tests"]["statistic"][0] == pytest.approx(chi) and r["tests"]["value"][0] == pytest.approx(math.sqrt(chi / 100))
    assert r["percent"].loc["x", "E"] == 60 and "are related" in r["headline"] and not r["notes"]


def test_rare_combinations_use_fisher_or_are_flagged():
    df = pd.DataFrame({"a": ["x"] * 4 + ["y"] * 4, "b": list("EEEHEHHH")})
    r = st.cross_table(df, "a", "b")
    assert r["tests"]["p-value"][1] == pytest.approx(34 / 70) and "Fisher" in r["headline"]          # tea tasting
    r = st.cross_table(df.assign(b=list("EEKHEHHK")), "a", "b")
    assert any("not reliable" in n for n in r["notes"])
    assert "Not possible" in st.cross_table(df.assign(b="E"), "a", "b")["headline"]


def test_p_values_are_never_written_as_zero():
    assert st.p_text(1e-20) == "p < 0.001" and st.p_text(0.0432) == "p = 0.043"


def test_displayed_numbers_keep_their_whole_digits():
    assert [st.short(v) for v in (136743.456, 1234567.8, 5.65702, 0.0012345, -0.5, 0, float("nan"), 2019.337)] == [
        "136,743", "1,234,568", "5.657", "0.001234", "-0.5", "0", "–", "2,019.34"]


def test_one_wrong_value_makes_pearson_and_spearman_differ_and_it_is_said():
    x = [1, 2, 3, 4, 5] * 12
    df = pd.DataFrame({"a": x, "b": [2 * v for v in x]})
    assert not st.correlate(df, "a", "b")["notes"]
    df.loc[2, "b"] = 88
    r = st.correlate(df, "a", "b")
    assert any("far apart" in n for n in r["notes"])
    rho, low, high = r["tests"].iloc[1][["value", "ci_low", "ci_high"]]
    assert low < rho < high <= 1


# ---------- small samples and odd data (review of BL-043) ----------
def _two(a, b):
    return st.compare_groups(pd.DataFrame({"v": a + b, "g": ["A"] * len(a) + ["B"] * len(b)}), "v", "g")


def test_rank_test_of_tiny_groups_is_exact_even_with_ties():
    # 3 against 3: the most extreme of the 20 splits, two-sided, is 2/20. It can never be "significant".
    for a, b in (([1.5] * 3, [2.5] * 3), ([1., 1, 2], [5., 5, 6]), ([1., 2, 3], [4., 5, 6])):
        assert _two(a, b)["tests"]["p-value"][1] == pytest.approx(0.1)


def test_two_groups_without_variation_have_no_test_of_the_means():
    for low, high in ((1.5, 2.5), (.1, .7)):
        r = _two([low] * 3, [high] * 3)
        assert r["tests"].loc[0, ["p-value", "value"]].isna().all()
        assert "No clear difference" in r["headline"] and "Mann-Whitney" in r["headline"]
    three = pd.DataFrame({"v": [.1] * 4 + [.7] * 4 + [1., 2, 3, 4], "g": list("AAAABBBBCCCC")})
    pairs = st.compare_groups(three, "v", "g")["pairs"].set_index(["group A", "group B"])["corrected p"]
    assert math.isnan(pairs["A", "B"]) and pairs.notna().sum() == 2


def test_a_small_group_against_a_big_one_is_fast():
    import time
    start = time.perf_counter()
    _two(list(np.linspace(0, 1, 8)), list(np.random.default_rng(0).normal(size=50_000)))
    assert time.perf_counter() - start < 5                     # the exact method needs 26 s


@pytest.mark.parametrize("n, p", [(4, 2 / 24), (5, 2 / 120), (6, 2 / 720)])
def test_spearman_of_a_few_rows_is_exact(n, p):
    df = pd.DataFrame({"a": range(n), "b": [v ** 2 for v in range(n)]})
    assert st.correlate(df, "a", "b")["tests"]["p-value"][1] == pytest.approx(p)
    assert st.correlation_pairs(df, ["a", "b"], "spearman")[1]["p-value"][0] == pytest.approx(p)


def test_long_numbers_keep_their_own_label_and_infinite_columns_are_left_out():
    assert st.frequencies(pd.Series([1234567, 1234568, 1234567]))["value"].tolist() == ["1234567", "1234568"]
    assert "x" in st.split_columns(pd.DataFrame({"x": [np.inf, -np.inf]}))[2]


def test_normal_curve_has_the_same_area_as_the_bars_and_the_shape_is_put_in_words():
    s = pd.Series(np.random.default_rng(0).normal(50, 10, 2000))
    bins = st.histogram(s)
    curve = st.normal_curve(s, bins)
    area = np.trapezoid(curve["expected"], curve["x"])
    assert area == pytest.approx(2000 * (bins["to"][0] - bins["from"][0]), rel=.01)
    assert "evenly" in st.shape_text(st.describe(s))
    assert "high values" in st.shape_text(st.describe(s ** 6)) and "low values" in st.shape_text(st.describe(-(s ** 6)))
    assert st.shape_text(st.describe(pd.Series([1, 1, 1]))) == ""


def test_a_weak_pair_is_not_presented_as_a_finding():
    row = {"column A": "a", "column B": "b", "value": .1044, "n": 400, "p-value": .037, "corrected p": .111}
    assert "No clear link" in st.strongest_text(pd.DataFrame([row]))
    assert "Strongest link: a and b (-0.80, large)" in st.strongest_text(pd.DataFrame([{**row, "value": -.8, "corrected p": .001}]))


def test_a_link_that_pearson_misses_is_pointed_out():
    rng = np.random.default_rng(0)
    x = rng.uniform(1, 10, 400)
    df = pd.DataFrame({"qty": x, "price": 20 - x + rng.normal(size=400), "other": rng.normal(size=400)})
    matrix, _ = st.correlation_pairs(df, list(df), "pearson")
    assert st.measures_differ(df, matrix, "pearson") == ""
    df.loc[[0, 1, 2], ["qty", "price"]] = [[80_000, 1], [-80_000, 1], [1, 9_000]]
    matrix, pairs = st.correlation_pairs(df, list(df), "pearson")
    assert "qty and price: Pearson says 0.00, but Spearman says -0.9" in st.measures_differ(df, matrix, "pearson")
    assert "-0.00" not in st.strongest_text(pairs)


def test_zero_has_no_minus():
    assert st.r_text(-0.001) == "0.00" and st.r_text(-0.39) == "-0.39"
