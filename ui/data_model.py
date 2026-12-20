import streamlit as st

from modules import data_modeling as dm
from modules.database_manager import DatabaseManager


def render(db: DatabaseManager) -> None:
    st.header("Data Model")
    st.caption("Step 1 of the model: which column identifies each row of a table (its key). A key has no blanks "
               "and no repeats, like a customer number. These are suggestions to check; nothing is changed. "
               "Relationships between tables come next.")
    datasets = db.list_datasets()
    if datasets.empty:
        st.info("Upload a file on the Data Explorer page to start.")
        return
    for table in datasets["table_name"]:
        cleaned = db.has_cleaned(table)
        df = db.get_cleaned(table) if cleaned else db.get_table(table)
        st.subheader(table)
        st.caption(f"{'Cleaned copy' if cleaned else 'Original'}: {len(df):,} rows, {len(df.columns)} columns.")
        keys = dm.key_candidates(df)
        if keys.empty:
            st.info("No single column identifies every row (each one has a blank or a repeat). This is normal for "
                    "a table of events such as survey answers or sales lines; a key may also need two columns.")
        else:
            st.dataframe(keys, width="stretch", hide_index=True)
