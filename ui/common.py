"""Small widgets shared by several pages."""
import re

import streamlit as st

from modules import demo_data
from modules.database_manager import DatabaseManager

STEPS = """
1. **Data Explorer**: upload a CSV or Excel file, see its problems and approve the fixes. The original is never changed.
2. **Statistics**: describe the columns, compare groups and look for links between columns.
3. **Data Model**: with two or more tables, confirm how they are linked.
4. **SQL Workbench**: ask questions with SQL.
5. **Power BI**: download the data with ready-made DAX measures.
"""


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}" if n == 1 else f"{n:,} {word}s"


def plain(text: str) -> str:
    """Data shown inside markdown: characters such as * or $ must not be read as formatting."""
    return re.sub(r"([\\`*_{}\[\]()#+.!|~$<>:-])", r"\\\1", text)


def show_spaces(text: str) -> str:
    """The value in quotes with its extra spaces as ␣: a web page shows two spaces as one, so 'A  B' would look like 'A B'."""
    return repr(re.sub(r"^ +| +$| {2,}", lambda m: "␣" * len(m.group()), text))


def pick_table(container, names: list[str], key: str) -> str:
    """Table selectbox that remembers the choice on every page. Streamlit forgets a widget that is not on the
    current page, so the choice is also kept in 'current_table'."""
    if st.session_state.get(key) not in names:
        current = st.session_state.get("current_table")
        st.session_state[key] = current if current in names else names[0]
    table = container.selectbox("Table", names, key=key)
    st.session_state["current_table"] = table
    return table


def _demo_loaded(db: DatabaseManager) -> tuple[bool, list[str]]:
    """(are all demo names taken, which of them are in the bin). A binned table still holds its name, so loading
    again would add customers_2 and so on."""
    demo, binned = set(demo_data.build_demo()), set(db.list_bin()["table_name"])
    return demo <= set(db.list_datasets()["table_name"]) | binned, sorted(demo & binned)


def _load_demo(db: DatabaseManager) -> None:
    if _demo_loaded(db)[0]:                                       # a double click
        return
    names = [db.load_dataframe(df, name, "demo_data (built in)") for name, df in demo_data.build_demo().items()]
    st.session_state["demo_flash"] = f"Demo tables loaded: {', '.join(names)}."


def demo_button(db: DatabaseManager) -> None:
    """Offer the demo data until it is loaded."""
    loaded, binned = _demo_loaded(db)
    if not loaded:
        st.button("Load demo data (customers, products, sales)", on_click=_load_demo, args=(db,),
                  help="Three small tables with problems put in on purpose, to try every page.")
    elif binned:
        st.caption(f"In the Bin: {', '.join(binned)}. Restore from the Bin at the bottom of the **Data Explorer** page.")
    flash = st.session_state.pop("demo_flash", None)
    if flash:
        st.success(flash)
