import streamlit as st

from modules.database_manager import DatabaseManager
from ui.common import demo_button

STEPS = """
1. **Data Explorer**: upload a CSV or Excel file, see its problems and approve the fixes. The original is never changed.
2. **Data Model**: with two or more tables, confirm how they are linked.
3. **SQL Workbench**: ask questions with SQL.
4. **Power BI**: download the data with ready-made DAX measures.
"""


def render(db: DatabaseManager) -> None:
    st.title("Overview")
    datasets = db.list_datasets()
    if datasets.empty:
        st.markdown("From a raw file to a Power BI-ready package, in four steps:")
        st.markdown(STEPS)
        st.info("Nothing loaded yet. Upload a file on the **Data Explorer** page, or try the demo data.")
        demo_button(db)
        return

    status = db.status()
    cleaned = [db.has_cleaned(t) for t in datasets["table_name"]]
    c1, c2, c3 = st.columns(3)
    c1.metric("Tables", status["tables"])
    c2.metric("Total rows", f"{status['total_rows']:,}")
    c3.metric("Tables with a cleaned copy", sum(cleaned))

    st.subheader("Loaded tables")
    shown = datasets.assign(cleaned=["Yes" if c else "Not yet" for c in cleaned])
    shown["sheet_name"] = shown["sheet_name"].fillna("")
    st.dataframe(shown[["table_name", "row_count", "column_count", "cleaned", "source_file", "sheet_name",
                        "uploaded_at"]], width="stretch", hide_index=True,
                 column_config={"table_name": "table", "row_count": "rows", "column_count": "columns",
                                "cleaned": "cleaned copy", "source_file": "file", "sheet_name": "sheet",
                                "uploaded_at": st.column_config.DatetimeColumn("loaded", format="YYYY-MM-DD HH:mm")})
    demo_button(db)
    with st.expander("How to use this app"):
        st.markdown(STEPS)
    with st.expander("Where is my data?"):
        st.markdown(f"Only on this computer, in this file: `{status['path']}`")
