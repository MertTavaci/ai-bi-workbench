import pandas as pd
import streamlit as st

from modules import data_modeling as dm
from modules.database_manager import DatabaseManager
from ui.common import demo_button
from ui.style import page_title


def render(db: DatabaseManager) -> None:
    page_title("Data Model")
    st.caption("Which column identifies each row of a table (its key), and which columns point from one table to "
               "a key of another (relationships). These are suggestions to check: confirm or reject each relationship; your data is not changed.")
    demo_button(db)
    datasets = db.list_datasets()
    if datasets.empty:
        st.info("Upload a file on the Data Explorer page, or load the demo data, to start.")
        return

    tables, keys, without = {}, [], []
    st.subheader("Keys")
    for table in datasets["table_name"]:
        cleaned = db.has_cleaned(table)
        df = tables[table] = db.get_cleaned(table) if cleaned else db.get_table(table)
        found = dm.key_candidates(df)
        if found.empty:
            without.append(f"{table} ({'cleaned copy' if cleaned else 'original'})")
        else:
            found.insert(0, "table", table)
            found.insert(1, "version", "cleaned copy" if cleaned else "original")
            keys.append(found)
    if keys:
        st.dataframe(pd.concat(keys, ignore_index=True), width="stretch", hide_index=True)
    if without:
        st.caption(f"No single column identifies every row of **{', '.join(without)}** (each one has a blank or a "
                   "repeat). This is normal for a table of events such as survey answers or sales lines; a key may "
                   "also need two columns.")

    st.subheader("Relationships")
    if len(tables) < 2:
        st.info("Relationships connect two tables: upload or load at least two.")
        return
    rels = dm.find_relationships(tables)
    decided = db.list_relationships()
    decided = decided[decided["from_table"].isin(tables) & decided["to_table"].isin(tables)]   # binned: hidden
    pending = dm.undecided_relationships(rels, decided)
    if rels.empty and decided.empty:
        st.info("No column was found whose name and values point to a key of another table.")
        return
    if not pending.empty:
        st.caption("Each row reads: many rows of from_table point to one row of to_table. Orphan rows have a value "
                   "that is missing from to_table, like #N/A from XLOOKUP; Power BI shows them under a blank item.")
        st.dataframe(pending, width="stretch", hide_index=True)
        if (pending["orphan_rows"] > 0).any():
            st.warning("Some relationships have orphan rows. Check whether the missing values should be added to "
                       "the table they point to, or whether they are typos.")
        options = {_label(r): r for r in pending[dm.REL_KEY].itertuples(index=False, name=None)}
        st.selectbox("Suggested relationship to decide on", list(options), key="rel_pick")
        left, right = st.columns(2)
        left.button("Confirm", on_click=_decide, args=(db, options, "confirmed"), width="stretch",
                    type="primary",
                    help="Keep this link; the decision is saved in the database.")
        right.button("Reject", on_click=_decide, args=(db, options, "rejected"), width="stretch",
                     help="Not a real link (for example numbers that only match by chance); it is not suggested again.")
    if not decided.empty:
        st.markdown("**Decided relationships**")
        # Current match figures for links that are still found; a confirmed link stays even if its data changed.
        st.dataframe(decided.drop(columns="decided_at").merge(rels.drop(columns="reason"), on=dm.REL_KEY, how="left"),
                     width="stretch", hide_index=True)
        if decided.merge(rels, on=dm.REL_KEY, how="left")["cardinality"].isna().any():
            st.caption("Blank figures: the link is no longer found in the data (a column was renamed or its values "
                       "changed). The decision is kept; undo it if it no longer applies.")
        done = {_label(r): r for r in decided[dm.REL_KEY].itertuples(index=False, name=None)}
        st.selectbox("Decided relationship to undo", list(done), key="rel_undo")
        st.button("Undo decision", on_click=_undo, args=(db, done),
                  help="Forget the decision; the link is suggested again if it is still found.")
        confirmed = decided[decided["status"] == "confirmed"]
        if not confirmed.empty:
            st.subheader("Star schema")
            st.caption("From the confirmed relationships: fact tables hold the events you count and sum, dimension "
                       "tables describe them. The Power BI package includes this as model.md.")
            st.dataframe(dm.table_roles(list(tables), confirmed), width="stretch", hide_index=True)


def _label(key: tuple) -> str:
    from_table, from_column, to_table, to_column = key
    return f"{from_table}.{from_column} → {to_table}.{to_column}"


def _decide(db: DatabaseManager, options: dict, status: str) -> None:
    db.save_relationship(*options[st.session_state["rel_pick"]], status)


def _undo(db: DatabaseManager, done: dict) -> None:
    db.delete_relationship(*done[st.session_state["rel_undo"]])
