import streamlit as st

from modules import data_profiling as prof
from modules.data_ingestion import IngestionError, ingest_file
from modules.database_manager import DatabaseManager
from modules.validation import RULES, validate


@st.dialog("Move to bin?")
def _confirm_bin(db: DatabaseManager, tables: list[str]) -> None:
    what = f"**{tables[0]}**" if len(tables) == 1 else f"**all {len(tables)} tables**"
    st.write(f"{what} will be hidden from the app. Nothing is deleted: you can restore from the Bin.")
    c1, c2 = st.columns(2)
    if c1.button("Cancel", use_container_width=True):
        st.rerun()
    if c2.button("Move to bin", type="primary", use_container_width=True):
        for t in tables:
            db.move_to_bin(t)
        st.rerun()


@st.dialog("Delete permanently?")
def _confirm_purge(db: DatabaseManager, tables: list[str]) -> None:
    # Type-to-confirm: a mis-click alone can never destroy data.
    phrase = tables[0] if len(tables) == 1 else "DELETE"
    what = f"**{tables[0]}**" if len(tables) == 1 else f"**all {len(tables)} tables in the bin**"
    st.error(f"This permanently deletes {what} and the stored data. It cannot be undone.")
    typed = st.text_input(f"Type  {phrase}  to confirm")
    c1, c2 = st.columns(2)
    if c1.button("Cancel", use_container_width=True):
        st.rerun()
    if c2.button("Delete forever", type="primary", use_container_width=True, disabled=typed != phrase):
        for t in tables:
            db.delete_dataset(t)
        st.rerun()


def _upload_section(db: DatabaseManager) -> None:
    files = st.file_uploader("Upload CSV or Excel files", type=["csv", "xlsx", "xlsm"],
                             accept_multiple_files=True)
    # Streamlit re-runs this script on every click and the uploader keeps its files,
    # so loading must be an explicit button press or we would re-insert every rerun.
    if files and st.button("Load into database"):
        for f in files:
            try:
                for t in ingest_file(f.name, f.getvalue()):
                    name = db.load_dataframe(t.df, t.table_name, t.source_file, t.sheet_name)
                    st.success(f"Loaded **{name}** ({len(t.df):,} rows, {t.df.shape[1]} columns)")
                    for note in t.notes:
                        st.caption(f"ℹ️ {note}")
            except IngestionError as exc:
                st.error(str(exc))


def _inspect_section(db: DatabaseManager) -> None:
    datasets = db.list_datasets()
    if datasets.empty:
        st.info("Upload a file to start exploring.")
        return
    pick, one, many = st.columns([6, 1.2, 1.5], vertical_alignment="bottom")
    table = pick.selectbox("Table", datasets["table_name"])
    if one.button("🗑 Bin", help="Move this table to the bin (restorable)", use_container_width=True):
        _confirm_bin(db, [table])
    if many.button("🗑 Bin all", help="Move every table to the bin (restorable)", use_container_width=True):
        _confirm_bin(db, list(datasets["table_name"]))
    df = db.get_table(table)

    s = prof.table_summary(df)
    cols = st.columns(5)
    cols[0].metric("Rows", f"{s['rows']:,}")
    cols[1].metric("Columns", s["columns"])
    cols[2].metric("Missing cells", f"{s['missing_cells']:,}", f"{s['missing_pct']}%", delta_color="off")
    cols[3].metric("Duplicate rows", f"{s['duplicate_rows']:,}")
    cols[4].metric("Memory", f"{s['memory_mb']} MB")

    t_prev, t_cols, t_missing, t_dups, t_out, t_stats, t_rules = st.tabs(
        ["Preview", "Columns", "Missing values", "Duplicates", "Outliers", "Statistics", "Rules check"])

    with t_prev:
        st.dataframe(df.head(100), use_container_width=True)
        st.caption("Showing first 100 rows. Stored types in the database:")
        st.dataframe(db.get_schema(table), use_container_width=True, hide_index=True)
    with t_cols:
        st.dataframe(prof.profile_columns(df), use_container_width=True, hide_index=True)
    with t_missing:
        p = prof.profile_columns(df)
        p = p[p["missing"] > 0].sort_values("missing", ascending=False)
        if p.empty:
            st.success("No missing values.")
        else:
            st.bar_chart(p.set_index("column")["missing_pct"])
            st.dataframe(p[["column", "missing", "missing_pct"]], use_container_width=True, hide_index=True)
    with t_dups:
        if s["duplicate_rows"] == 0:
            st.success("No fully duplicated rows.")
        else:
            st.warning(f"{s['duplicate_rows']:,} rows repeat an earlier row. Nothing is deleted here; "
                       "cleaning arrives in Phase 4 with review and approval.")
            st.dataframe(prof.find_duplicate_rows(df), use_container_width=True)
    with t_out:
        out = prof.outlier_summary(df)
        if out.empty:
            st.info("No numeric columns with enough data.")
        else:
            st.caption("IQR rule (1.5 x IQR). Outliers are candidates to review, not necessarily errors.")
            st.dataframe(out, use_container_width=True, hide_index=True)
    with t_stats:
        stats = prof.numeric_stats(df)
        st.dataframe(stats, use_container_width=True) if not stats.empty else st.info("No numeric columns.")
    with t_rules:
        # Only apply rules whose column exists in this table; nothing is changed or deleted.
        applicable = {c: r for c, r in RULES.items() if c in df.columns}
        if not applicable:
            st.info("No validity rules match this table's columns (rules live in modules/validation.py).")
        else:
            report = validate(df, applicable)
            if report.empty:
                st.success(f"All values follow the {len(applicable)} rules that apply to this table.")
            else:
                st.warning(f"{len(report)} rule violation(s). Row numbers match Excel (header = row 1). "
                           "Blank cells are not checked here; see Missing values.")
                st.dataframe(report, use_container_width=True, hide_index=True)


def _bin_section(db: DatabaseManager) -> None:
    binned = db.list_bin()
    if binned.empty:
        return
    names = list(binned["table_name"])
    with st.expander(f"🗑 Bin ({len(names)})"):
        st.caption("Binned tables are hidden but still stored. Restore them, or delete them permanently.")
        for name in names:
            c1, c2, c3 = st.columns([4, 1.2, 1.8], vertical_alignment="center")
            c1.write(f"**{name}**")
            if c2.button("Restore", key=f"restore_{name}", use_container_width=True):
                db.restore(name)
                st.rerun()
            if c3.button("Delete forever", key=f"purge_{name}", use_container_width=True):
                _confirm_purge(db, [name])
        st.divider()
        a, b = st.columns(2)
        if a.button("Restore all", use_container_width=True):
            for name in names:
                db.restore(name)
            st.rerun()
        if b.button("Empty the bin (delete all forever)", use_container_width=True):
            _confirm_purge(db, names)


def render(db: DatabaseManager) -> None:
    st.title("Data Explorer")
    _upload_section(db)
    st.divider()
    _inspect_section(db)
    _bin_section(db)
