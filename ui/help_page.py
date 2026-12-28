import streamlit as st

from modules.database_manager import DatabaseManager
from ui.common import STEPS
from ui.style import page_title


def render(db: DatabaseManager) -> None:
    page_title("Help")
    st.subheader("How to use this app")
    st.markdown(STEPS)
    st.subheader("Where is my data?")
    st.markdown(f"Only on this computer, in this file: `{db.status()['path']}`")
