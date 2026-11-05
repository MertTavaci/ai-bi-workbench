import streamlit as st

from modules import data_cleaning as clean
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
                    for w in t.warnings:  # values pandas changed silently while reading the file
                        st.warning(w)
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
    view = "Original"
    if db.has_cleaned(table):
        view = st.radio("Version", ["Original", "Cleaned"], horizontal=True, key=f"view_{table}")
    df = db.get_cleaned(table) if view == "Cleaned" else db.get_table(table)

    s = prof.table_summary(df)
    cols = st.columns(5)
    cols[0].metric("Rows", f"{s['rows']:,}")
    cols[1].metric("Columns", s["columns"])
    cols[2].metric("Missing cells", f"{s['missing_cells']:,}", f"{s['missing_pct']}%", delta_color="off")
    cols[3].metric("Duplicate rows", f"{s['duplicate_rows']:,}")
    cols[4].metric("Memory", f"{s['memory_mb']} MB")

    t_prev, t_cols, t_missing, t_dups, t_out, t_stats, t_rules, t_text = st.tabs(
        ["Preview", "Columns", "Missing values", "Duplicates", "Outliers", "Statistics", "Rules check",
         "Text check"])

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
    with t_text:
        variants, spaces = prof.find_text_variants(df), prof.find_extra_spaces(df)
        if variants.empty and spaces.empty:
            st.success("No spelling variants or extra spaces found in text columns.")
        if not variants.empty:
            st.warning("These values differ only by case or spaces, so GROUP BY and Power BI would treat "
                       "them as different categories. Quotes show the exact text, including spaces.")
            st.dataframe(variants, use_container_width=True, hide_index=True)
        if not spaces.empty:
            st.warning("Values with leading, trailing or doubled spaces. Nothing is changed here.")
            st.dataframe(spaces, use_container_width=True, hide_index=True)
        st.divider()
        _text_fix_section(db, table, view)


def _quoted(df):
    """Show old/new values in quotes so a trailing space is visible ('Antalya ' vs 'Antalya')."""
    out = df.copy()
    for c in ("old_value", "new_value"):
        if c in out:
            out[c] = out[c].map(repr)
    return out


def _text_fix_section(db: DatabaseManager, table: str, view: str) -> None:
    """Review-and-approve fixes for the findings above. Always works from the ORIGINAL table
    and writes a separate cleaned copy, so the raw data is never changed."""
    if view == "Cleaned":
        st.info("You are viewing the cleaned copy. Switch Version to Original to review or redo the cleaning.")
    else:
        raw_df = db.get_table(table)
        groups = clean.find_variant_groups(raw_df)
        trims = clean.find_trim_only(raw_df, groups)
        if groups or trims:
            st.subheader("Fix these")
            st.caption("Choose which spelling to keep for each group. Your original table is never changed: "
                       "approving creates a separate cleaned copy and a log of every change.")
            fixes = []
            for i, g in enumerate(groups):
                counts = dict(g["variants"])
                keep = st.selectbox(f"**{g['column']}**: which spelling should be kept?", list(counts),
                                    key=f"keep_{table}_{i}",
                                    format_func=lambda v, c=counts: f"{v!r}  ({c[v]} rows)")
                fixes += [{"column": g["column"], "old": v, "new": keep} for v in counts if v != keep]
            if trims:
                if st.checkbox(f"Also trim extra spaces in {len(trims)} other value(s) with no clean twin",
                               value=True, key=f"trim_{table}"):
                    fixes += [{"column": c, "old": o, "new": n} for c, o, n, _ in trims]
            cleaned, plan = clean.apply_fixes(raw_df, fixes)
            st.markdown("**Planned changes**")
            if plan.empty:
                st.info("No changes planned.")
            else:
                st.dataframe(_quoted(plan), use_container_width=True, hide_index=True)
                st.caption(f"{int(plan['rows_affected'].sum())} cell(s) will change in the cleaned copy.")
                if st.button("✅ Approve and create cleaned table"):
                    db.save_cleaned(table, cleaned, plan)
                    st.toast("Cleaned table created. Switch Version to Cleaned to see it.")
                    st.rerun()
    if db.has_cleaned(table):
        st.markdown("**Transformation log (applied to the cleaned copy)**")
        st.dataframe(_quoted(db.list_transformations(table)), use_container_width=True, hide_index=True)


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
