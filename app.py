"""Entry point: streamlit run app.py"""
import streamlit as st

from modules.database_manager import DatabaseLocked, DatabaseManager
from ui import data_explorer, data_model, help_page, overview, powerbi, sql_workbench, statistics

st.set_page_config(page_title="BI Workbench", page_icon="📊", layout="wide")

CSS = """
<style>
  .block-container {padding-top: 2rem; max-width: 1300px;}
  [data-testid="stMetric"] {background: rgba(128,128,128,.08); border: 1px solid rgba(128,128,128,.2);
                            padding: .8rem 1rem; border-radius: 8px;}
  h1, h2, h3 {letter-spacing: -0.01em;}
  textarea[aria-label="SQL"] {font-family: monospace;}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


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
st.sidebar.title("📊 BI Workbench")
page = st.sidebar.radio("Navigate", list(PAGES), label_visibility="collapsed")
st.sidebar.caption("Data prep, statistics, SQL, AI assist and Power BI export")
PAGES[page](db)
