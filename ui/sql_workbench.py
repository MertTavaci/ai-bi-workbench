import streamlit as st

from modules import sql_engine
from modules.database_manager import DatabaseManager


def _load(sql: str) -> None:
    """Button callback: put a query into the editor. (Widget state may only be changed in a callback.)"""
    st.session_state["sql_text"] = sql


def render(db: DatabaseManager) -> None:
    st.title("SQL Workbench")
    mapping = db.refresh_sql_views()
    if mapping.empty:
        st.info("No data yet. Load a file in **Data Explorer** first.")
        return

    with st.expander("Available tables and columns", expanded=True):
        st.caption("Use these names in your SQL. Column names are simplified (lowercase, no spaces or brackets). "
                   "A table marked **cleaned** reads your cleaned copy; a table ending in `_original` reads the "
                   "untouched upload. Only SELECT queries are allowed.")
        st.dataframe(mapping.rename(columns={"view": "table to use in SQL"}), hide_index=True, width="stretch")

    first_table = mapping["view"].iloc[0]
    if "sql_text" not in st.session_state:
        st.session_state["sql_text"] = f"SELECT *\nFROM {first_table}\nLIMIT 10"
    st.text_area("SQL", key="sql_text", height=180)

    run, save_name, save = st.columns([1, 3, 1], vertical_alignment="bottom")
    if run.button("▶ Run query", width="stretch"):
        st.session_state["last_result"] = sql_engine.run_user_query(db, st.session_state["sql_text"])
    name = save_name.text_input("Save this query as", key="save_name", placeholder="for example: average satisfaction by city")
    if save.button("💾 Save", width="stretch"):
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
            st.caption(f"{len(result.df):,} row(s) in {result.elapsed_ms:.1f} ms")
            if result.truncated:
                st.warning("Only the first 1,000 rows are shown. Add a LIMIT or a WHERE to narrow the query.")
            st.dataframe(result.df, width="stretch")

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
