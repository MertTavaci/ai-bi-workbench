import streamlit as st

from modules.database_manager import DatabaseManager


def render(db: DatabaseManager) -> None:
    st.title("Overview")
    status = db.status()
    c1, c2, c3 = st.columns(3)
    c1.metric("Datasets loaded", status["tables"])
    c2.metric("Total rows", f"{status['total_rows']:,}")
    c3.metric("Database", "Connected")
    st.caption(f"Database file: `{status['path']}`")

    datasets = db.list_datasets()
    st.subheader("Loaded datasets")
    if datasets.empty:
        st.info("Nothing loaded yet. Go to **Data Explorer** to upload a CSV or Excel file.")
    else:
        st.dataframe(datasets, use_container_width=True, hide_index=True)
