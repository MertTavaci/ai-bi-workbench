"""Entry point: streamlit run app.py"""
import streamlit as st

from modules.database_manager import DatabaseLocked, DatabaseManager
from ui import data_explorer, data_model, help_page, overview, powerbi, sql_workbench, statistics, style

st.set_page_config(page_title="BI Workbench", page_icon="📊", layout="wide")


@st.cache_resource
def get_db() -> DatabaseManager:
    """One shared connection for the whole app process (Streamlit reruns the script constantly)."""
    return DatabaseManager()


PAGES = {
    "Overview": overview.render,
    "Data Explorer": data_explorer.render,
    "Statistics": statistics.render,
    "Data Model": data_model.render,
    "SQL Workbench": sql_workbench.render,
    "Power BI": powerbi.render,
    "Help": help_page.render,
}

try:
    db = get_db()
except DatabaseLocked as exc:   # not cached, so reloading the page tries again
    st.error(str(exc))
    st.stop()
st.sidebar.title("BI Workbench")
page = st.sidebar.radio("Navigate", list(PAGES), format_func=style.menu_label, label_visibility="collapsed", width="stretch")
style.apply(page)
PAGES[page](db)
