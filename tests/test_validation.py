import pandas as pd

from modules.validation import RULE_ALLOWED, RULE_NUMBER, rules_from_rows, rules_to_rows, validate

COLS = ["sat", "answer"]
NAN = float("nan")


def test_rows_to_rules_and_back():
    rows = [{"column": "sat", "rule": RULE_NUMBER, "min": 1.0, "max": 5.0, "allowed values": None},
            {"column": "answer", "rule": RULE_ALLOWED, "min": NAN, "max": NAN, "allowed values": "Evet, Hayır, Evet"}]
    rules, errors = rules_from_rows(rows, COLS)
    assert errors == []
    assert rules == {"sat": {"type": "range", "min": 1, "max": 5},
                     "answer": {"type": "allowed", "values": ["Evet", "Hayır"]}}   # duplicates removed
    back = rules_to_rows(rules)
    assert back[0]["min"] == 1 and back[1]["allowed values"] == "Evet, Hayır"


def test_each_mistake_gets_its_own_message():
    bad = [
        {"column": "sat", "rule": RULE_NUMBER, "min": 5, "max": 1, "allowed values": None},        # min > max
        {"column": "sat", "rule": RULE_NUMBER, "min": 1, "max": None, "allowed values": None},     # no max
        {"column": "answer", "rule": RULE_ALLOWED, "min": None, "max": None, "allowed values": " , "},
        {"column": "nope", "rule": RULE_NUMBER, "min": 1, "max": 2, "allowed values": None},       # unknown column
        {"column": "sat", "rule": None, "min": None, "max": None, "allowed values": None},         # no type
    ]
    for row in bad:
        rules, errors = rules_from_rows([row], COLS)
        assert rules == {} and len(errors) == 1


def test_duplicate_column_and_empty_rows():
    ok = {"column": "sat", "rule": RULE_NUMBER, "min": 1, "max": 5, "allowed values": None}
    empty = {"column": None, "rule": None, "min": NAN, "max": NAN, "allowed values": ""}
    rules, errors = rules_from_rows([ok, empty, ok], COLS)
    assert list(rules) == ["sat"] and len(errors) == 1


def test_saved_style_rules_work_with_validate_and_show_clean_numbers():
    rules, _ = rules_from_rows([{"column": "sat", "rule": RULE_NUMBER, "min": 1.0, "max": 5.0,
                                 "allowed values": None}], COLS)
    report = validate(pd.DataFrame({"sat": [3.0, 99.0, None]}), rules)
    assert report.loc[0, "excel_row"] == 3 and report.loc[0, "rule_broken"] == "outside 1 to 5"


def test_allowed_values_may_contain_commas_when_quoted():
    rows = [{"column": "bolge", "rule": RULE_ALLOWED, "min": None, "max": None,
             "allowed values": '"İstanbul, Avrupa", "İstanbul, Anadolu", Ankara'}]
    rules, errors = rules_from_rows(rows, ["bolge"])
    assert not errors and rules["bolge"]["values"] == ["İstanbul, Avrupa", "İstanbul, Anadolu", "Ankara"]
    again, _ = rules_from_rows(rules_to_rows(rules), ["bolge"])          # editor round trip keeps them
    assert again == rules


def test_badly_quoted_allowed_values_give_an_error_instead_of_a_silent_change():
    for raw in ['a,"b"c', '"İstanbul, Avrupa', 'Evet\nHayır']:
        rows = [{"column": "c", "rule": RULE_ALLOWED, "min": None, "max": None, "allowed values": raw}]
        rules, errors = rules_from_rows(rows, ["c"])
        assert not rules and errors and "quote" in errors[0]


def test_values_with_a_line_break_survive_the_editor_round_trip():
    rules = {"c": {"type": "allowed", "values": ["a\nb", "c"]}}
    assert rules_from_rows(rules_to_rows(rules), ["c"])[0] == rules


def test_space_after_a_closing_quote_is_fine_and_line_breaks_get_their_own_message():
    rows = [{"column": "c", "rule": RULE_ALLOWED, "min": None, "max": None,
             "allowed values": '"İstanbul, Avrupa" , Ankara'}]
    assert rules_from_rows(rows, ["c"])[0]["c"]["values"] == ["İstanbul, Avrupa", "Ankara"]
    rows[0]["allowed values"] = "Ankara,\nİzmir"
    assert "line break" in rules_from_rows(rows, ["c"])[1][0]


def test_allowed_rule_on_a_true_false_column_maps_the_words():
    df = pd.DataFrame({"ok": pd.array([True, False, None, True], dtype="boolean")})
    for words in (["Evet", "Hayır"], ["True", "False"], ["TRUE", "FALSE"]):
        assert validate(df, {"ok": {"type": "allowed", "values": words}}).empty
    report = validate(df, {"ok": {"type": "allowed", "values": ["Evet"]}})
    assert report["excel_row"].tolist() == [3]                     # the False cell; the blank is not checked


def test_true_false_word():
    from modules.validation import true_false_word
    assert [true_false_word(w) for w in ["EVET", "hayır", "HAYIR", " yes ", "0", "belki", ""]] == \
        [True, False, False, True, False, None, None]


def test_rules_editor_rejects_rules_a_true_false_column_cannot_meet():
    rows = [{"column": "ok", "rule": RULE_ALLOWED, "min": None, "max": None, "allowed values": "Evet, Belki"}]
    rules, errors = rules_from_rows(rows, ["ok"], true_false_columns=["ok"])
    assert not rules and "'Belki' is not TRUE/FALSE" in errors[0]
    rows = [{"column": "ok", "rule": RULE_NUMBER, "min": 0, "max": 1, "allowed values": None}]
    assert "TRUE/FALSE column" in rules_from_rows(rows, ["ok"], true_false_columns=["ok"])[1][0]
    rows = [{"column": "ok", "rule": RULE_ALLOWED, "min": None, "max": None, "allowed values": "Evet, Hayır"}]
    assert rules_from_rows(rows, ["ok"], true_false_columns=["ok"])[1] == []


def test_allowed_rule_on_a_plain_bool_column():
    df = pd.DataFrame({"ok": [True, False, True]})                    # DuckDB returns bool when nothing is blank
    assert validate(df, {"ok": {"type": "allowed", "values": ["Evet"]}})["excel_row"].tolist() == [3]


def test_text_corrections_lists_only_values_that_now_follow_the_rule():
    from modules.validation import text_corrections
    df = pd.DataFrame({"Eğitim": ["Evet", "Hayir", "evet", "belki"], "puan": [1, 9, 3, 4]})
    rules = {"Eğitim": {"type": "allowed", "values": ["Evet", "Hayır"]}, "puan": {"type": "range", "min": 1, "max": 5}}
    ops = [{"op": "replace_text", "column": "Eğitim", "old": "Hayir", "new": "Hayır"},
           {"op": "replace_text", "column": "Eğitim", "old": "belki", "new": "Belki"},     # still not allowed
           {"op": "rule_drop", "row": 3, "column": "Eğitim"}]                               # must not shift the rows
    report = validate(df, rules)
    assert text_corrections(df, report, ops, rules) == {(3, "Eğitim"): "Hayır"}
    assert text_corrections(df, report, [], rules) == {}
