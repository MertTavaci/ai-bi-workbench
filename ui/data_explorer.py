import numpy as np
import pandas as pd
import streamlit as st

import config
from modules import data_cleaning as clean
from modules import data_profiling as prof
from modules import text_dates
from modules.data_ingestion import IngestionError, ingest_file
from modules.database_manager import DatabaseManager
from modules.validation import (
    EDITOR_COLUMNS,
    RULE_ALLOWED,
    RULE_NUMBER,
    rules_from_rows,
    rules_to_rows,
    text_corrections,
    true_false_word,
    validate,
)
from modules.validation import RULES as EXAMPLE_RULES
from ui.common import pick_table, plain, plural
from ui.style import page_title, problem_card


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


def _load_files(db: DatabaseManager, key: str) -> None:
    """Button callback: load the files, select the last new table and empty the uploader, so that a second click
    cannot load the same file again."""
    messages = []
    for f in st.session_state.get(key) or []:
        try:
            for t in ingest_file(f.name, f.getvalue()):
                name = db.load_dataframe(t.df, t.table_name, t.source_file, t.sheet_name)
                messages.append(("success", f"Loaded **{name}** ({plural(len(t.df), 'row')}, {plural(t.df.shape[1], 'column')})"))
                messages += [("warning", w) for w in t.warnings]    # values pandas changed while reading the file
                messages += [("caption", f"ℹ️ {note}") for note in t.notes]
                st.session_state["explorer_table"] = name
        except IngestionError as exc:
            messages.append(("error", str(exc)))
        except Exception as exc:       # one bad file must not hide the messages of the others
            messages.append(("error", f"{f.name}: this file, or one of its sheets, could not be loaded. {exc}"))
    st.session_state["upload_messages"] = messages
    st.session_state["upload_round"] = st.session_state.get("upload_round", 0) + 1


def _upload_section(db: DatabaseManager) -> None:
    key = f"upload_{st.session_state.get('upload_round', 0)}"         # a new key gives an empty uploader
    files = st.file_uploader("Upload CSV or Excel files", type=["csv", "xlsx", "xlsm"],
                             accept_multiple_files=True, key=key)
    if files:
        st.button("Load into database", type="primary", on_click=_load_files, args=(db, key))
    for kind, text in st.session_state.pop("upload_messages", []):
        getattr(st, kind)(text)


def _inspect_section(db: DatabaseManager) -> None:
    datasets = db.list_datasets()
    if datasets.empty:
        st.info("Upload a file to start exploring.")
        return
    pick, one, many = st.columns([6, 1.2, 1.5], vertical_alignment="bottom")
    table = pick_table(pick, list(datasets["table_name"]), "explorer_table")
    if one.button("Bin", icon=":material/delete:", help="Move this table to the bin (restorable)", width="stretch"):
        _confirm_bin(db, [table])
    if many.button("Bin all", icon=":material/delete:", help="Move every table to the bin (restorable)", width="stretch"):
        _confirm_bin(db, list(datasets["table_name"]))
    # Two fixed places: if these appeared and disappeared, the tabs would move and jump back to the first one.
    message, version = st.container(), st.container()
    flash = st.session_state.pop("flash", None)
    if flash:
        message.success(flash)
        st.toast(flash)                 # the button may be far down the page, where the box above is not visible
    flash_warning = st.session_state.pop("flash_warning", None)
    if flash_warning:
        message.warning(flash_warning)
    view = "Original"
    if db.has_cleaned(table):
        view = version.radio("Version", ["Original", "Cleaned"], horizontal=True, key=f"view_{table}")
    df = db.get_cleaned(table) if view == "Cleaned" else db.get_table(table)

    s = prof.table_summary(df)
    # Only rules whose column exists in this table apply; nothing is changed or deleted by checking.
    rules = db.get_rules(table)
    applicable = {c: r for c, r in rules.items() if c in df.columns}
    report = validate(df, applicable) if applicable else pd.DataFrame()

    groups = clean.find_variant_groups(df)
    typos = prof.typo_suggestions(df, rules)
    trims = clean.find_trim_only(df, groups)
    # A typo can also have an extra space or two spellings: count it once.
    in_typos = {(t["column"], v) for t in typos for v in t["spellings"]}
    findings = (len(typos) + sum((c, old) not in in_typos for c, old, _, _ in trims)
                + sum(any((g["column"], v) not in in_typos for v, _ in g["variants"]) for g in groups))

    dates = text_dates.find_text_dates(df)

    st.caption(f"{plural(s['rows'], 'row')}, {plural(s['columns'], 'column')}. Problems found in "
               f"{'the cleaned copy' if view == 'Cleaned' else 'the original'}, one card per tab below:")
    cards = st.columns(5)
    problem_card(cards[0], "Text check", findings, "Spelling groups, possible typos and values with extra spaces.")
    problem_card(cards[1], "Dates", len(dates), "Columns whose dates are stored as text.")
    problem_card(cards[2], "Duplicates", s["duplicate_rows"], "Rows that repeat an earlier row.")
    problem_card(cards[3], "Missing", s["missing_cells"], f"Blank cells: {s['missing_pct']}% of all cells.")
    problem_card(cards[4], "Rules", len(report) if applicable else None,
                 "Values that break a rule you saved. A dash means that no rules are saved yet.")

    t_prev, t_text, t_dates, t_dups, t_missing, t_rules, t_cols = st.tabs(
        ["Preview", "Text check", "Dates", "Duplicates", "Missing", "Rules", "Columns"])

    with t_prev:
        _preview(df, view, report, table)
    with t_text:
        if not (groups or typos or trims):
            st.success("No spelling variants, possible typos or extra spaces found in text columns.")
        elif view == "Original":
            _text_fix_section(db, table, df, groups, typos, trims, rules)
        else:
            _text_left_section(df, groups, typos)
    with t_dates:
        if not dates:
            st.success("No dates stored as text.")
        elif view == "Cleaned":
            st.info("These columns are still text in the cleaned copy: "
                    f"{', '.join(plain(d['column']) for d in dates)}. Switch Version to Original to convert them.")
        else:
            _dates_section(db, table)
    with t_dups:
        if s["duplicate_rows"] == 0:
            st.success("No fully duplicated rows.")
        else:
            st.warning(f"{plural(s['duplicate_rows'], 'row')} repeat an earlier row. Nothing is deleted "
                       "unless you choose it below and press Apply.")
            dups = prof.find_duplicate_rows(df)
            if len(dups) > config.PREVIEW_MAX_ROWS:
                st.caption(f"Showing the first {config.PREVIEW_MAX_ROWS:,} of {len(dups):,} repeated rows.")
                dups = dups.head(config.PREVIEW_MAX_ROWS)
            if view == "Original":                      # show Excel row numbers, like the other tabs
                dups.index = dups.index + 2
                dups.index.name = "excel_row"
            st.dataframe(dups, width="stretch")
            _duplicates_section(db, table, view, df)
    with t_missing:
        if s["missing_cells"] == 0:
            st.success("No missing values.")
        else:
            _missing_section(db, table, view, df)
    with t_rules:
        _rules_editor(db, table, df)
        if not applicable:
            st.info("No rules saved for this table yet. Add some above to check its values.")
        elif report.empty:
            st.success(f"All values follow the {plural(len(applicable), 'rule')} saved for this table.")
        else:
            st.warning(f"{plural(len(report), 'rule violation')}. Row numbers match Excel (header = row 1). "
                       "Blank cells are not checked here; see Missing.")
            _rules_section(db, table, view, report, applicable)
    with t_cols:
        _columns_section(db, table, df)
    _log_section(db, table)


def _columns_section(db: DatabaseManager, table: str, df: pd.DataFrame) -> None:
    st.dataframe(prof.profile_columns(df), width="stretch", hide_index=True)
    st.caption("Averages, outliers and tests are on the **Statistics** page.")
    with st.expander("Stored types in the database"):
        st.dataframe(db.get_schema(table), width="stretch", hide_index=True)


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
        if st.button("Save rules", type="primary", key=f"save_rules_{table}"):
            new_rules, errors = rules_from_rows(edited.to_dict("records"), list(df.columns),
                                                [c for c in df.columns if pd.api.types.is_bool_dtype(df[c])])
            if errors:
                for e in errors:
                    st.error(e)
            else:
                db.save_rules(table, new_rules)
                _set_all(table, "rules", None)           # other rules give other rows: start from the saved decisions
                st.session_state["flash"] = f"Saved {len(new_rules)} rule(s) for this table."
                st.rerun()


KEEP_ALL = "Keep all copies (flagged)"
KEEP_FIRST = "Keep first, drop repeats"
DUP_LABELS = {KEEP_ALL: None, KEEP_FIRST: "dup_drop"}


def _set_all(table: str, tab: str, action: str | None) -> None:
    """Give every row of a tab's decision table the same action (None: show the saved decisions again)."""
    st.session_state[f"all_{tab}_{table}"] = action
    # a new key empties the editor, otherwise single choices made before would stay on top
    st.session_state[f"round_{tab}_{table}"] = st.session_state.get(f"round_{tab}_{table}", 0) + 1


def _editor_round(table: str, tab: str) -> int:
    return st.session_state.get(f"round_{tab}_{table}", 0)


def _set_all_buttons(table: str, tab: str, actions: list[str], note: str = "") -> None:
    """Shown under a decision table: one button per action that makes sense for every row."""
    label, *places = st.columns([1] + [1.4] * len(actions), vertical_alignment="center")
    label.markdown("Set all rows to:")
    for i, (place, action) in enumerate(zip(places, actions)):
        place.button(action, key=f"all_{tab}_{i}_{table}", width="stretch", on_click=_set_all, args=(table, tab, action))
    chosen = st.session_state.get(f"all_{tab}_{table}")
    if chosen:
        st.caption(f"All rows were set to '{chosen}'{note}. You can still change single rows. "
                   "Press **Apply decisions** to save.")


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
        chosen = st.session_state.get(f"all_dups_{table}")
        if chosen:
            rows = [{**r, "action": chosen} for r in rows]
    edited = st.data_editor(
        pd.DataFrame(rows), hide_index=True, width="stretch",
        key=f"dups_editor_{table}_{all_at_once}_{_editor_round(table, 'dups')}",
        disabled=["groups", "copies"] if all_at_once else ["excel_rows", "copies", "example"],
        column_config={"action": st.column_config.SelectboxColumn("action", options=list(DUP_LABELS), required=True)})
    if len(rows) > 1:
        _set_all_buttons(table, "dups", [KEEP_FIRST, KEEP_ALL])
    if st.button("Apply decisions", type="primary", key=f"apply_dups_{table}"):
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
            _set_all(table, "dups", None)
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
    existing = _existing_ops(db, table)
    current = {(o["row"], o["column"]): o for o in existing if o["op"] in clean.RULE_ACTIONS}
    corrected = text_corrections(db.get_table(table), report, existing, rules)
    done = len(corrected.keys() - current.keys())            # a saved drop or blank here undoes the correction
    if done:
        st.info(f"{plural(done, 'value')} below {'is' if done == 1 else 'are'} already corrected "
                "in the cleaned copy by your Text check fixes. Leave those on 'Keep flagged': nothing more to do.")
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
            rows.append({"column": col, "violations": len(part),
                         "already corrected": sum(c == col for _, c in corrected), "problem": ", ".join(part["rule_broken"].unique()),
                         "action": label_of.get(cur["op"], "Keep flagged") if cur else "Keep flagged",
                         "new_value": (cur.get("value") or "") if cur else ""})
        disabled = ["column", "violations", "already corrected", "problem"]
    else:
        for r in report.itertuples(index=False):
            cur = current.get((int(r.excel_row), r.column))
            rows.append({"excel_row": int(r.excel_row), "column": r.column, "value": str(r.value),
                         "problem": r.rule_broken,
                         "already corrected to": corrected.get((int(r.excel_row), r.column), ""),
                         "action": label_of.get(cur["op"], "Keep flagged") if cur else "Keep flagged",
                         "new_value": (cur.get("value") or "") if cur else ""})
        disabled = ["excel_row", "column", "value", "problem", "already corrected to"]
    chosen = st.session_state.get(f"all_rules_{table}")
    if chosen:                          # a value that Text check already corrected needs no decision
        rows = [{**r, "new_value": "", "action": "Keep flagged" if _needs_nothing(r, corrected) else chosen} for r in rows]
    shown = pd.DataFrame(rows)
    if not corrected:
        shown = shown.drop(columns=["already corrected", "already corrected to"], errors="ignore")
    edited = st.data_editor(
        shown, hide_index=True, width="stretch",
        key=f"rules_editor_{table}_{per_column}_{_editor_round(table, 'rules')}",
        disabled=disabled,
        column_config={"action": st.column_config.SelectboxColumn("action", options=list(RULE_LABELS), required=True),
                       "new_value": st.column_config.TextColumn("new value (only for 'Replace')")})
    if len(rows) > 1:
        _set_all_buttons(table, "rules", [k for k, v in RULE_LABELS.items() if v != "rule_replace"],
                         ", except values already corrected in Text check" if corrected else "")
    lost = _lost_corrections(edited.to_dict("records"), corrected)
    confirmed = True
    if lost:
        st.warning("\n".join(["These values are already corrected in Text check, so this is probably not needed:", ""]
                             + [f"- {line}" for line in lost]))
        confirmed = st.checkbox("I understand, do it anyway", key=f"lose_corrections_{table}_{hash(tuple(lost))}")
    if st.button("Apply decisions", type="primary", key=f"apply_rules_{table}", disabled=not confirmed):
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
            _set_all(table, "rules", None)
            st.session_state["flash"] = "Decisions applied to the cleaned copy. Switch Version to Cleaned to see it."
            st.rerun()


def _needs_nothing(row: dict, corrected: dict) -> bool:
    """Is every value behind this row of the Rules table already corrected in Text check?"""
    if "excel_row" in row:
        return (row["excel_row"], row["column"]) in corrected
    return row["already corrected"] == row["violations"]


def _lost_corrections(choices: list[dict], corrected: dict) -> list[str]:
    """Choices that would drop or blank a value which Text check has already corrected, one sentence each."""
    lines = []
    for r in choices:
        code, col = RULE_LABELS[r["action"]], r["column"]
        if code not in ("rule_drop", "rule_blank"):
            continue
        if "excel_row" in r:
            new = corrected.get((int(r["excel_row"]), col))
            if new is None:
                continue
            what = (f"Row {r['excel_row']}, {plain(col)}: {plain(repr(r['value']))} is already "
                    f"{plain(repr(new))}.")
            effect = ("Dropping deletes the whole row, with its other answers." if code == "rule_drop"
                      else "Excluding it leaves the cell blank.")
        else:
            n = sum(c == col for _, c in corrected)
            if not n:
                continue
            what = f"{plain(col)}: {plural(n, 'value')} already corrected."
            effect = ("Dropping deletes those whole rows, with their other answers." if code == "rule_drop"
                      else "Excluding leaves those cells blank.")
        lines.append(f"{what} {effect}")
    return lines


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


KEEP_TEXT = "Keep as text"


def _date_reason(d: dict) -> str:
    """Why this order was chosen, or why the user has to choose."""
    if d["order"] == "any":
        return ""
    if d["order"] == "either":
        return (f"Every date here can be read both ways ({plain(d['unsure'])}), so only you can say which is right. "
                "Turkish files usually write the day first, US files the month.")
    if d["order"] == "mixed":
        return "Some dates only fit with the day first and others only with the month first. Check where they come from."
    return f"{plain(d['proof'])} only fits with the {d['order'].removesuffix(' first')} first."


def _dates_section(db: DatabaseManager, table: str) -> None:
    existing = _existing_ops(db, table)
    saved = {o["column"]: o["value"] for o in existing if o["op"] in clean.DATE_ACTIONS}
    # the values as they are when the dates are read: after Text check, Rules and Missing, before rows are dropped
    before, _ = clean.apply_operations(db.get_table(table), [o for o in existing if o["op"] not in
                                                             clean.DATE_ACTIONS | clean.DROP_ACTIONS])
    st.markdown("**Turn text into real dates**")
    st.caption("Text dates cannot be sorted by day or grouped by month. Nothing changes until you approve, and the "
               "original stays as it is.")
    ops, undecided = [], []
    for d in text_dates.find_text_dates(before):
        col = d["column"]
        left, right = st.columns(2, vertical_alignment="center")
        left.markdown(f"**{plain(col)}**: {plural(d['filled'], 'value')}  \n{_date_reason(d)}")
        if d["order"] == "any":
            labels = {"Convert to dates": text_dates.DAY_FIRST, KEEP_TEXT: None}
        else:
            labels = {f"{order.capitalize()}: {d['unsure'] or d['proof']} is {shown:%d %B %Y}" if shown else order.capitalize(): order
                      for order in (text_dates.DAY_FIRST, text_dates.MONTH_FIRST)
                      for shown in [text_dates.read_date(d["unsure"] or d["proof"], order)]} | {KEEP_TEXT: None}
        start = saved.get(col) or {"any": text_dates.DAY_FIRST}.get(d["order"], d["order"])
        options = list(labels)
        index = next((i for i, k in enumerate(options) if labels[k] == start), None)
        choice = right.selectbox(f"How to read {col}", options, index=index, label_visibility="collapsed",
                                 placeholder="Choose how to read it", key=f"date_{table}_{col}")
        if d["maybe_swapped"]:
            st.warning(f"{plain(col)}: Excel may have swapped day and month in some rows before you uploaded the file. "
                       "The text dates all have a day above 12 and the real dates never do, which happens when a file "
                       "is opened in an Excel with the other date order. Compare a few rows with the source.")
        if choice is None:
            undecided.append(col)
            continue
        if labels[choice] is None:
            continue
        ops.append({"op": "text_to_date", "column": col, "value": labels[choice]})
        read = text_dates.to_dates(before[col], labels[choice])
        lost = before[col][before[col].notna() & read.isna()].astype(str).value_counts()
        example = pd.DataFrame({"in the file": before[col], "becomes": read.dt.strftime("%d %B %Y")})[read.notna()]
        with st.expander(f"{plural(int(read.notna().sum()), 'date')} read from {col}: look at some of them"):
            st.dataframe(example.drop_duplicates().head(config.DATE_EXAMPLES), hide_index=True, width="stretch")
        if len(lost):
            shown = ", ".join(f"{v!r} ({n})" for v, n in list(lost.items())[:config.SPELLINGS_IN_LABEL])
            more = f" and {len(lost) - config.SPELLINGS_IN_LABEL} more" if len(lost) > config.SPELLINGS_IN_LABEL else ""
            st.warning(f"{plain(col)}: {plural(int(lost.sum()), 'value')} cannot be read as a date this way and will be "
                       f"blank in the cleaned copy: {plain(shown)}{more}. To keep them, choose '{KEEP_TEXT}' or fix the file.")
    if undecided:
        st.info(f"Not decided yet, so it stays text: {', '.join(map(plain, undecided))}.")
    if st.button("Approve dates", icon=":material/check:", type="primary", key=f"apply_dates_{table}",
                 disabled=not ops and not saved):
        _rebuild(db, table, clean.DATE_ACTIONS, ops)
        st.session_state["flash"] = "Dates applied to the cleaned copy. Switch Version to Cleaned to see it."
        st.rerun()


def _missing_section(db: DatabaseManager, table: str, view: str, df: pd.DataFrame) -> None:
    counts = df.isna().sum()
    blanks = {c: int(n) for c, n in counts[counts > 0].sort_values(ascending=False, kind="stable").items()}
    cols = list(blanks)                                              # most blanks first
    if view == "Cleaned":
        st.info("These blanks are left in the cleaned copy. Switch Version to Original to change decisions about them.")
        st.dataframe(pd.DataFrame({"column": cols, "blank_cells": list(blanks.values())}), width="stretch",
                     hide_index=True)
        return
    st.markdown("**Decide what to do with blanks.**")
    st.caption("Click a cell in the **action** column to open its dropdown and choose.")
    st.caption("For a few random gaps, leaving them blank is the safest default: averages and counts simply "
               "ignore them. Filling in a value invents data; dropping rows also discards that person's other answers.")
    label_of = {v: k for k, v in MISSING_LABELS.items() if v}
    existing = [o for o in _existing_ops(db, table) if o["op"] in clean.MISSING_ACTIONS]
    rows = []
    for c in cols:
        cur = next((o for o in existing if o["column"] == c), None)
        rows.append({"column": c, "blank_cells": blanks[c],
                     "blank_pct": round(100 * blanks[c] / len(df), 2),
                     "action": label_of.get(cur["op"], KEEP_BLANK) if cur else KEEP_BLANK,
                     "fill_value": (cur.get("value") or "") if cur else ""})
    chosen = st.session_state.get(f"all_missing_{table}")
    if chosen:
        rows = [{**r, "action": chosen, "fill_value": ""} for r in rows]
    edited = st.data_editor(
        pd.DataFrame(rows), hide_index=True, width="stretch",
        key=f"missing_editor_{table}_{_editor_round(table, 'missing')}",
        disabled=["column", "blank_cells", "blank_pct"],
        column_config={"action": st.column_config.SelectboxColumn("action", options=list(MISSING_LABELS), required=True),
                       "fill_value": st.column_config.TextColumn("value (only for 'Fill')")})
    if len(rows) > 1:                   # no button for 'Fill': each column needs its own value
        _set_all_buttons(table, "missing", [k for k, v in MISSING_LABELS.items() if v != "missing_fill"])
    if st.button("Apply decisions", type="primary", key=f"apply_missing_{table}"):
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
                order = next((o["value"] for o in _existing_ops(db, table)
                              if o["op"] in clean.DATE_ACTIONS and o["column"] == col), None)
                if not err and order and text_dates.read_date(value, order) is None:
                    err = "this column is converted to dates, so enter a date like 15.01.2026"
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
            _set_all(table, "missing", None)
            st.session_state["flash"] = "Decisions applied to the cleaned copy. Switch Version to Cleaned to see it."
            st.rerun()


def _text_left_section(df: pd.DataFrame, groups: list[dict], typos: list[dict]) -> None:
    """What is left in the cleaned copy; decisions are made on the original."""
    st.info("These are left in the cleaned copy. Switch Version to Original to review or redo the cleaning.")
    variants, spaces = prof.find_text_variants(df, groups), prof.find_extra_spaces(df)
    if not variants.empty:
        st.markdown("**Same text, different spelling** (case, spaces or accents)")
        st.dataframe(variants, width="stretch", hide_index=True)
    if typos:
        st.markdown("**Possible typos**")
        st.dataframe(pd.DataFrame(typos)[["column", "value", "rows", "suggestion", "suggestion_rows", "why"]],
                     width="stretch", hide_index=True)
    if not spaces.empty:
        st.markdown("**Extra spaces**")
        st.dataframe(spaces, width="stretch", hide_index=True)


def _text_fix_section(db: DatabaseManager, table: str, raw_df: pd.DataFrame, groups: list[dict], typos: list[dict],
                      trims: list[tuple], rules: dict) -> None:
    """Review and approve fixes. Always works from the ORIGINAL table and writes a separate cleaned copy, so the
    raw data is never changed."""
    st.caption("Nothing changes until you approve at the bottom. Your original table is never changed: approving "
               "creates a separate cleaned copy and a log of every change. Quotes show the exact text, including "
               "spaces.")
    fixes = []
    kept = {}                    # (column, normalized value) -> the spelling chosen above
    if groups:
        st.markdown("**Same text, different spelling: which one should be kept?**")
        st.caption("These values differ only by case, spaces or accents, so SQL's GROUP BY counts them as different "
                   "categories. Power BI ignores case and trailing spaces, but still splits 'ISTANBUL' and "
                   "'İstanbul'.")
    for i, g in enumerate(groups):
        counts = dict(g["variants"])
        # never offer a spelling with extra spaces: it would be cleaned into a value that Text check reports again
        tidy: dict[str, int] = {}
        for v, n in counts.items():
            tidy[" ".join(v.split())] = tidy.get(" ".join(v.split()), 0) + n
        options = sorted(tidy, key=lambda v: -tidy[v])
        # If the table has an 'allowed values' rule for this column, the correct spelling is known:
        # preselect it instead of guessing that the most frequent spelling is the right one.
        allowed = rules.get(g["column"], {}).get("values", [])
        preferred = [v for v in options if v in allowed]
        found = ", ".join(f"{v!r} ({n:,})" for v, n in list(counts.items())[:config.SPELLINGS_IN_LABEL])
        if len(counts) > config.SPELLINGS_IN_LABEL:
            found += f" and {len(counts) - config.SPELLINGS_IN_LABEL} more"
        left, right = st.columns(2, vertical_alignment="center")
        left.markdown(f"**{plain(g['column'])}**: {plain(found)}")
        keep = right.selectbox(
            f"{g['column']}, group {i + 1}: which spelling should be kept?", options, label_visibility="collapsed",
            index=options.index(preferred[0]) if preferred else 0, key=f"keep_{table}_{i}",
            format_func=lambda v, c=tidy, a=allowed: f"Keep {v!r}  ({plural(c[v], 'row')})"
                                                       + ("  ✔ in your allowed list" if v in a else ""))
        fixes += [{"column": g["column"], "old": v, "new": keep} for v in counts if v != keep]
        kept[(g["column"], prof.normalize_text(keep))] = keep
    if typos:
        st.markdown("**Possible typos: tick the ones to fix**")
        st.caption("Rare spellings that look very similar to another value. They are only suggestions: two real names "
                   "can also look alike, so check each one.")
    for i, t in enumerate(typos):
        if st.checkbox(f"**{plain(t['column'])}**: change {plain(repr(t['value']))} ({plural(t['rows'], 'row')}) to "
                       f"{plain(repr(t['suggestion']))} "
                       f"({plural(t['suggestion_rows'], 'row')}, {t['why']})", value=False, key=f"typo_{table}_{i}"):
            # every spelling of the typo ('Yazılm', 'yazılm ') goes to the target, written the way it was
            # chosen in the spelling groups above; added after them, so they cannot undo it
            new = kept.get((t["column"], prof.normalize_text(t["suggestion"])), t["suggestion"])
            fixes += [{"column": t["column"], "old": v, "new": new} for v in t["spellings"]]
    if trims:
        st.markdown("**Extra spaces**")
        if st.checkbox(f"Trim extra spaces in {plural(len(trims), 'other value')} with no clean twin",
                       value=True, key=f"trim_{table}"):
            fixes += [{"column": c, "old": o, "new": n} for c, o, n, _ in trims]
    _, plan = clean.apply_fixes(raw_df, fixes)
    st.markdown("**Planned changes**")
    if plan.empty:
        st.info("No changes planned.")
        return
    st.dataframe(_quoted(plan), width="stretch", hide_index=True)
    st.caption(f"{plural(int(plan['rows_affected'].sum()), 'cell')} will change in the cleaned copy.")
    if st.button("Approve and create cleaned table", icon=":material/check:", type="primary"):
        text_ops = [{"op": "replace_text", **f} for f in fixes]
        _rebuild(db, table, {"replace_text"}, text_ops)
        applicable = {c: r for c, r in rules.items() if c in raw_df.columns}
        corrected = text_corrections(raw_df, validate(raw_df, applicable), text_ops, applicable) if applicable else {}
        dropped = sorted({o["row"] for o in _existing_ops(db, table)
                          if o["op"] in ("rule_drop", "rule_blank") and (o["row"], o["column"]) in corrected})
        if dropped:
            st.session_state["flash_warning"] = (
                f"Still dropped or set blank by your decisions in the Rules tab, although now corrected here: "
                f"row {', '.join(map(str, dropped[:config.ROWS_IN_MESSAGE]))}"
                f"{' and more' if len(dropped) > config.ROWS_IN_MESSAGE else ''}. "
                "To keep the corrected values, set them to 'Keep flagged' in Rules and press Apply.")
        st.session_state["flash"] = "Cleaned table created. Switch Version to Cleaned to see it."
        st.rerun()


def _bin_section(db: DatabaseManager) -> None:
    binned = db.list_bin()
    if binned.empty:
        return
    names = list(binned["table_name"])
    with st.expander(f"Bin ({len(names)})", icon=":material/delete:"):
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
    page_title("Data Explorer")
    with st.container():             # one fixed place: see the comment about jumping tabs in _inspect_section
        _upload_section(db)
    st.divider()
    _inspect_section(db)
    _bin_section(db)
