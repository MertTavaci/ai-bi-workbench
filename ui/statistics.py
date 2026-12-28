"""Statistics page: describe one column, compare two, or look at all correlations."""
import pandas as pd
import streamlit as st

import config
from modules import data_profiling as prof
from modules import statistics as stat
from modules.database_manager import DatabaseManager
from modules.validation import validate
from ui.common import demo_button, pick_table, plain, plural

ALL, ONE, TWO, MATRIX = "All columns", "One column", "Two columns", "Correlations"
LEVEL = f"{100 * (1 - config.STATS_ALPHA):.0f}%"
NAMES = {"ci_low": f"mean {LEVEL} CI from", "ci_high": "to", "sd": "std dev"}


def _colors() -> dict:
    """The chart colours have a light and a dark step (validated palette of the dataviz guide)."""
    dark = getattr(st.context.theme, "type", None) == "dark"
    return ({"main": "#338ced", "second": "#e76624", "low": "#eb6263", "mid": "#383838", "high": "#338ced", "empty": "#191919"}
            if dark else
            {"main": "#257de0", "second": "#f47230", "low": "#ec4647", "mid": "#efefef", "high": "#257de0", "empty": "#ffffff"})


def _table(df: pd.DataFrame, names: dict | None = None) -> None:
    """Numbers with enough digits to read; p-values never shown as 0."""
    out = df.rename(columns=names or {})
    for c in out.columns:
        if "p-value" in str(c) or str(c) == "corrected p":
            out[c] = out[c].map(lambda p: "" if pd.isna(p) else "< 0.001" if p < 0.001 else f"{p:.3f}")
    for c in out.select_dtypes("float").columns:
        out[c] = out[c].round(1) if "%" in str(c) or c == "percent" else out[c].map(stat.rounded)
    formats = {c: st.column_config.NumberColumn(format="localized") for c in out.select_dtypes("number").columns}
    st.dataframe(out, width="stretch", hide_index=True, column_config=formats)


def _digits(values: pd.Series) -> str:
    """Number format of a tooltip: 2 decimals, or 4 significant digits when everything is small."""
    return ",.2~f" if values.abs().max() >= 1 else ",.4~r"


def _chart(data: pd.DataFrame, spec: dict, height: int = 280) -> None:
    st.vega_lite_chart(data, {"height": height, "config": {"axisQuantitative": {"tickCount": 8}}, **spec}, width="stretch")


def _bars(freq: pd.DataFrame, title: str) -> None:
    _chart(freq, {"mark": {"type": "bar", "size": 22, "cornerRadiusEnd": 4, "color": _colors()["main"]}, "encoding": {
        "y": {"field": "value", "type": "nominal", "sort": None, "title": title, "axis": {"labelLimit": 220}},
        "x": {"field": "count", "type": "quantitative", "title": "rows", "axis": {"tickMinStep": 1}},
        "tooltip": [{"field": "value"}, {"field": "count"}, {"field": "percent", "format": ".1f"}]}},
        height=60 + 32 * len(freq))


def _boxes(groups: pd.DataFrame, title: str, group_title: str | None) -> None:
    """Box plots drawn from the summary, so no rows are sent to the browser."""
    color = _colors()
    y = {"field": "group", "type": "nominal", "sort": None, "title": group_title, "axis": {"labelLimit": 220}}
    tip = [{"field": f, "type": "nominal" if f == "group" else "quantitative", "format": "" if f == "group" else _digits(groups["max"])}
           for f in ("group", "n", "min", "q1", "median", "mean", "q3", "max", "outliers")]
    x = {"type": "quantitative", "title": title, "scale": {"zero": False}}
    _chart(groups, {"encoding": {"y": y, "tooltip": tip}, "layer": [
        {"mark": {"type": "rule", "color": color["main"]},
         "encoding": {"x": {**x, "field": "whisker_low"}, "x2": {"field": "whisker_high"}}},
        {"mark": {"type": "bar", "size": 20, "color": color["main"], "opacity": .45},
         "encoding": {"x": {**x, "field": "q1"}, "x2": {"field": "q3"}}},
        {"mark": {"type": "tick", "size": 20, "thickness": 3, "color": color["main"]},
         "encoding": {"x": {**x, "field": "median"}}},
        {"mark": {"type": "point", "shape": "diamond", "filled": True, "size": 80, "opacity": 1, "color": color["second"]},
         "encoding": {"x": {**x, "field": "mean"}}}]}, height=60 + 40 * len(groups))
    st.caption("Box: the middle half of the values, with the median as a line. Orange diamond: the mean. The thin line "
               "reaches the last value within 1.5 box lengths; values beyond it are counted as outliers.")


def _means(groups: pd.DataFrame, title: str, group_title: str) -> None:
    color = _colors()["main"]
    x = {"type": "quantitative", "title": f"mean of {title}", "scale": {"zero": False}}
    _chart(groups, {"encoding": {
        "y": {"field": "group", "type": "nominal", "sort": None, "title": group_title, "axis": {"labelLimit": 220}},
        "tooltip": [{"field": "group"}, {"field": "n"}, *({"field": f, "type": "quantitative", "format": _digits(groups["max"])}
                                                          for f in ("mean", "ci_low", "ci_high", "median"))]},
        "layer": [
            {"mark": {"type": "rule", "strokeWidth": 2, "color": color},
             "encoding": {"x": {**x, "field": "ci_low"}, "x2": {"field": "ci_high"}}},
            {"mark": {"type": "point", "filled": True, "size": 110, "opacity": 1, "color": color},
             "encoding": {"x": {**x, "field": "mean"}}}]}, height=60 + 36 * len(groups))
    st.caption(f"Dot: the mean of the group. Line: its {LEVEL} confidence interval; a small group gives a long line.")


def _heatmap(cells: pd.DataFrame, x_title: str, y_title: str, color: dict, text_format: str, strong: str) -> None:
    """cells: row, col, value. 'strong': when the text sits on a dark cell and must be white."""
    order = {"x": list(dict.fromkeys(cells["col"])), "y": list(dict.fromkeys(cells["row"]))}
    _chart(cells, {"encoding": {
        "x": {"field": "col", "type": "nominal", "sort": order["x"], "title": x_title,
              "axis": {"labelAngle": -30, "labelLimit": 160, "domain": False, "ticks": False}},
        "y": {"field": "row", "type": "nominal", "sort": order["y"], "title": y_title,
              "axis": {"labelLimit": 220, "domain": False, "ticks": False}},
        "tooltip": [{"field": "row"}, {"field": "col"}, {"field": "value", "type": "quantitative", "format": text_format}]},
        "layer": [
            {"mark": {"type": "rect", "stroke": _colors()["empty"], "strokeWidth": 2},
             "encoding": {"color": {"field": "value", "type": "quantitative", "legend": None, **color}}},
            {"mark": {"type": "text"}, "encoding": {
                "text": {"field": "value", "type": "quantitative", "format": text_format},
                "color": {"condition": {"test": strong, "value": "#ffffff"},
                          "value": "#efefef" if _colors()["mid"] == "#383838" else "#191919"}}}]},
        height=110 + 36 * len(order["y"]))


def _long(matrix: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame([{"row": str(r), "col": str(c), "value": matrix.loc[r, c]}
                         for r in matrix.index for c in matrix.columns if pd.notna(matrix.loc[r, c])])


def _result(r: dict) -> None:
    """Headline sentence, tests and notes: the same place for every kind of comparison."""
    st.info(plain(r["headline"]))
    for note in r["notes"]:
        st.warning(plain(note))
    if not r["tests"].empty:
        _table(r["tests"], {"ci_low": f"{LEVEL} CI from", "ci_high": "to"})


def _spelling_warning(df: pd.DataFrame, columns: list[str], rules: dict) -> None:
    """'Satış' and 'SATIŞ' would be two groups, and small extra groups change every test."""
    messy = {g["column"] for g in prof.variant_groups(df[columns])}
    messy |= {t["column"] for t in prof.typo_suggestions(df[columns], rules)}
    if messy:
        st.warning(f"{', '.join(plain(c) for c in columns if c in messy)}: some groups look like the same one spelled "
                   "differently, and are counted apart. Fix them in **Text check** on the Data Explorer page first.")


def _all_columns(df: pd.DataFrame, numbers: list[str], categories: list[str], left_out: dict) -> None:
    if numbers:
        st.subheader("Number columns")
        _table(stat.describe_table(df, numbers), NAMES)
        st.caption(f"CI: {LEVEL} confidence interval of the mean. Skewness: 0 is symmetric, above 0 has a long tail of "
                   "high values. Kurtosis: above 0 has heavier tails than a normal distribution. Outliers follow the "
                   "IQR rule (1.5 x IQR): candidates to review, not necessarily errors.")
    if categories:
        st.subheader("Category columns")
        _table(stat.category_table(df, categories))
    if left_out:
        st.caption("Not analysed: " + "; ".join(f"{plain(c)} ({why})" for c, why in left_out.items()) + ".")


def _one_column(df: pd.DataFrame, table: str, numbers: list[str], categories: list[str], rules: dict) -> None:
    col = st.selectbox("Column", numbers + categories, key=f"stats_one_{table}")
    s = df[col]
    if col in categories:
        _spelling_warning(df, [col], rules)
    if col in numbers:
        d = stat.describe(s)
        cards = st.columns(4)
        cards[0].metric("Mean", stat.short(d["mean"]))
        cards[1].metric("Median", stat.short(d["median"]))
        cards[2].metric("Standard deviation", stat.short(d["sd"]))
        cards[3].metric("Values", f"{d['n']:,}", help=f"{plural(d['missing'], 'blank cell')} left out.")
        if not pd.isna(d["ci_low"]):
            st.caption(f"{LEVEL} confidence interval of the mean: {stat.short(d['ci_low'])} to {stat.short(d['ci_high'])}. It describes "
                       "the group behind the data only if these rows are a random sample of it.")
    rating = col in numbers and stat.is_rating(s)
    if col in categories or rating:
        freq = stat.frequencies(s)
        _bars(freq, col)
        _table(freq)
        if rating:
            st.caption("Whole numbers with few different values are read as a rating: the steps have an order, but the "
                       "distance between them may differ. The median and the shares are safer than the mean.")
        return
    color = _colors()
    _chart(stat.histogram(s), {"mark": {"type": "bar", "color": color["main"], "binSpacing": 2}, "encoding": {
        "x": {"field": "from", "type": "quantitative", "bin": {"binned": True}, "title": col, "scale": {"zero": False}},
        "x2": {"field": "to"}, "y": {"field": "count", "type": "quantitative", "title": "rows", "axis": {"tickMinStep": 1}},
        "tooltip": [{"field": f, "type": "quantitative", "format": _digits(s) if f != "count" else ","}
                    for f in ("from", "to", "count")]}})
    _boxes(pd.DataFrame([{"group": "all rows", **d}]), col, None)
    if d["n"] < 3 or d["min"] == d["max"]:
        return
    st.markdown("**Is it close to a normal distribution?**")
    normal = stat.normality(s)
    ends = pd.DataFrame({"expected": normal["qq"]["expected"].iloc[[0, -1]]})
    ends["actual"] = ends["expected"]
    axis = {"type": "quantitative", "scale": {"zero": False}}
    _chart(None, {"encoding": {"x": {**axis, "field": "expected", "title": "value expected if normal"},
                               "y": {**axis, "field": "actual", "title": f"actual {col}"}}, "layer": [
        {"data": {"values": ends.to_dict("records")}, "mark": {"type": "line", "strokeDash": [6, 4], "color": "#888888"}},
        {"data": {"values": normal["qq"].to_dict("records")},
         "mark": {"type": "point", "filled": True, "size": 50, "color": color["main"]}}]})
    shapiro = (f" Shapiro-Wilk test: {stat.p_text(normal['p'])}. A small p-value means not normal, but with many rows "
               "even a harmless difference gets one, so trust the picture more." if not pd.isna(normal["p"]) else "")
    st.caption(f"Q-Q plot: the closer the dots are to the dashed line, the closer to normal.{shapiro}")


def _two_columns(df: pd.DataFrame, table: str, numbers: list[str], categories: list[str], rules: dict) -> None:
    st.caption("Pick any two columns. The right test is chosen from what they contain: numbers or categories.")
    options = numbers + categories
    if len(options) < 2:
        st.info("At least two columns that can be analysed are needed.")
        return
    left, right = st.columns(2)
    a = left.selectbox("First column", options, key=f"stats_a_{table}")
    others = [c for c in options if c != a]
    wanted = next((i for i, c in enumerate(others) if c in categories), 0)      # number by category is the usual question
    b = right.selectbox("Second column", others, index=wanted, key=f"stats_b_{table}")
    _spelling_warning(df, [c for c in (a, b) if c in categories], rules)
    if a in numbers and b in numbers:
        r = stat.correlate(df, a, b)
        _result(r)
        if r["points"].empty:
            return
        color, x = _colors(), {"type": "quantitative", "scale": {"zero": False}}
        ends = [{"x": v, "y": r["line"]["intercept"] + r["line"]["slope"] * v}
                for v in (float(r["points"]["x"].min()), float(r["points"]["x"].max()))]
        _chart(None, {"encoding": {"x": {**x, "field": "x", "title": a}, "y": {**x, "field": "y", "title": b}}, "layer": [
            {"data": {"values": r["points"].to_dict("records")},
             "mark": {"type": "point", "filled": True, "opacity": .6, "color": color["main"]},
             "encoding": {"size": {"field": "rows", "type": "quantitative", "legend": None, "scale": {"range": [50, 500]}},
                          "tooltip": [{"field": "x", "title": a}, {"field": "y", "title": b}, {"field": "rows"}]}},
            {"data": {"values": ends}, "mark": {"type": "line", "strokeWidth": 2, "color": color["second"]}}]}, height=380)
        st.caption(f"{plural(r['n'], 'row')} with both values. A bigger dot is more rows at the same point. Orange: the "
                   f"best straight line, {plain(b)} = {stat.short(r['line']['intercept'])} {'-' if r['line']['slope'] < 0 else '+'} "
                   f"{stat.short(abs(r['line']['slope']))} × {plain(a)}; it explains "
                   f"{100 * r['line']['r2']:.0f}% of the variation (R²)."
                   + (f" The chart shows a random {config.STATS_MAX_POINTS:,} of the points; the tests use all rows."
                      if r["sampled"] else ""))
    elif a in categories and b in categories:
        r = stat.cross_table(df, a, b)
        _result(r)
        if r["counts"].empty:
            return
        ramp = ["#383838", "#1757ac"] if _colors()["mid"] == "#383838" else ["#efefef", "#1757ac"]
        st.markdown(f"**Of each {plain(a)}, what share has each {plain(b)}? (row %)**")
        _heatmap(_long(r["percent"]), b, a, {"scale": {"domain": [0, 100], "range": ramp}}, ".0f", "datum.value > 45")
        st.markdown("**Number of rows**")
        st.dataframe(r["counts"], width="stretch")
    else:
        number, category = (a, b) if a in numbers else (b, a)
        r = stat.compare_groups(df, number, category)
        _result(r)
        if r["groups"].empty:
            return
        (_means if stat.is_rating(df[number]) else _boxes)(r["groups"], number, category)
        _table(r["groups"].drop(columns=["whisker_low", "whisker_high", "kurtosis"]), NAMES)
        if not r["pairs"].empty:
            st.markdown("**Which groups differ from each other?**")
            _table(r["pairs"])
            st.caption("Differences of the means (Welch's t-test). The p-values are already corrected for comparing "
                       "many pairs (Holm).")
    st.caption("The tests assume that each row is a separate case (one person, one order). A link between two columns "
               "does not show that one causes the other.")


def _correlations(df: pd.DataFrame, table: str, numbers: list[str]) -> None:
    if len(numbers) < 2:
        st.info("At least two number columns are needed.")
        return
    ratings = any(stat.is_rating(df[c]) for c in numbers)
    columns = st.multiselect("Number columns", numbers, default=numbers[:config.STATS_MATRIX_COLUMNS],
                             key=f"stats_matrix_{table}")
    method = st.radio("Measure", ["Pearson", "Spearman"], index=int(ratings), horizontal=True, key=f"stats_method_{table}",
                      help="Pearson looks for a straight line. Spearman uses the order only: better for ratings such as "
                           "1-5 and less sensitive to outliers.")
    if len(columns) < 2:
        st.info("Choose at least two columns.")
        return
    matrix, pairs = stat.correlation_pairs(df, columns, method.lower())
    if pairs.empty:
        st.info("No correlation can be calculated: at least 4 rows with both values, and columns that vary, are needed.")
        return
    c = _colors()
    _heatmap(_long(matrix), None, None, {"scale": {"domain": [-1, 0, 1], "range": [c["low"], c["mid"], c["high"]]}},
             ".2f", "abs(datum.value) > 0.6")
    st.caption("+1: they rise together. -1: one rises while the other falls. 0: no link of this kind.")
    st.markdown("**Every pair, strongest first**")
    _table(pairs)
    st.caption("With many pairs, some look significant by chance alone. 'corrected p' allows for that "
               "(Benjamini-Hochberg): use it rather than the p-value.")


def render(db: DatabaseManager) -> None:
    st.title("Statistics")
    datasets = db.list_datasets()
    if datasets.empty:
        st.info("Upload a file on the **Data Explorer** page, or load the demo data, to start.")
        demo_button(db)
        return
    pick, version = st.columns([3, 1], vertical_alignment="bottom")
    table = pick_table(pick, list(datasets["table_name"]), "stats_table")
    cleaned = db.has_cleaned(table)
    view = version.radio("Version", ["Cleaned", "Original"], horizontal=True, key=f"stats_view_{table}") if cleaned else "Original"
    df = db.get_cleaned(table) if view == "Cleaned" else db.get_table(table)

    rules = {c: r for c, r in db.get_rules(table).items() if c in df.columns}
    broken = len(validate(df, rules)) if rules else 0
    repeats = prof.count_duplicate_rows(df)
    problems = st.container()
    leave_out = broken and st.checkbox(f"Leave out {plural(broken, 'value')} that break your rules",
                                       key=f"stats_valid_{table}", help="Only for this page; the data is not changed.")
    lines = []
    if leave_out:
        df, _ = stat.without_violations(df, rules)
    elif broken:
        lines.append(f"- {plural(broken, 'value')} that break your rules are included in the results below.")
    if repeats:
        lines.append(f"- {plural(repeats, 'row')} repeat an earlier row and are counted again. If they are double "
                     "entries, drop them on the **Data Explorer** page: repeats make p-values look smaller than they are.")
    if lines:
        problems.warning("\n".join(lines))

    numbers, categories, left_out = stat.split_columns(df, rules)
    section = st.radio("Show", [ALL, ONE, TWO, MATRIX], horizontal=True, label_visibility="collapsed", key="stats_section")
    if not numbers and not categories:
        st.info("No number or category columns to analyse in this table.")
        _all_columns(df, numbers, categories, left_out)
    elif section == ALL:
        _all_columns(df, numbers, categories, left_out)
    elif section == ONE:
        _one_column(df, table, numbers, categories, rules)
    elif section == TWO:
        _two_columns(df, table, numbers, categories, rules)
    else:
        _correlations(df, table, numbers)
