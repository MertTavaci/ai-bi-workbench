import pandas as pd

from modules import data_profiling as p


def sample():
    return pd.DataFrame({
        "id": [1, 2, 3, 4, 5, 5],
        "amount": [10.0, 12.0, 11.0, 13.0, 1000.0, 1000.0],
        "city": ["a", None, "b", "b", "c", "c"],
    })


def test_summary_counts():
    s = p.table_summary(sample())
    assert s["rows"] == 6 and s["columns"] == 3
    assert s["missing_cells"] == 1
    assert s["duplicate_rows"] == 1  # last row repeats the one before it


def test_column_profile_missing_and_unique():
    cp = p.profile_columns(sample()).set_index("column")
    assert cp.loc["city", "missing"] == 1
    assert cp.loc["id", "unique"] == 5


def test_outliers_flag_the_big_value():
    # Two huge values would inflate Q3 and hide each other (masking), so use one.
    df = pd.DataFrame({"amount": [10, 12, 11, 13, 12, 11, 1000], "id": range(7)})
    out = p.outlier_summary(df).set_index("column")
    assert out.loc["amount", "outliers"] == 1
    assert out.loc["id", "outliers"] == 0


def test_numeric_columns_exclude_bool_and_text():
    df = pd.DataFrame({"n": [1, 2], "b": [True, False], "t": ["x", "y"]})
    assert p.numeric_columns(df) == ["n"]


def test_duplicate_rows_grouped():
    d = p.find_duplicate_rows(sample())
    assert len(d) == 2


def test_empty_frame_does_not_crash():
    df = pd.DataFrame({"a": pd.Series([], dtype="float64")})
    assert p.table_summary(df)["rows"] == 0
    assert p.profile_columns(df).loc[0, "missing_pct"] == 0.0
    assert p.outlier_summary(df).empty


def test_text_variants_spaces_and_case():
    df = pd.DataFrame({"city": ["Antalya", "Antalya ", "Antalya", "İstanbul", "ISTANBUL", "Bursa"]})
    v = p.find_text_variants(df)
    assert len(v) == 2                       # Antalya group and Istanbul group
    antalya = v[v["variants (value: count)"].str.contains("Antalya")].iloc[0]
    assert antalya["rows_to_fix"] == 1       # the one with the trailing space
    assert p.find_text_variants(pd.DataFrame({"c": ["a", "b"]})).empty


def test_extra_spaces_found_even_without_a_clean_twin():
    df = pd.DataFrame({"c": ["x ", "y", " z"], "n": [1, 2, 3]})
    e = p.find_extra_spaces(df)
    assert e.loc[0, "values_with_extra_spaces"] == 2 and len(e) == 1


def test_text_variants_ignore_accents_and_turkish_i():
    df = pd.DataFrame({"city": ["Eskişehir", "Eskisehir", "Eskişehir", "İzmir", "Izmir", "izmir", "Bursa"]})
    v = p.find_text_variants(df)
    assert len(v) == 2                                   # Eskişehir group and İzmir group; Bursa has no twin
    assert sorted(v["rows_to_fix"]) == [1, 2]


def _departments():
    return pd.DataFrame({"Departman": ["Yazılım"] * 40 + ["Yazılm"] * 2 + ["İnsan Kaynakları"] * 15
                         + ["İnsan Kaynakalrı"] * 2 + ["Satış"] * 10 + ["İzmir"] * 5 + ["İzmit"] * 4})


def test_typo_suggestions_point_rare_spellings_to_the_common_one():
    s = {x["value"]: x for x in p.typo_suggestions(_departments())}
    assert s["Yazılm"]["suggestion"] == "Yazılım" and s["Yazılm"]["rows"] == 2
    assert s["İnsan Kaynakalrı"]["suggestion"] == "İnsan Kaynakları"
    assert "İzmit" not in s and "İzmir" not in s           # two real places: not similar enough
    assert "Yazılım" not in s                                # the common spelling is never "fixed"


def test_allowed_values_rule_decides_the_direction():
    df = pd.DataFrame({"Şehir": ["Istnbul"] * 9 + ["İstanbul"] * 3})       # the typo is MORE common here
    rules = {"Şehir": {"type": "allowed", "values": ["İstanbul", "Ankara"]}}
    s = p.typo_suggestions(df, rules)
    assert [(x["value"], x["suggestion"]) for x in s] == [("Istnbul", "İstanbul")]
    assert s[0]["why"] == "in your allowed list"
    assert p.typo_suggestions(df)[0]["suggestion"] == "Istnbul"          # without a rule: the common one


def test_case_and_space_variants_are_left_to_the_variant_check():
    df = pd.DataFrame({"c": ["Ankara"] * 5 + ["ankara "] * 2})
    assert p.typo_suggestions(df) == []


def test_columns_with_many_distinct_values_are_skipped():
    df = pd.DataFrame({"id": [f"KOD-{i:04d}" for i in range(300)]})       # KOD-0001 vs KOD-0002 look alike
    assert p.typo_suggestions(df) == []
