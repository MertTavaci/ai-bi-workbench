import hashlib

import pandas as pd
import streamlit as st

from modules import data_modeling, dax_generator, powerbi_export
from modules.database_manager import DatabaseManager
from ui.common import pick_table
from ui.style import page_title


def _frame_key(df: pd.DataFrame) -> str:
    """Hash of EVERY cell, the column names and types. Streamlit's own DataFrame hash samples 10,000 rows of a
    large table, so a change elsewhere could return a stale package."""
    h = hashlib.sha256(pd.util.hash_pandas_object(df, index=True).to_numpy().tobytes())
    h.update(repr([(str(c), str(t)) for c, t in df.dtypes.items()]).encode())
    return h.hexdigest()


@st.cache_data(max_entries=4, show_spinner="Building the package...", hash_funcs={pd.DataFrame: _frame_key})
def _package(df: pd.DataFrame, table: str, rules: dict, log: pd.DataFrame, names: tuple, version: str,
             model_doc: str | None, others: tuple | None) -> bytes:
    """Writing CSV + Parquet + zip is the slow part of this page; Streamlit reruns the page on every click,
    so the package is rebuilt only when the data, the rules, the log or the chosen measures change."""
    measures = dax_generator.with_dependencies(dax_generator.generate_measures(df, table, rules, others), list(names))
    return powerbi_export.build_export_package(df, table, rules, log, measures, version=version, model_doc=model_doc)


def _confirmed_links(db: DatabaseManager) -> pd.DataFrame:
    tables = db.list_datasets()["table_name"]
    links = db.list_relationships()
    return links[(links["status"] == "confirmed") & links["from_table"].isin(tables) & links["to_table"].isin(tables)]


def _other_columns(db: DatabaseManager, table: str) -> tuple | None:
    """Column names of the other tables in the model (tables with a confirmed link); None if this one has no link."""
    links = _confirmed_links(db)
    linked = set(links["from_table"]) | set(links["to_table"])
    if table not in linked:
        return None
    return tuple(sorted({c for t in linked - {table} for c in db.get_schema(t)["column_name"]}))


def _model_doc(db: DatabaseManager) -> str | None:
    """model.md from the relationships confirmed on the Data Model page; None when there are none."""
    tables = list(db.list_datasets()["table_name"])
    links = _confirmed_links(db)
    if links.empty:
        return None
    columns = {t: set(db.get_schema(t)["column_name"]) for t in set(links["from_table"]) | set(links["to_table"])}
    found = [r.from_column in columns[r.from_table] and r.to_column in columns[r.to_table]
             for r in links.itertuples(index=False)]       # column names only: no table is loaded
    links = links[data_modeling.REL_KEY].assign(found=found)
    return powerbi_export.build_model_doc(data_modeling.table_roles(tables, links), links)


def render(db: DatabaseManager) -> None:
    page_title("Power BI")
    datasets = db.list_datasets()
    if datasets.empty:
        st.info("No data yet. Load a file in **Data Explorer** first.")
        return

    table = pick_table(st, list(datasets["table_name"]), "pbi_table")
    has_cleaned = db.has_cleaned(table)
    version = "Original"
    if has_cleaned:
        version = st.radio("Version to export", ["Cleaned", "Original"], horizontal=True, key=f"pbi_version_{table}")
    else:
        st.info("This table has no cleaned copy, so the original data will be exported. "
                "Clean it in **Data Explorer** first if you want the reviewed version.")
    df = db.get_cleaned(table) if version == "Cleaned" else db.get_table(table)
    rules = db.get_rules(table)
    log = db.list_transformations(table) if version == "Cleaned" else pd.DataFrame()

    download = st.container()          # shown first, filled last: the package depends on the measures chosen below
    st.subheader("DAX measures")
    st.caption("Generated from the shape of your data (ID column, rating scales, yes/no columns, dates). "
               "Not verified on your data: measures like these matched SQL in Power BI Desktop on demo data, so paste "
               "them in and compare with the numbers in this app.")
    others = _other_columns(db, table)
    if others is not None:
        st.caption("Power BI allows a measure name only once per model, so names that other linked tables could "
                   "also use end with the table name.")
    measures = dax_generator.generate_measures(df, table, rules, others)
    chosen = st.multiselect("Include in the package", [m.name for m in measures], default=[m.name for m in measures])
    for m in measures:
        with st.expander((":material/calendar_month: " if m.kind == "table" else "") + m.name):
            st.code(f"{m.name} =\n    {m.dax}", language="sql")
            st.markdown(m.explanation)
            st.caption("Requires: " + ", ".join(m.requires))
            if m.assumptions:
                st.warning(m.assumptions)

    included = dax_generator.with_dependencies(measures, chosen)
    added = [m.name for m in included if m.name not in chosen]
    if added:
        st.info("Also included because the chosen measures depend on them: " + ", ".join(added))

    model_doc = _model_doc(db)
    package = _package(df, table, rules, log, tuple(m.name for m in included), version.lower(), model_doc,
                       others)
    with download:
        st.download_button("Download Power BI package (.zip)", icon=":material/download:", data=package, file_name=f"{table}_powerbi.zip",
                           mime="application/zip", type="primary")
        st.caption("Contains the CSV (and Parquet if pyarrow is installed), a Power Query script, the DAX file, a data "
                   "dictionary and, for the cleaned version, the cleaning log. It does not create a .pbix or .pbip "
                   "file; the README inside explains the import steps.")
        if model_doc:
            st.caption("Also contains model.md: the relationships you confirmed on the Data Model page, the fact and "
                       "dimension tables, and how to create the relationships in Power BI.")
