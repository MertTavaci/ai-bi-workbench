"""Small widgets shared by several pages."""
import streamlit as st

from modules import demo_data
from modules.database_manager import DatabaseManager


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}" if n == 1 else f"{n:,} {word}s"


def pick_table(container, names: list[str], key: str) -> str:
    """Table selectbox that remembers the choice on every page. Streamlit forgets a widget that is not on the
    current page, so the choice is also kept in 'current_table'."""
    if st.session_state.get(key) not in names:
        current = st.session_state.get("current_table")
        st.session_state[key] = current if current in names else names[0]
    table = container.selectbox("Table", names, key=key)
    st.session_state["current_table"] = table
    return table


def _load_demo(db: DatabaseManager) -> None:
    demo = demo_data.build_demo()
    if set(demo) <= set(db.list_datasets()["table_name"]):        # a double click would add customers_2 etc.
        return
    names = [db.load_dataframe(df, name, "demo_data (built in)") for name, df in demo.items()]
    st.session_state["demo_flash"] = f"Demo tables loaded: {', '.join(names)}."


def demo_button(db: DatabaseManager) -> None:
    """Offer the demo data until it is loaded."""
    if not set(demo_data.build_demo()) <= set(db.list_datasets()["table_name"]):
        st.button("Load demo data (customers, products, sales)", on_click=_load_demo, args=(db,),
                  help="Three small tables with problems put in on purpose, to try every page.")
    flash = st.session_state.pop("demo_flash", None)
    if flash:
        st.success(flash)
