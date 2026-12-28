import numpy as np
import pandas as pd
import streamlit as st

import config
from modules import data_cleaning as clean
from modules import data_profiling as prof
from modules.data_ingestion import IngestionError, ingest_file
from modules.database_manager import DatabaseManager
from modules.validation import (
    EDITOR_COLUMNS,
    RULE_ALLOWED,
    RULE_NUMBER,
    rules_from_rows,
    rules_to_rows,
    true_false_word,
    validate,
)
from modules.validation import RULES as EXAMPLE_RULES


@st.dialog("Move to bin?")
def _confirm_bin(db: DatabaseManager, tables: list[str]) -> None:
    what = f"**{tables[0]}**" if len(tables) == 1 else f"**all {len(tables)} tables**"
    st.write(f"{what} will be hidden from the app. Nothing is deleted: you can restore from the Bin.")
    c1, c2 = st.columns(2)
    if c1.button("Cancel", width="stretch"):
        st.rerun()
    if c2.button("Move to bin", type="primary", width="stretch"):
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
    if c1.button("Cancel", width="stretch"):
        st.rerun()
    if c2.button("Delete forever", type="primary", width="stretch", disabled=typed != phrase):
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
    if one.button("🗑 Bin", help="Move this table to the bin (restorable)", width="stretch"):
        _confirm_bin(db, [table])
    if many.button("🗑 Bin all", help="Move every table to the bin (restorable)", width="stretch"):
        _confirm_bin(db, list(datasets["table_name"]))
    flash = st.session_state.pop("flash", None)
    if flash:
        st.success(flash)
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

    # Only rules whose column exists in this table apply; nothing is changed or deleted by checking.
    rules = db.get_rules(table)
    applicable = {c: r for c, r in rules.items() if c in df.columns}
    report = validate(df, applicable) if applicable else pd.DataFrame()

    t_prev, t_cols, t_missing, t_dups, t_out, t_stats, t_rules, t_text = st.tabs(
        ["Preview", "Columns", "Missing values", "Duplicates", "Outliers", "Statistics", "Rules check",
         "Text check"])

    with t_prev:
        _preview(df, view, report, table)
        st.caption("Stored types in the database:")
        st.dataframe(db.get_schema(table), width="stretch", hide_index=True)
    profile = prof.profile_columns(df)              # used by two tabs: compute once per run
    with t_cols:
        st.dataframe(profile, width="stretch", hide_index=True)
    with t_missing:
        p = profile[profile["missing"] > 0].sort_values("missing", ascending=False)
        if p.empty:
            st.success("No missing values.")
        else:
            st.bar_chart(p.set_index("column")["missing_pct"])
            st.dataframe(p[["column", "missing", "missing_pct"]], width="stretch", hide_index=True)
            st.divider()
            _missing_section(db, table, view, df)
    with t_dups:
        if s["duplicate_rows"] == 0:
            st.success("No fully duplicated rows.")
        else:
            st.warning(f"{s['duplicate_rows']:,} rows repeat an earlier row. Nothing is deleted "
                       "unless you choose it below and press Apply.")
            dups = prof.find_duplicate_rows(df)
            if len(dups) > config.PREVIEW_MAX_ROWS:
                st.caption(f"Showing the first {config.PREVIEW_MAX_ROWS:,} of {len(dups):,} repeated rows.")
                dups = dups.head(config.PREVIEW_MAX_ROWS)
            if view == "Original":                      # show Excel row numbers, like the other tabs
                dups.index = dups.index + 2
                dups.index.name = "excel_row"
            st.dataframe(dups, width="stretch")
            st.divider()
            _duplicates_section(db, table, view, df)
    with t_out:
        out = prof.outlier_summary(df)
        if out.empty:
            st.info("No numeric columns with enough data.")
        else:
            st.caption("IQR rule (1.5 x IQR). Outliers are candidates to review, not necessarily errors.")
            st.dataframe(out, width="stretch", hide_index=True)
    with t_stats:
        stats = prof.numeric_stats(df)
        st.dataframe(stats, width="stretch") if not stats.empty else st.info("No numeric columns.")
    with t_rules:
        _rules_editor(db, table, df)
        if not applicable:
            st.info("No rules saved for this table yet. Add some above to check its values.")
        elif report.empty:
            st.success(f"All values follow the {len(applicable)} rule(s) saved for this table.")
        else:
            st.warning(f"{len(report)} rule violation(s). Row numbers match Excel (header = row 1). "
                       "Blank cells are not checked here; see Missing values.")
            _rules_section(db, table, view, report, applicable)
    with t_text:
        variants, spaces = prof.find_text_variants(df), prof.find_extra_spaces(df)
        typos = prof.typo_suggestions(df, db.get_rules(table))
        if variants.empty and spaces.empty and not typos:
            st.success("No spelling variants, possible typos or extra spaces found in text columns.")
        if not variants.empty:
            st.warning("These values differ only by case, spaces or accents, so SQL's GROUP BY counts them "
                       "as different categories. Power BI ignores case and trailing spaces, but still splits "
                       "'ISTANBUL' and 'İstanbul'. Quotes show the exact text, including spaces.")
            st.dataframe(variants, width="stretch", hide_index=True)
        if typos:
            st.warning("Possible typos: rare spellings that look very similar to another value. They are only "
                       "suggestions; two real names can also look alike, so check each one.")
            st.dataframe(pd.DataFrame(typos), width="stretch", hide_index=True)
        if not spaces.empty:
            st.warning("Values with leading, trailing or doubled spaces. Nothing is changed here.")
            st.dataframe(spaces, width="stretch", hide_index=True)
        st.divider()
        _text_fix_section(db, table, view)
    _log_section(db, table)


def _quoted(df):
    """Show old/new values in quotes so a trailing space is visible ('Antalya ' vs 'Antalya')."""
    out = df.copy()
    for c in ("old_value", "new_value"):
        if c in out:
            out[c] = out[c].map(lambda v: "(blank)" if pd.isna(v) else repr(v))
    return out


def _rules_editor(db: DatabaseManager, table: str, df: pd.DataFrame) -> None:
    """Rules are data, not code: a company defines what is valid for its own columns, saved per table."""
    rules = db.get_rules(table)
    example = {c: r for c, r in EXAMPLE_RULES.items() if c in df.columns}
    with st.expander(f"Rules for this table ({len(rules)})", expanded=not rules):
        st.caption("A rule says what a column may contain. **Number range**: values must lie between min and max. "
                   "**Allowed values**: a comma-separated list (exact spelling); put a value that itself contains a "
                   "comma in double quotes, like \"İstanbul, Avrupa\". Blank cells are not checked. "
                   "Use the + row at the bottom to add a rule.")
        if not rules and example and st.button(f"Use the {len(example)} example survey rules that match this table",
                                               key=f"example_rules_{table}"):
            db.save_rules(table, example)
            st.rerun()
        edited = st.data_editor(
            pd.DataFrame(rules_to_rows(rules), columns=EDITOR_COLUMNS), num_rows="dynamic", hide_index=True,
            width="stretch", key=f"rules_editor_cfg_{table}",
            column_config={
                "column": st.column_config.SelectboxColumn("column", options=list(df.columns), required=True),
                "rule": st.column_config.SelectboxColumn("rule", options=[RULE_NUMBER, RULE_ALLOWED], required=True),
                "min": st.column_config.NumberColumn("min"),
                "max": st.column_config.NumberColumn("max"),
                "allowed values": st.column_config.TextColumn("allowed values (comma-separated)")})
        if st.button("Save rules", key=f"save_rules_{table}"):
            new_rules, errors = rules_from_rows(edited.to_dict("records"), list(df.columns),
                                                [c for c in df.columns if pd.api.types.is_bool_dtype(df[c])])
            if errors:
                for e in errors:
                    st.error(e)
            else:
                db.save_rules(table, new_rules)
                st.session_state["flash"] = f"Saved {len(new_rules)} rule(s) for this table."
                st.rerun()


KEEP_ALL = "Keep all copies (flagged)"
KEEP_FIRST = "Keep first, drop repeats"
DUP_LABELS = {KEEP_ALL: None, KEEP_FIRST: "dup_drop"}


def _duplicates_section(db: DatabaseManager, table: str, view: str, df: pd.DataFrame) -> None:
    if view == "Cleaned":
        st.info("Switch Version to Original to change decisions about duplicates.")
        return
    groups = clean.find_duplicate_groups(df)
    st.markdown("**Decide what happens to each group of identical rows.**")
    st.caption("Click a cell in the **action** column to choose. Identical rows are only true duplicates if they "
               "cannot be two different people. When the row includes an ID (as respondent numbers do), repeats "
               "are very likely double submissions.")
    dropped = {o["row"] for o in _existing_ops(db, table) if o["op"] in clean.DUP_ACTIONS}
    all_at_once = len(groups) > config.RULES_EDITOR_MAX_ROWS
    if all_at_once:                     # too many groups to decide one by one: one choice for all of them
        st.info(f"{len(groups):,} groups are too many to decide one by one, so the choice below applies to all.")
        rows = [{"groups": len(groups), "copies": sum(len(g["rows"]) for g in groups),
                 "action": KEEP_FIRST if dropped else KEEP_ALL}]
    else:
        rows = [{"excel_rows": ", ".join(map(str, g["rows"])), "copies": len(g["rows"]), "example": g["preview"],
                 "action": KEEP_FIRST if any(r in dropped for r in g["rows"][1:]) else KEEP_ALL} for g in groups]
    edited = st.data_editor(
        pd.DataFrame(rows), hide_index=True, width="stretch", key=f"dups_editor_{table}_{all_at_once}",
        disabled=["groups", "copies"] if all_at_once else ["excel_rows", "copies", "example"],
        column_config={"action": st.column_config.SelectboxColumn("action", options=list(DUP_LABELS), required=True)})
    if st.button("Apply decisions", key=f"apply_dups_{table}"):
        ops = []
        choices = edited.to_dict("records")
        for g, r in zip(groups, choices * len(groups) if all_at_once else choices):
            if DUP_LABELS[r["action"]]:
                ops += [{"op": "dup_drop", "row": row, "column": "(all columns)"} for row in g["rows"][1:]]
        if not ops and not dropped:
            st.info("Nothing to apply: every group is still 'Keep all copies'. "
                    "Click an action cell and choose another option first.")
        else:
            _rebuild(db, table, clean.DUP_ACTIONS, ops)
            st.session_state["flash"] = "Decisions applied to the cleaned copy. Switch Version to Cleaned to see it."
            st.rerun()


def _preview(df: pd.DataFrame, view: str, report: pd.DataFrame, table: str) -> None:
    """100 rows at a time. On the original table the row numbers match Excel (header = row 1)
    and cells that break a validity rule are highlighted in red."""
    original = view == "Original"
    offset = 2 if original else 0
    shown = df.copy()
    shown.index = shown.index + offset
    shown.index.name = "excel_row" if original else "row"
    bad = set()
    if original and not report.empty:
        bad = {(int(r.excel_row), r.column) for r in report.itertuples(index=False) if pd.notna(r.excel_row)}

    c1, c2 = st.columns([1, 2], vertical_alignment="bottom")
    only_bad = bool(bad) and c2.checkbox("Show only rows that break a rule", key=f"onlybad_{table}")
    if only_bad:
        bad_rows = sorted({row for row, _ in bad})
        shown = shown.loc[bad_rows[:config.PREVIEW_MAX_ROWS]]
        if len(bad_rows) > config.PREVIEW_MAX_ROWS:
            st.caption(f"Showing the first {config.PREVIEW_MAX_ROWS:,} of {len(bad_rows):,} rows that break a rule.")
    else:
        last = len(df) - 1 + offset
        first = c1.number_input("First row to show", min_value=offset, max_value=max(offset, last),
                                value=offset, step=100, key=f"first_{table}_{view}")
        shown = shown.loc[first:first + 99]
        st.caption(f"Showing rows {shown.index.min()} to {shown.index.max()} of {last}.")
    if not original:
        st.caption("Cleaned copy: row numbers are positions in the cleaned table, not Excel rows.")
    if bad:
        st.caption("Cells that break a validity rule are highlighted in red. Row numbers match Excel.")

        def highlight(row):
            return ["background-color: #8b1e1e" if (row.name, c) in bad else "" for c in row.index]

        number_cols = list(shown.select_dtypes("number").columns)
        styled = shown.style.apply(highlight, axis=1).format("{:g}", subset=number_cols, na_rep="")
        st.dataframe(styled, width="stretch")
    else:
        st.dataframe(shown, width="stretch")


def _log_section(db: DatabaseManager, table: str) -> None:
    if db.has_cleaned(table):
        with st.expander("Transformation log (everything applied to the cleaned copy)"):
            st.dataframe(_quoted(db.list_transformations(table)), width="stretch", hide_index=True)


def _rebuild(db: DatabaseManager, table: str, kinds: set[str], new_ops: list[dict]) -> None:
    """Keep the decisions made in other tabs, replace this tab's decisions, and rebuild the
    cleaned copy by replaying everything on the ORIGINAL table (which is never modified)."""
    raw_df = db.get_table(table)
    existing = clean.ops_from_log(db.list_transformations(table)) if db.has_cleaned(table) else []
    kept = [o for o in existing if o["op"] not in kinds]
    cleaned, log = clean.apply_operations(raw_df, kept + new_ops)
    db.save_cleaned(table, cleaned, log)


def _existing_ops(db: DatabaseManager, table: str) -> list[dict]:
    return clean.ops_from_log(db.list_transformations(table)) if db.has_cleaned(table) else []


def _check_replacement(column: str, value: str, rules: dict, numeric: bool = False) -> tuple[str | None, str]:
    """A replacement must itself satisfy the column's rule. Returns (error or None, normalized value)."""
    value = (value or "").strip()
    if not value:
        return "enter a value", value
    rule = rules.get(column)
    if (rule and rule["type"] == "range") or numeric:
        try:
            x = float(value.replace(",", "."))          # Turkish decimal comma
        except ValueError:
            return "must be a number", value
        if rule and rule["type"] == "range" and not rule["min"] <= x <= rule["max"]:
            return f"must be between {rule['min']} and {rule['max']}", value
        return None, str(int(x)) if x.is_integer() else str(x)     # '3', not '3.0'
    if rule and rule["type"] == "allowed" and value not in rule["values"]:
        return f"must be one of: {', '.join(rule['values'])}", value
    return None, value


def _check_true_false(value: str, rule: dict | None = None) -> tuple[str | None, str]:
    """Value for a TRUE/FALSE column. Returns (error or None, "True" or "False"). With an allowed-values rule
    the value must also be one of the list (read as TRUE/FALSE)."""
    if not (value or "").strip():
        return "enter a value", ""
    b = true_false_word(value)
    if b is None:
        return "must be TRUE or FALSE (Evet / Hayır also work)", value
    if rule and rule.get("type") == "allowed" and b not in {true_false_word(v) for v in rule["values"]}:
        return f"must be one of: {', '.join(rule['values'])}", value
    return None, str(b)


RULE_LABELS = {"Keep flagged": None, "Exclude value (set blank)": "rule_blank",
               "Replace with value": "rule_replace", "Drop whole row": "rule_drop"}
KEEP_BLANK = "Keep blank (left out of calculations)"
MISSING_LABELS = {KEEP_BLANK: None, "Fill with a value": "missing_fill",
                  "Drop rows with a blank here": "missing_drop"}


def _rules_section(db: DatabaseManager, table: str, view: str, report: pd.DataFrame, rules: dict) -> None:
    if view == "Cleaned":
        st.info("This is the cleaned copy: the table shows violations that remain. "
                "Switch Version to Original to change decisions.")
        st.dataframe(report, width="stretch", hide_index=True)
        return
    st.markdown("**Decide what happens to each value.** Nothing changes until you press Apply.")
    st.caption("Click a cell in the **action** column to open its dropdown and choose. "
               "For 'Replace with value', also type the value in the last column.")
    label_of = {v: k for k, v in RULE_LABELS.items() if v}
    current = {(o["row"], o["column"]): o for o in _existing_ops(db, table) if o["op"] in clean.RULE_ACTIONS}
    per_column = len(report) > config.RULES_EDITOR_MAX_ROWS
    rows = []
    if per_column:
        st.info(f"{len(report):,} violations are too many to decide one by one, so each choice below applies to "
                "every flagged value in that column.")
        for col, part in report.groupby("column", sort=False):
            decided = [current[(int(r), col)] for r in part["excel_row"] if (int(r), col) in current]
            cur = decided[0] if decided and len(decided) == len(part) and all(
                (d["op"], d.get("value")) == (decided[0]["op"], decided[0].get("value")) for d in decided) else None
            if decided and cur is None:
                st.caption(f"'{col}' has row-by-row decisions from before; Apply replaces them with the choice here.")
            rows.append({"column": col, "violations": len(part), "problem": ", ".join(part["rule_broken"].unique()),
                         "action": label_of.get(cur["op"], "Keep flagged") if cur else "Keep flagged",
                         "new_value": (cur.get("value") or "") if cur else ""})
        disabled = ["column", "violations", "problem"]
    else:
        for r in report.itertuples(index=False):
            cur = current.get((int(r.excel_row), r.column))
            rows.append({"excel_row": int(r.excel_row), "column": r.column, "value": str(r.value),
                         "problem": r.rule_broken,
                         "action": label_of.get(cur["op"], "Keep flagged") if cur else "Keep flagged",
                         "new_value": (cur.get("value") or "") if cur else ""})
        disabled = ["excel_row", "column", "value", "problem"]
    edited = st.data_editor(
        pd.DataFrame(rows), hide_index=True, width="stretch", key=f"rules_editor_{table}_{per_column}",
        disabled=disabled,
        column_config={"action": st.column_config.SelectboxColumn("action", options=list(RULE_LABELS), required=True),
                       "new_value": st.column_config.TextColumn("new value (only for 'Replace')")})
    if st.button("Apply decisions", key=f"apply_rules_{table}"):
        if per_column:
            flagged = {c: [int(v) for v in part["excel_row"]] for c, part in report.groupby("column", sort=False)}
            decisions = [{**r, "rows": flagged[r["column"]], "label": r["column"]} for r in edited.to_dict("records")]
        else:
            decisions = [{**r, "rows": [int(r["excel_row"])], "label": f"Row {r['excel_row']} ({r['column']})"}
                         for r in edited.to_dict("records")]
        ops, errors = _rule_ops(decisions, db.get_table(table).dtypes, rules)
        if errors:
            for e in errors:
                st.error(e)
        elif not ops and not current:
            st.info("Nothing to apply: every action is still 'Keep flagged'. "
                    "Click an action cell and choose another option first.")
        else:
            _rebuild(db, table, clean.RULE_ACTIONS, ops)
            st.session_state["flash"] = "Decisions applied to the cleaned copy. Switch Version to Cleaned to see it."
            st.rerun()


def _rule_ops(decisions: list[dict], types, rules: dict) -> tuple[list[dict], list[str]]:
    """Each decision covers one flagged cell or every flagged cell of a column ('rows'). The replacement value is
    checked once per decision. Returns (operations, error messages)."""
    ops, errors = [], []
    for d in decisions:
        code = RULE_LABELS[d["action"]]
        if code is None:
            continue
        value = None
        if code == "rule_replace":
            if pd.api.types.is_bool_dtype(types[d["column"]]):
                err, value = _check_true_false(d["new_value"], rules.get(d["column"]))
            else:
                err, value = _check_replacement(d["column"], d["new_value"], rules)
            if err:
                errors.append(f"{d['label']}: {err}")
                continue
        for row in d["rows"]:
            op = {"op": code, "row": int(row), "column": d["column"]}
            if code == "rule_replace":
                op["value"] = value
            ops.append(op)
    return ops, errors


def _missing_section(db: DatabaseManager, table: str, view: str, df: pd.DataFrame) -> None:
    if view == "Cleaned":
        st.info("Switch Version to Original to change decisions about blanks.")
        return
    cols = [c for c in df.columns if df[c].isna().any()]
    st.markdown("**Decide what to do with blanks.**")
    st.caption("Click a cell in the **action** column to open its dropdown and choose.")
    st.caption("For a few random gaps, leaving them blank is the safest default: averages and counts simply "
               "ignore them. Filling in a value invents data; dropping rows also discards that person's other answers.")
    label_of = {v: k for k, v in MISSING_LABELS.items() if v}
    existing = [o for o in _existing_ops(db, table) if o["op"] in clean.MISSING_ACTIONS]
    rows = []
    for c in cols:
        cur = next((o for o in existing if o["column"] == c), None)
        rows.append({"column": c, "blank_cells": int(df[c].isna().sum()),
                     "action": label_of.get(cur["op"], KEEP_BLANK) if cur else KEEP_BLANK,
                     "fill_value": (cur.get("value") or "") if cur else ""})
    edited = st.data_editor(
        pd.DataFrame(rows), hide_index=True, width="stretch", key=f"missing_editor_{table}",
        disabled=["column", "blank_cells"],
        column_config={"action": st.column_config.SelectboxColumn("action", options=list(MISSING_LABELS), required=True),
                       "fill_value": st.column_config.TextColumn("value (only for 'Fill')")})
    if st.button("Apply decisions", key=f"apply_missing_{table}"):
        ops, errors = [], []
        for r in edited.to_dict("records"):
            code = MISSING_LABELS[r["action"]]
            if code is None:
                continue
            col, value = r["column"], None
            if code == "missing_fill" and pd.api.types.is_bool_dtype(df[col]):
                err, value = _check_true_false(r["fill_value"], db.get_rules(table).get(col))
                if err:
                    errors.append(f"{col}: {err}")
                    continue
            elif code == "missing_fill":
                numeric = pd.api.types.is_numeric_dtype(df[col])
                err, value = _check_replacement(col, r["fill_value"], db.get_rules(table), numeric=numeric)
                if err:
                    errors.append(f"{col}: {err}")
                    continue
            for pos in np.flatnonzero(df[col].isna().to_numpy()):
                ops.append({"op": code, "row": int(pos) + 2, "column": col, "value": value})
        if errors:
            for e in errors:
                st.error(e)
        elif not ops and not existing:
            st.info("Nothing to apply: every action is still 'Keep blank'. "
                    "Click an action cell and choose another option first.")
        else:
            _rebuild(db, table, clean.MISSING_ACTIONS, ops)
            st.session_state["flash"] = "Decisions applied to the cleaned copy. Switch Version to Cleaned to see it."
            st.rerun()


def _text_fix_section(db: DatabaseManager, table: str, view: str) -> None:
    """Review-and-approve fixes for the findings above. Always works from the ORIGINAL table
    and writes a separate cleaned copy, so the raw data is never changed."""
    if view == "Cleaned":
        st.info("You are viewing the cleaned copy. Switch Version to Original to review or redo the cleaning.")
    else:
        raw_df = db.get_table(table)
        groups = clean.find_variant_groups(raw_df)
        trims = clean.find_trim_only(raw_df, groups)
        rules = db.get_rules(table)
        typos = prof.typo_suggestions(raw_df, rules)
        if groups or trims or typos:
            st.subheader("Fix these")
            st.caption("Choose which spelling to keep for each group. Your original table is never changed: "
                       "approving creates a separate cleaned copy and a log of every change.")
            fixes = []
            kept = {}                    # (column, normalized value) -> the spelling chosen above
            for i, g in enumerate(groups):
                counts = dict(g["variants"])
                options = list(counts)
                # If the table has an 'allowed values' rule for this column, the correct spelling is known:
                # preselect it instead of guessing that the most frequent spelling is the right one.
                allowed = rules.get(g["column"], {}).get("values", [])
                preferred = [v for v in options if v in allowed]
                keep = st.selectbox(
                    f"**{g['column']}**: which spelling should be kept?", options,
                    index=options.index(preferred[0]) if preferred else 0, key=f"keep_{table}_{i}",
                    format_func=lambda v, c=counts, a=allowed: f"{v!r}  ({c[v]} rows)"
                                                               + ("  ✔ in your allowed list" if v in a else ""))
                fixes += [{"column": g["column"], "old": v, "new": keep} for v in counts if v != keep]
                kept[(g["column"], prof.normalize_text(keep))] = keep
            if typos:
                st.markdown("**Possible typos** (nothing is changed unless you tick it)")
            for i, t in enumerate(typos):
                if st.checkbox(f"**{t['column']}**: change {t['value']!r} ({t['rows']} rows) to {t['suggestion']!r} "
                               f"({t['suggestion_rows']} rows, {t['why']})", value=False, key=f"typo_{table}_{i}"):
                    # every spelling of the typo ('Yazılm', 'yazılm ') goes to the target, written the way it was
                    # chosen in the spelling groups above; added after them, so they cannot undo it
                    new = kept.get((t["column"], prof.normalize_text(t["suggestion"])), t["suggestion"])
                    fixes += [{"column": t["column"], "old": v, "new": new} for v in t["spellings"]]
            if trims:
                if st.checkbox(f"Also trim extra spaces in {len(trims)} other value(s) with no clean twin",
                               value=True, key=f"trim_{table}"):
                    fixes += [{"column": c, "old": o, "new": n} for c, o, n, _ in trims]
            cleaned, plan = clean.apply_fixes(raw_df, fixes)
            st.markdown("**Planned changes**")
            if plan.empty:
                st.info("No changes planned.")
            else:
                st.dataframe(_quoted(plan), width="stretch", hide_index=True)
                st.caption(f"{int(plan['rows_affected'].sum())} cell(s) will change in the cleaned copy.")
                if st.button("✅ Approve and create cleaned table"):
                    _rebuild(db, table, {"replace_text"}, [{"op": "replace_text", **f} for f in fixes])
                    st.session_state["flash"] = "Cleaned table created. Switch Version to Cleaned to see it."
                    st.rerun()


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
            if c2.button("Restore", key=f"restore_{name}", width="stretch"):
                db.restore(name)
                st.rerun()
            if c3.button("Delete forever", key=f"purge_{name}", width="stretch"):
                _confirm_purge(db, [name])
        st.divider()
        a, b = st.columns(2)
        if a.button("Restore all", width="stretch"):
            for name in names:
                db.restore(name)
            st.rerun()
        if b.button("Empty the bin (delete all forever)", width="stretch"):
            _confirm_purge(db, names)


def render(db: DatabaseManager) -> None:
    st.title("Data Explorer")
    _upload_section(db)
    st.divider()
    _inspect_section(db)
    _bin_section(db)
