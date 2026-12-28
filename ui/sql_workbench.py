import streamlit as st

import config
from modules import ai_assistant, sql_engine
from modules.database_manager import DatabaseManager
from modules.sql_validator import validate_sql
from ui.common import plural
from ui.style import page_title


def _load(sql: str) -> None:
    """Button callback: put a query into the editor. (Widget state may only be changed in a callback.)"""
    st.session_state["sql_text"] = sql


def _generate(db: DatabaseManager) -> None:
    """Button callback: ask the AI and put its SQL in the editor for REVIEW. Nothing is executed here."""
    schema = ai_assistant.schema_overview(db, include_values=st.session_state.get("ai_values", False))
    result = ai_assistant.ask_for_sql(st.session_state.get("ai_question", ""), schema)
    st.session_state["ai_result"] = result
    if result.sql:
        st.session_state["sql_text"] = result.sql
        st.session_state["ai_sql"] = result.sql


def _ai_section(db: DatabaseManager, allowed: set[str]) -> None:
    with st.expander("Ask in plain English (AI, optional)", expanded=False):
        if not ai_assistant.is_configured():
            st.info(ai_assistant.unavailable_reason() + " Everything else in the app works without it.")
            return
        st.text_input("Your question", key="ai_question",
                      placeholder="for example: which city has the highest average satisfaction?")
        st.checkbox("Also send category values (like city names) so the AI spells them correctly",
                    key="ai_values", value=False,
                    help=f"Sends the distinct values of text columns that have {config.AI_MAX_CATEGORY_VALUES} or fewer "
                         "of them. These are real "
                         "values from your data (in a small table they can be names), so leave this off unless "
                         "that is fine. Without it the AI sees only table and column names, types and row counts.")
        st.button("Generate SQL", on_click=_generate, args=(db,))
        result = st.session_state.get("ai_result")
        if result is None:
            return
        if result.error:
            st.error(result.error)
            return
        if result.explanation:
            st.markdown(result.explanation)
        if result.sql:
            check = validate_sql(result.sql, allowed)
            if check.ok:
                st.success("Passed the safety check. The SQL is in the editor below: read it, then press Run.")
            else:
                st.error(f"Blocked by the safety check: {check.error} "
                         "The SQL is in the editor for you to read, but it will not run.")
        with st.expander("What was sent to the AI"):
            st.code(result.prompt)
            st.caption(f"Model: {ai_assistant.AI_MODEL}. The AI never sees your rows, only this structure.")


def render(db: DatabaseManager) -> None:
    page_title("SQL Workbench")
    mapping = db.refresh_sql_views()
    if mapping.empty:
        st.info("No data yet. Load a file in **Data Explorer** first.")
        return

    with st.expander("Available tables and columns", expanded=True):
        st.caption("Use these names in your SQL. Column names are simplified (lowercase, no spaces or brackets). "
                   "A table marked **cleaned** reads your cleaned copy; a table ending in `_original` reads the "
                   "untouched upload. Only SELECT queries are allowed.")
        st.dataframe(mapping.rename(columns={"view": "table to use in SQL"}), hide_index=True, width="stretch",
                     height=config.SQL_NAMES_HEIGHT_PX)

    _ai_section(db, set(mapping["view"]))

    first_table = mapping["view"].iloc[0]
    if "sql_text" not in st.session_state:
        st.session_state["sql_text"] = f"SELECT *\nFROM {first_table}\nLIMIT 10"
    st.text_area("SQL", key="sql_text", height=180)

    run, save_name, save = st.columns([1, 3, 1], vertical_alignment="bottom")
    if run.button("Run query", icon=":material/play_arrow:", type="primary", width="stretch"):
        sql_now = st.session_state["sql_text"]
        source = "ai" if sql_now == st.session_state.get("ai_sql") else "manual"   # unchanged AI SQL is logged as 'ai'
        st.session_state["last_result"] = sql_engine.run_user_query(db, sql_now, source=source)
    name = save_name.text_input("Save this query as", key="save_name",
                                placeholder="for example: average satisfaction by city")
    if save.button("Save", icon=":material/save:", width="stretch"):
        if name.strip() and st.session_state["sql_text"].strip():
            db.save_query(name, st.session_state["sql_text"])
            st.toast(f"Saved '{name.strip()}'")
        else:
            st.warning("Give the query a name first.")

    result = st.session_state.get("last_result")
    if result is not None:
        if result.error:
            st.error(result.error)
        else:
            st.caption(f"{plural(len(result.df), 'row')} in {result.elapsed_ms:.1f} ms")
            if result.truncated:
                st.warning("Only the first 1,000 rows are shown. Add a LIMIT or a WHERE to narrow the query.")
            st.dataframe(result.df, width="stretch", hide_index=True)

    saved = db.list_saved_queries()
    with st.expander(f"Saved queries ({len(saved)})"):
        if saved.empty:
            st.caption("Nothing saved yet.")
        else:
            pick = st.selectbox("Saved query", saved["name"], key="saved_pick")
            sql_of_pick = saved.loc[saved["name"] == pick, "sql_text"].iloc[0]
            st.code(sql_of_pick, language="sql")
            a, b = st.columns(2)
            a.button("Load into editor", on_click=_load, args=(sql_of_pick,), width="stretch")
            if b.button("Delete saved query", width="stretch"):
                db.delete_saved_query(pick)
                st.rerun()

    history = db.list_history(10)
    with st.expander("History (last 10)"):
        if history.empty:
            st.caption("No queries run yet.")
        for r in history.itertuples():
            left, right = st.columns([6, 1], vertical_alignment="center")
            left.code(r.sql_text, language="sql")
            right.button("Load", key=f"hist_{r.id}", on_click=_load, args=(r.sql_text,))
            left.caption(("✅ " if r.succeeded else "❌ ") + f"{r.executed_at:%Y-%m-%d %H:%M}"
                         + (f" · {r.duration_ms:.1f} ms" if r.duration_ms == r.duration_ms and r.duration_ms else ""))
