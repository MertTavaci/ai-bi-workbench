import streamlit as st

from modules import data_modeling as dm
from modules import demo_data
from modules.database_manager import DatabaseManager


def _load_demo(db: DatabaseManager) -> None:
    demo = demo_data.build_demo()
    if set(demo) <= set(db.list_datasets()["table_name"]):        # a second click would add customers_2 etc.
        st.session_state["model_flash"] = "The demo tables are already loaded."
        return
    names = [db.load_dataframe(df, name, "demo_data (built in)") for name, df in demo.items()]
    st.session_state["model_flash"] = f"Demo tables loaded: {', '.join(names)}."


def render(db: DatabaseManager) -> None:
    st.header("Data Model")
    st.caption("Which column identifies each row of a table (its key), and which columns point from one table to "
               "a key of another (relationships). These are suggestions to check; nothing is changed.")
    st.button("Load demo data (customers, products, sales)", on_click=_load_demo, args=(db,),
              help="Three small tables with problems put in on purpose, to try every page.")
    flash = st.session_state.pop("model_flash", None)
    if flash:
        st.success(flash)
    datasets = db.list_datasets()
    if datasets.empty:
        st.info("Upload a file on the Data Explorer page, or load the demo data, to start.")
        return

    tables = {}
    st.subheader("Keys")
    for table in datasets["table_name"]:
        cleaned = db.has_cleaned(table)
        df = tables[table] = db.get_cleaned(table) if cleaned else db.get_table(table)
        st.markdown(f"**{table}** · {'cleaned copy' if cleaned else 'original'}: "
                    f"{len(df):,} rows, {len(df.columns)} columns")
        keys = dm.key_candidates(df)
        if keys.empty:
            st.caption("No single column identifies every row (each one has a blank or a repeat). This is normal "
                       "for a table of events such as survey answers or sales lines; a key may also need two columns.")
        else:
            st.dataframe(keys, width="stretch", hide_index=True)

    st.subheader("Relationships")
    if len(tables) < 2:
        st.info("Relationships connect two tables: upload or load at least two.")
        return
    rels = dm.find_relationships(tables)
    if rels.empty:
        st.info("No column was found whose name and values point to a key of another table.")
        return
    st.caption("Each row reads: many rows of from_table point to one row of to_table. Orphan rows have a value "
               "that is missing from to_table, like #N/A from XLOOKUP; Power BI shows them under a blank item.")
    st.dataframe(rels, width="stretch", hide_index=True)
    if (rels["orphan_rows"] > 0).any():
        st.warning("Some relationships have orphan rows. Check whether the missing values should be added to the "
                   "table they point to, or whether they are typos.")
