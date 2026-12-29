"""UI tests: small helpers in ui/, and smoke tests that render each page with Streamlit's AppTest."""
from ui.data_explorer import _check_replacement

RANGE = {"puan": {"type": "range", "min": 1, "max": 5}}


def test_replacement_numbers_are_written_without_a_trailing_zero():
    assert _check_replacement("puan", "3", RANGE) == (None, "3")          # was "3.0" in a text column
    assert _check_replacement("puan", "3,5", RANGE) == (None, "3.5")      # Turkish decimal comma
    assert _check_replacement("x", " 7 ", {}, numeric=True) == (None, "7")
    assert _check_replacement("puan", "9", RANGE)[0] == "must be between 1 and 5"
    assert _check_replacement("puan", "abc", RANGE)[0] == "must be a number"


# ---------- smoke tests: every page renders without an exception ----------
import pandas as pd  # noqa: E402
import pytest  # noqa: E402
import streamlit as st  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402


def _page(page_name: str, with_data: bool) -> None:
    """Runs as a Streamlit script: one in-memory database per session, then one page."""
    import io

    import pandas as pd
    import streamlit as st

    from modules.data_ingestion import ingest_file
    from modules.database_manager import DatabaseManager
    from ui import data_explorer, data_model, help_page, overview, powerbi, sql_workbench, statistics

    if "db" not in st.session_state:
        db = DatabaseManager(":memory:")
        if with_data:
            n = 60                                       # made-up survey, written to a real Excel file in memory
            survey = pd.DataFrame({
                "Katılımcı No": [f"K{i:03d}" for i in range(n)],
                "Tarih": pd.date_range("2026-03-01", periods=n).strftime("%Y-%m-%d"),
                "Şehir": ["İzmir", "Ankara", "ankara ", "Bursa"] * 15,
                "Memnuniyet (1-5)": [None if i % 20 == 0 else i % 5 + 1 for i in range(n)],
                "Tavsiye (0-10)": [i % 11 for i in range(n)],
                "Tekrar alım niyeti": ["Evet", "Hayır", "Evet"] * 20})
            survey.loc[7, "Memnuniyet (1-5)"] = 9        # breaks the rule below
            survey = pd.concat([survey, survey.head(2)], ignore_index=True)      # two repeated rows
            buffer = io.BytesIO()
            survey.to_excel(buffer, index=False)
            for t in ingest_file("survey.xlsx", buffer.getvalue()):
                name = db.load_dataframe(t.df, t.table_name, t.source_file, t.sheet_name)
                db.save_rules(name, {"Memnuniyet (1-5)": {"type": "range", "min": 1, "max": 5}})
        st.session_state["db"] = db
    pages = {"overview": overview, "data_explorer": data_explorer, "data_model": data_model,
             "sql_workbench": sql_workbench, "powerbi": powerbi, "help": help_page,
             "statistics": statistics}
    pages[page_name].render(st.session_state["db"])


PAGES = ["overview", "data_explorer", "data_model", "sql_workbench", "powerbi", "help", "statistics"]


@pytest.mark.parametrize("with_data", [False, True], ids=["empty", "survey"])
@pytest.mark.parametrize("page", PAGES)
def test_page_renders(page, with_data):
    at = AppTest.from_function(_page, args=(page, with_data), default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]


def test_sql_workbench_runs_the_default_query():
    at = AppTest.from_function(_page, args=("sql_workbench", True), default_timeout=60).run()
    at.button[0].click().run()                                  # "Run query" on the prefilled SELECT
    assert not at.exception and not at.error
    assert any("10 rows in" in c.value for c in at.caption)


def test_powerbi_package_is_built_once_across_reruns(monkeypatch):
    from modules import powerbi_export
    calls = []
    real = powerbi_export.build_export_package
    monkeypatch.setattr(powerbi_export, "build_export_package", lambda *a, **k: calls.append(1) or real(*a, **k))
    st.cache_data.clear()
    at = AppTest.from_function(_page, args=("powerbi", True), default_timeout=60).run()
    at.run()
    at.run()
    assert not at.exception and len(calls) == 1


def test_package_cache_key_sees_a_change_in_any_row_of_a_large_table():
    """Streamlit hashes only a 10,000-row sample of big DataFrames, so the page passes its own full hash."""
    from ui.powerbi import _frame_key
    df = pd.DataFrame({"id": range(60_000), "city": ["Ankara"] * 60_000})
    changed = df.copy()
    changed.loc[45_678, "city"] = "İzmir"
    assert _frame_key(df) == _frame_key(df.copy()) and _frame_key(df) != _frame_key(changed)


def _typo_page() -> None:
    import pandas as pd
    import streamlit as st

    from modules.database_manager import DatabaseManager
    from ui import data_explorer

    if "db" not in st.session_state:
        db = DatabaseManager(":memory:")
        df = pd.DataFrame({"Departman": ["Yazılım"] * 8 + ["Yazılm", "yazılm "] + ["Satış"] * 5})
        db.load_dataframe(df, "calisan", "calisan.csv")
        st.session_state["db"] = db
    data_explorer.render(st.session_state["db"])


def test_typo_is_fixed_only_after_it_is_ticked_and_approved():
    at = AppTest.from_function(_typo_page, default_timeout=60).run()
    assert not at.exception
    box = next(c for c in at.checkbox if "Yazılm" in c.label and "Yazılım" in c.label)
    assert box.value is False
    box.check().run()
    next(b for b in at.button if "Approve and create cleaned table" in b.label).click().run()
    assert not at.exception
    cleaned = at.session_state["db"].get_cleaned("calisan")
    assert cleaned["Departman"].value_counts().to_dict() == {"Yazılım": 10, "Satış": 5}


def _typo_variant_page() -> None:
    import pandas as pd
    import streamlit as st

    from modules.database_manager import DatabaseManager
    from ui import data_explorer

    if "db" not in st.session_state:
        db = DatabaseManager(":memory:")
        db.load_dataframe(pd.DataFrame({"d": ["Yazılım"] * 8 + ["yazılım"] * 3 + ["Yazılm"] * 2}), "t", "t.csv")
        st.session_state["db"] = db
    data_explorer.render(st.session_state["db"])


def test_typo_fix_uses_the_spelling_chosen_for_its_target():
    at = AppTest.from_function(_typo_variant_page, default_timeout=60).run()
    next(s for s in at.selectbox if "which spelling" in s.label).set_value("yazılım").run()
    next(c for c in at.checkbox if "Yazılm" in c.label).check().run()
    next(b for b in at.button if "Approve and create cleaned table" in b.label).click().run()
    assert not at.exception
    assert at.session_state["db"].get_cleaned("t")["d"].value_counts().to_dict() == {"yazılım": 13}


def test_true_false_fill_values():
    from ui.data_explorer import _check_true_false
    for typed, saved in [("TRUE", "True"), ("evet", "True"), (" Hayır ", "False"), ("no", "False"), ("1", "True"),
                         ("0", "False")]:
        assert _check_true_false(typed) == (None, saved)
    assert _check_true_false("belki")[0] == "must be TRUE or FALSE (Evet / Hayır also work)"
    assert _check_true_false("")[0] == "enter a value"


def test_true_false_replacement_must_follow_the_allowed_rule():
    from ui.data_explorer import _check_true_false
    rule = {"type": "allowed", "values": ["Evet"]}
    assert _check_true_false("evet", rule) == (None, "True")
    assert _check_true_false("Hayır", rule)[0] == "must be one of: Evet"


def _big_page(n: int) -> None:
    import numpy as np
    import pandas as pd
    import streamlit as st

    from modules.database_manager import DatabaseManager
    from ui import data_explorer
    if "db" not in st.session_state:
        df = pd.DataFrame({"id": np.arange(n), "score": np.arange(n) % 11, "city": ["Antalya"] * n})
        db = DatabaseManager(":memory:")
        t = db.load_dataframe(pd.concat([df, df.head(2000)], ignore_index=True), "t", "t.csv")   # 2000 repeats
        db.save_rules(t, {"score": {"type": "range", "min": 0, "max": 5}})
        st.session_state["db"] = db
    data_explorer.render(st.session_state["db"])


def test_many_rule_violations_are_decided_per_column_and_no_table_is_huge():
    import config
    at = AppTest.from_function(_big_page, args=(20_000,), default_timeout=120).run()
    assert not at.exception
    assert max(len(d.value) for d in at.dataframe) <= config.PREVIEW_MAX_ROWS
    assert any(len(d.value) == 1 and "violations" in d.value.columns for d in at.dataframe)   # one row: score
    at.checkbox(key="onlybad_t").check().run()
    assert not at.exception and max(len(d.value) for d in at.dataframe) <= config.PREVIEW_MAX_ROWS


def test_bulk_rule_decision_becomes_one_operation_per_flagged_cell():
    import pandas as pd

    from ui.data_explorer import _rule_ops
    report = pd.DataFrame({"excel_row": [2, 5, 9], "column": ["s", "s", "s"], "value": [7, 8, 9],
                           "rule_broken": ["outside 0 to 5"] * 3})
    decisions = [{"rows": list(report["excel_row"]), "column": "s", "action": "Replace with value", "new_value": "5",
                  "label": "s"}]
    rules = {"s": {"type": "range", "min": 0, "max": 5}}
    ops, errors = _rule_ops(decisions, {"s": pd.Series([1]).dtype}, rules)
    assert not errors and [o["row"] for o in ops] == [2, 5, 9] and {o["value"] for o in ops} == {"5"}
    decisions[0]["new_value"] = "7"
    assert _rule_ops(decisions, {"s": pd.Series([1]).dtype}, rules)[1] == ["s: must be between 0 and 5"]


def test_data_model_page_loads_the_demo_and_shows_relationships():
    at = AppTest.from_function(_page, args=("data_model", False), default_timeout=60).run()
    at.button[0].click().run()
    assert not at.exception
    rels = next(d.value for d in at.dataframe if "orphan_rows" in d.value.columns)
    assert set(rels["from_column"]) == {"customer_id", "product_id"} and rels["orphan_rows"].sum() == 3
    assert any("orphan rows" in w.value for w in at.warning)
    assert not any("demo" in b.label for b in at.button)         # loaded: the button is gone
    from ui.common import _load_demo
    _load_demo(at.session_state["db"])                           # a double click does not load copies
    assert len(at.session_state["db"].list_datasets()) == 3



def test_data_model_relationships_can_be_confirmed_rejected_and_undone():
    at = AppTest.from_function(_page, args=("data_model", False), default_timeout=60).run()
    at.button[0].click().run()                                                   # demo data
    pick = next(s for s in at.selectbox if "Suggested" in s.label)
    pick.set_value(next(o for o in pick.options if "customer_id" in o)).run()
    next(b for b in at.button if b.label == "Confirm").click().run()
    db = at.session_state["db"]
    assert dict(zip(db.list_relationships()["from_column"], db.list_relationships()["status"])) == {
        "customer_id": "confirmed"}
    pick = next(s for s in at.selectbox if "Suggested" in s.label)
    assert all("customer_id" not in o for o in pick.options)                     # decided: not suggested again
    next(b for b in at.button if b.label == "Reject").click().run()              # the product link is left
    assert set(db.list_relationships()["status"]) == {"confirmed", "rejected"}
    assert not any("Suggested" in s.label for s in at.selectbox)                 # nothing left to decide
    undo = next(s for s in at.selectbox if "Decided" in s.label)
    undo.set_value(next(o for o in undo.options if "product_id" in o)).run()
    next(b for b in at.button if b.label == "Undo decision").click().run()
    assert list(db.list_relationships()["from_column"]) == ["customer_id"]
    assert not at.exception


def test_confirmed_relationships_give_roles_and_go_into_the_power_bi_package():
    at = AppTest.from_function(_page, args=("data_model", False), default_timeout=60).run()
    at.button[0].click().run()
    db = at.session_state["db"]
    db.save_relationship("sales", "customer_id", "customers", "customer_id", "confirmed")
    at.run()
    roles = next(d.value for d in at.dataframe if "role" in d.value.columns)
    assert dict(zip(roles["table"], roles["role"]))["sales"] == "Fact"
    from ui.powerbi import _model_doc
    doc = _model_doc(db)
    assert "sales[customer_id]" in doc and "Many to one (*:1)" in doc and "product_id" not in doc   # confirmed only
    pbi = AppTest.from_function(_page, args=("powerbi", False), default_timeout=60)
    pbi.session_state["db"] = db
    pbi.run()
    assert not pbi.exception and any("model.md" in c.value for c in pbi.caption)
    pbi.selectbox[0].set_value("sales").run()
    assert "Total Rows (sales)" in pbi.multiselect[0].options                   # unique in the model
    pbi.selectbox[0].set_value("products").run()                                # not confirmed: a table on its own
    assert not pbi.exception and "Total Rows" in pbi.multiselect[0].options


# ---------- navigation and layout ----------
def _messy_page(page_name: str) -> None:
    import pandas as pd
    import streamlit as st

    from modules.database_manager import DatabaseManager
    from ui import data_explorer, powerbi

    if "db" not in st.session_state:
        db = DatabaseManager(":memory:")
        db.load_dataframe(pd.DataFrame({
            "id": [f"K{i}" for i in range(12)] + ["K0"],
            "Şehir": ["İzmir"] * 7 + ["izmir", "İzmr", " Van", None, "Bursa", "İzmir"],     # variant, typo, space
            "puan": [3] * 12 + [3]}), "messy", "m.csv")
        db.load_dataframe(pd.DataFrame({"x": [1, 2]}), "other", "o.csv")
        st.session_state["db"] = db
    # like app.py: the page is chosen by a value that can change between runs
    page = st.session_state.get("page", page_name)
    {"data_explorer": data_explorer, "powerbi": powerbi}[page].render(st.session_state["db"])


def _cards(at) -> dict:
    return {m.label: m.value for m in at.metric}


def test_cleaning_tabs_come_first_and_cards_count_what_is_left():
    at = AppTest.from_function(_messy_page, args=("data_explorer",), default_timeout=60).run()
    at.selectbox(key="explorer_table").set_value("messy").run()
    assert not at.exception
    assert [t.label for t in at.tabs] == ["Preview", "Text check", "Dates", "Duplicates", "Missing", "Rules", "Columns"]
    assert _cards(at) == {"Text check": "3", "Dates": "0", "Duplicates": "1", "Missing": "1", "Rules": "–"}
    next(c for c in at.checkbox if "İzmr" in c.label).check().run()
    next(b for b in at.button if "Approve and create cleaned table" in b.label).click().run()
    assert at.toast                                              # visible even when scrolled down
    at.radio(key="view_messy").set_value("Cleaned").run()
    assert _cards(at)["Text check"] == "0" and _cards(at)["Duplicates"] == "1"


def test_rules_card_counts_violations_once_rules_exist():
    at = AppTest.from_function(_page, args=("data_explorer", True), default_timeout=60).run()
    assert _cards(at)["Rules"] == "1"


def test_the_chosen_table_is_kept_when_the_page_changes():
    at = AppTest.from_function(_messy_page, args=("data_explorer",), default_timeout=60).run()
    first = at.selectbox(key="explorer_table").value
    chosen = next(o for o in ("messy", "other") if o != first)
    at.selectbox(key="explorer_table").set_value(chosen).run()
    at.session_state["page"] = "powerbi"
    at.run()
    assert not at.exception and at.selectbox(key="pbi_table").value == chosen
    at.selectbox(key="pbi_table").set_value(first).run()
    at.session_state["page"] = "data_explorer"
    at.run()
    assert at.selectbox(key="explorer_table").value == first
    at.session_state["db"].move_to_bin(first)                    # the chosen table is gone: fall back, no error
    at.run()
    assert not at.exception and at.selectbox(key="explorer_table").value == chosen


def test_upload_selects_the_new_table_and_cannot_load_it_twice():
    at = AppTest.from_function(_messy_page, args=("data_explorer",), default_timeout=60).run()
    at.file_uploader[0].upload("yeni.csv", "a;b\n1;2\n3;4\n".encode(), "text/csv").run()
    next(b for b in at.button if b.label == "Load into database").click().run()
    assert not at.exception
    assert at.selectbox(key="explorer_table").value == "yeni" and any("yeni" in s.value for s in at.success)
    assert not any(b.label == "Load into database" for b in at.button)       # the uploader is empty again
    at.file_uploader[0].upload("bad.csv", b"", "text/csv").run()
    next(b for b in at.button if b.label == "Load into database").click().run()
    assert at.error and at.selectbox(key="explorer_table").value == "yeni"


def test_overview_offers_the_demo_when_empty_and_shows_cleaned_tables():
    at = AppTest.from_function(_page, args=("overview", False), default_timeout=60).run()
    next(b for b in at.button if "demo" in b.label).click().run()
    db = at.session_state["db"]
    assert not at.exception and set(db.list_datasets()["table_name"]) == {"customers", "products", "sales"}
    assert not any("demo" in b.label for b in at.button)                     # loaded: nothing left to offer
    db.save_cleaned("sales", db.get_table("sales"), pd.DataFrame())
    at.run()
    assert _cards(at)["Tables with a cleaned copy"] == "1"


def test_one_unreadable_file_does_not_hide_the_others_or_load_twice(monkeypatch):
    at = AppTest.from_function(_messy_page, args=("data_explorer",), default_timeout=60).run()
    db = at.session_state["db"]
    real = db.load_dataframe

    def load(df, name, *rest):                                   # DuckDB can refuse a column with mixed types
        if name == "subat":
            raise ValueError("cannot convert column")
        return real(df, name, *rest)
    monkeypatch.setattr(db, "load_dataframe", load)
    at.file_uploader[0].upload("ocak.csv", b"a;b\n1;2\n", "text/csv")
    at.file_uploader[0].upload("subat.csv", b"a;b\n1;2\n", "text/csv").run()
    next(b for b in at.button if b.label == "Load into database").click().run()
    assert not at.exception and any("ocak" in s.value for s in at.success)
    assert any("subat.csv" in e.value for e in at.error)
    assert not any(b.label == "Load into database" for b in at.button)


def test_demo_button_does_not_load_copies_when_a_demo_table_is_in_the_bin():
    at = AppTest.from_function(_page, args=("overview", False), default_timeout=60).run()
    next(b for b in at.button if "demo" in b.label).click().run()
    at.session_state["db"].move_to_bin("customers")
    at.run()
    assert not any("demo" in b.label for b in at.button)
    assert any("Bin" in c.value and "customers" in c.value for c in at.caption)


def _typo_with_space_page() -> None:
    import pandas as pd
    import streamlit as st

    from modules.database_manager import DatabaseManager
    from ui import data_explorer

    if "db" not in st.session_state:
        db = DatabaseManager(":memory:")
        db.load_dataframe(pd.DataFrame({"p_[x]": ["$Yazılım"] * 8 + ["$Yazılm "]}), "t", "t.csv")
        st.session_state["db"] = db
    data_explorer.render(st.session_state["db"])


def test_a_typo_with_a_space_is_one_problem_and_its_label_shows_the_raw_text():
    at = AppTest.from_function(_typo_with_space_page, default_timeout=60).run()
    assert _cards(at)["Text check"] == "1"
    box = next(c for c in at.checkbox if "Yazılm" in c.label)
    assert "p\\_\\[x\\]" in box.label and "\\$Yazılm" in box.label     # escaped: not read as formatting or a formula


# ---------- user feedback, 2026-12-28 ----------
def _feedback_page() -> None:
    import pandas as pd
    import streamlit as st

    from modules.database_manager import DatabaseManager
    from ui import data_explorer

    if "db" not in st.session_state:
        db = DatabaseManager(":memory:")
        df = pd.DataFrame({"no": [f"Ç{i}" for i in range(8)], "Eğitim": ["Evet", "Hayir", "Hayır", "evet"] * 2})
        db.load_dataframe(pd.concat([df, df.iloc[[4, 6, 7]]], ignore_index=True), "t", "t.csv")
        db.save_rules("t", {"Eğitim": {"type": "allowed", "values": ["Evet", "Hayır"]}})
        st.session_state["db"] = db
    data_explorer.render(st.session_state["db"])


def _button(at, text):
    return next(b for b in at.button if text in b.label)


def test_one_click_gives_every_duplicate_group_the_same_choice():
    at = AppTest.from_function(_feedback_page, default_timeout=60).run()
    actions = lambda: list(next(d.value for d in at.dataframe if "copies" in d.value.columns)["action"])  # noqa: E731
    assert actions() == ["Keep all copies (flagged)"] * 3
    at.button(key="all_dups_0_t").click().run()
    assert actions() == ["Keep first, drop repeats"] * 3
    db = at.session_state["db"]
    assert not db.has_cleaned("t")                                       # nothing changes before Apply
    at.button(key="apply_dups_t").click().run()
    assert not at.exception and len(db.get_cleaned("t")) == 8
    at.button(key="all_dups_1_t").click().run()
    at.button(key="apply_dups_t").click().run()
    assert not at.exception and len(db.get_cleaned("t")) == 11


def test_dropping_a_row_that_text_check_already_corrected_needs_a_confirmation():
    from modules import data_cleaning as clean
    at = AppTest.from_function(_feedback_page, default_timeout=60).run()
    db = at.session_state["db"]
    raw = db.get_table("t")
    db.save_cleaned("t", *clean.apply_operations(raw, [{"op": "rule_drop", "row": 3, "column": "Eğitim"}]))
    at.run()
    assert not at.warning or not any("already corrected" in w.value for w in at.warning)      # not corrected yet
    _button(at, "Approve and create cleaned table").click().run()
    assert any("Still dropped" in w.value and "row 3" in w.value for w in at.warning)         # said right away
    warning = next(w.value for w in at.warning if "already corrected" in w.value)
    assert "Row 3" in warning and "'Hayır'" in warning and "whole row" in warning
    assert at.button(key="apply_rules_t").disabled
    next(c for c in at.checkbox if "do it anyway" in c.label).check().run()
    assert not at.exception and not at.button(key="apply_rules_t").disabled


def test_only_drop_and_blank_on_a_corrected_value_are_warned_about():
    from ui.data_explorer import _lost_corrections
    corrected = {(3, "Eğitim"): "Hayır"}
    row = {"excel_row": 3, "column": "Eğitim", "value": "Hayir", "action": "Drop whole row"}
    assert len(_lost_corrections([row, {**row, "excel_row": 5}], corrected)) == 1
    assert "blank" in _lost_corrections([{**row, "action": "Exclude value (set blank)"}], corrected)[0]
    assert _lost_corrections([{**row, "action": "Keep flagged"}, {**row, "action": "Replace with value"}], corrected) == []
    per_column = {"column": "Eğitim", "violations": 600, "action": "Drop whole row"}
    assert "1 value already corrected" in _lost_corrections([per_column], corrected)[0]


def test_help_is_its_own_page_and_not_on_the_overview():
    at = AppTest.from_function(_page, args=("overview", True), default_timeout=60).run()
    assert not at.expander and not any("on this computer" in m.value for m in at.markdown)
    at = AppTest.from_function(_page, args=("help", True), default_timeout=60).run()
    assert any("on this computer" in m.value for m in at.markdown)


# ---------- statistics page ----------
def _stats_page(section: str):
    at = AppTest.from_function(_page, args=("statistics", True), default_timeout=60).run()
    return at.radio(key="stats_section").set_value(section).run()


def test_statistics_can_leave_out_values_that_break_a_rule():
    at = _stats_page("All columns")
    top = lambda: next(d.value for d in at.dataframe if "skewness" in d.value.columns).set_index("column")["max"]  # noqa: E731
    assert top()["Memnuniyet (1-5)"] == 9 and any("break your rules" in w.value for w in at.warning)
    assert any("repeat an earlier row" in w.value for w in at.warning)
    next(c for c in at.checkbox if "break your rules" in c.label).check().run()
    assert not at.exception and top()["Memnuniyet (1-5)"] == 5


@pytest.mark.parametrize("a, b, expected", [
    ("Memnuniyet (1-5)", "Şehir", "Kruskal-Wallis"), ("Memnuniyet (1-5)", "Tavsiye (0-10)", "Spearman rho"),
    ("Şehir", "Tekrar alım niyeti", "Chi-squared"), ("Tekrar alım niyeti", "Tavsiye (0-10)", "Mann-Whitney U")])
def test_two_columns_choose_the_test_from_the_kind_of_columns(a, b, expected):
    at = _stats_page("Two columns")
    next(s for s in at.selectbox if s.label == "First column").set_value(a).run()
    next(s for s in at.selectbox if s.label == "Second column").set_value(b).run()
    assert not at.exception and any(expected in d.value.astype(str).to_string() for d in at.dataframe)
    assert any(e.label == "What does this mean?" and len(e.markdown) == 4 for e in at.expander)


def test_every_column_can_be_described_and_correlated():
    at = _stats_page("One column")
    box = next(s for s in at.selectbox if s.label == "Column")
    assert "Tarih" not in box.options and "Katılımcı No" not in box.options
    for col in box.options:
        next(s for s in at.selectbox if s.label == "Column").set_value(col).run()
        assert not at.exception, col
    at.radio(key="stats_section").set_value("Correlations").run()
    assert not at.exception and any("corrected p" in d.value.columns for d in at.dataframe)
    assert any(e.label == "What does this mean?" and len(e.markdown) == 4 for e in at.expander)


def test_statistics_page_survives_a_continuous_column_and_odd_tables():
    from modules.demo_data import build_demo
    at = AppTest.from_function(_page, args=("statistics", False), default_timeout=60).run()
    db = at.session_state["db"]
    db.load_dataframe(build_demo()["sales"], "sales", "x")
    db.load_dataframe(pd.DataFrame({"note": [f"n{i}" for i in range(30)]}), "text_only", "x")
    db.load_dataframe(pd.DataFrame({"v": [1.5], "w": [2.5]}), "one_row", "x")
    at.run()
    for table in ("sales", "text_only", "one_row"):
        at.selectbox(key="stats_table").set_value(table).run()
        for section in ("All columns", "One column", "Two columns", "Correlations"):
            at.radio(key="stats_section").set_value(section).run()
            assert not at.exception, (table, section)


def test_statistics_warns_when_one_group_is_spelled_in_two_ways():
    at = _stats_page("Two columns")                                    # Şehir holds 'Ankara' and 'ankara '
    assert any("Şehir" in w.value and "spelled" in w.value for w in at.warning)


# ---------- one choice for all rows, also in Missing and Rules (BL-044) ----------
def _bulk_page() -> None:
    import pandas as pd
    import streamlit as st

    from modules.database_manager import DatabaseManager
    from ui import data_explorer

    if "db" not in st.session_state:
        db = DatabaseManager(":memory:")
        db.load_dataframe(pd.DataFrame({
            "no": range(8), "Şehir": ["İzmir", None, "Bursa", "İzmir", "Van", "Van", "Van", "Van"],
            "puan": [1, 2, None, 99, 0, 3, 3, 3], "Eğitim": ["Evet", "Hayır", "Evet", "Hayır", "Evet", "Hayır", "Hayir", "Evet"]}),
            "t", "t.csv")
        db.save_rules("t", {"puan": {"type": "range", "min": 1, "max": 5},
                            "Eğitim": {"type": "allowed", "values": ["Evet", "Hayır"]}})
        st.session_state["db"] = db
    data_explorer.render(st.session_state["db"])


def _decisions(at, column: str) -> list[str]:
    return list(next(d.value for d in at.dataframe if {"action", column} <= set(d.value.columns))["action"])


def test_all_blanks_can_get_the_same_choice():
    at = AppTest.from_function(_bulk_page, default_timeout=60).run()
    db = at.session_state["db"]
    _button(at, "Drop rows with a blank here").click().run()
    assert set(_decisions(at, "blank_cells")) == {"Drop rows with a blank here"} and not db.has_cleaned("t")
    at.button(key="apply_missing_t").click().run()
    assert not at.exception and len(db.get_cleaned("t")) == 6
    _button(at, "Keep blank").click().run()
    at.button(key="apply_missing_t").click().run()
    assert not at.exception and len(db.get_cleaned("t")) == 8


def test_all_rule_violations_can_get_the_same_choice_but_corrected_values_are_kept():
    at = AppTest.from_function(_bulk_page, default_timeout=60).run()
    _button(at, "Approve and create cleaned table").click().run()                    # Hayir -> Hayır, row 8
    _button(at, "Drop whole row").click().run()
    assert _decisions(at, "problem") == ["Drop whole row"] * 2 + ["Keep flagged"]
    assert not at.button(key="apply_rules_t").disabled                               # so nothing to confirm
    at.button(key="apply_rules_t").click().run()
    cleaned = at.session_state["db"].get_cleaned("t")
    assert not at.exception and cleaned["no"].tolist() == [0, 1, 2, 5, 6, 7] and "Hayir" not in set(cleaned["Eğitim"])
    assert not any("All rows were set" in c.value for c in at.caption)               # saved: back to the normal view


# ---------- statistics explained (BL-045) ----------
@pytest.mark.parametrize("section, second", [("All columns", None), ("One column", None), ("Correlations", None),
                                             ("Two columns", "Şehir"), ("Two columns", "Tavsiye (0-10)")])
def test_every_term_in_a_statistics_table_is_explained(section, second):
    import json
    at = _stats_page(section)
    if second:
        next(s for s in at.selectbox if s.label == "Second column").set_value(second).run()
    assert at.dataframe
    for table in at.dataframe:
        info = json.loads(table.proto.columns)
        for c in table.value.columns:
            assert info[c].get("help"), c


def test_confidence_interval_is_not_rounded_to_one_decimal():
    at = AppTest.from_function(_page, args=("statistics", False), default_timeout=60).run()
    at.session_state["db"].load_dataframe(pd.DataFrame({"v": [2, 4, 4, 4, 5, 5, 7, 9]}), "t", "x")
    at.run()
    table = next(d.value for d in at.dataframe if "skewness" in d.value.columns)
    assert table["95% CI"][0] == "3.213 to 6.787"                        # 5 -+ 2.3646 * 2.1381 / sqrt(8)


def test_correlations_says_why_columns_are_not_in_the_list():
    at = _stats_page("Correlations")
    assert any("Şehir" in c.value and "looks like an ID" in c.value and "2 columns" in c.value for c in at.caption)


# ---------- dates stored as text (BL-053) ----------
def _dates_page() -> None:
    import pandas as pd
    import streamlit as st

    from modules.database_manager import DatabaseManager
    from ui import data_explorer

    if "db" not in st.session_state:
        db = DatabaseManager(":memory:")
        db.load_dataframe(pd.DataFrame({
            "sure": ["15.01.2026", "03.04.2026", "31.02.2026", None, "20.05.2026", "21.05.2026"],
            "unsure": ["03/04/2026", "05/06/2026", "01/02/2026", "03/04/2026", "07/08/2026", None]}), "t", "t.csv")
        st.session_state["db"] = db
    data_explorer.render(st.session_state["db"])


def test_text_dates_are_converted_only_after_a_choice_and_approval():
    at = AppTest.from_function(_dates_page, default_timeout=60).run()
    db = at.session_state["db"]
    assert at.selectbox(key="date_t_sure").value.startswith("Day first: 03.04.2026 is 03 April 2026")
    assert at.selectbox(key="date_t_unsure").value is None and not db.has_cleaned("t")
    assert any("31\\.02\\.2026" in w.value and "blank" in w.value for w in at.warning)
    at.button(key="apply_dates_t").click().run()
    assert not at.exception
    types = db.get_cleaned("t").dtypes
    assert types["sure"].kind == "M" and types["unsure"].kind != "M"          # not decided: still text
    at.selectbox(key="date_t_unsure").set_value(at.selectbox(key="date_t_unsure").options[1]).run()
    at.button(key="apply_dates_t").click().run()
    assert not at.exception and db.get_cleaned("t")["unsure"][0] == pd.Timestamp(2026, 3, 4)
    assert db.get_table("t")["unsure"][0] == "03/04/2026"
    for name in ("date_t_sure", "date_t_unsure"):                             # back to text
        at.selectbox(key=name).set_value("Keep as text").run()
    at.button(key="apply_dates_t").click().run()
    assert not at.exception and db.get_cleaned("t")["sure"][0] == "15.01.2026"


def test_a_blank_in_a_converted_column_cannot_be_filled_with_something_else():
    at = AppTest.from_function(_dates_page, default_timeout=60).run()
    at.button(key="apply_dates_t").click().run()
    at.session_state["missing_editor_t_0"] = {"edited_rows": {0: {"action": "Fill with a value", "fill_value": "yok"}}}
    at.button(key="apply_missing_t").click().run()
    assert not at.exception and any("enter a date" in e.value for e in at.error)


def _spaces_page() -> None:
    import pandas as pd
    import streamlit as st

    from modules.database_manager import DatabaseManager
    from ui import data_explorer

    if "db" not in st.session_state:
        db = DatabaseManager(":memory:")
        db.load_dataframe(pd.DataFrame({"id": range(5), "item": ["Tea Bag "] * 3 + ["TEA BAG", "Cup"]}), "t", "t.csv")
        st.session_state["db"] = db
    data_explorer.render(st.session_state["db"])


def test_the_kept_spelling_never_has_extra_spaces():
    at = AppTest.from_function(_spaces_page, default_timeout=60).run()
    assert any("Tea Bag␣" in m.value for m in at.markdown)                   # a trailing space can be seen
    assert at.selectbox(key="keep_t_0").value == "Tea Bag"                   # not 'Tea Bag ', the most common one
    next(b for b in at.button if "Approve and create cleaned table" in b.label).click().run()
    assert at.session_state["db"].get_cleaned("t")["item"].tolist() == ["Tea Bag"] * 4 + ["Cup"]
    at.radio(key="view_t").set_value("Cleaned").run()
    assert not at.exception and _cards(at)["Text check"] == "0"


def test_only_extra_spaces_are_marked():
    from ui.common import show_spaces
    assert show_spaces(" PINK  POLKADOT PLATE ") == "'␣PINK␣␣POLKADOT PLATE␣'"
    assert show_spaces("PINK POLKADOT PLATE") == "'PINK POLKADOT PLATE'"
