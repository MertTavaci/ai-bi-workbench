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
    from ui import data_explorer, data_model, overview, powerbi, sql_workbench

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
             "sql_workbench": sql_workbench, "powerbi": powerbi}
    pages[page_name].render(st.session_state["db"])


PAGES = ["overview", "data_explorer", "data_model", "sql_workbench", "powerbi"]


@pytest.mark.parametrize("with_data", [False, True], ids=["empty", "survey"])
@pytest.mark.parametrize("page", PAGES)
def test_page_renders(page, with_data):
    at = AppTest.from_function(_page, args=(page, with_data), default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]


def test_sql_workbench_runs_the_default_query():
    at = AppTest.from_function(_page, args=("sql_workbench", True), default_timeout=60).run()
    at.button[0].click().run()                                  # "Run query" on the prefilled SELECT
    assert not at.exception and not at.error
    assert any("row(s) in" in c.value for c in at.caption)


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
    at.button[0].click().run()                                   # a second click does not load copies
    assert any("already loaded" in m.value for m in at.success) and len(at.session_state["db"].list_datasets()) == 3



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
