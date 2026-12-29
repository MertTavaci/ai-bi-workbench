"""Statistics page: describe one column, compare two, or look at all correlations."""
import pandas as pd
import streamlit as st

import config
from modules import data_profiling as prof
from modules import interpretation as explain
from modules import statistics as stat
from modules.database_manager import DatabaseManager
from modules.validation import validate
from ui.common import demo_button, pick_table, plain, plural
from ui.style import follow_theme, is_dark, page_title

ALL, ONE, TWO, MATRIX = "All columns", "One column", "Two columns", "Correlations"
LEVEL = f"{100 * (1 - config.STATS_ALPHA):.0f}%"
# One sentence per term, shown when the mouse is on a column header.
HELP_MARK = "ˀ"         # a small raised question mark: the headers are drawn as one text, in one size
TERMS = {
    "column": "The column of your table that this row describes.",
    "column A": "The first column of the pair.",
    "column B": "The second column of the pair.",
    "group": "The rows that share this category.",
    "group A": "The first group of the pair.",
    "group B": "The second group of the pair.",
    "n": "How many filled-in values were used.",
    "missing": "How many cells are blank; blanks are left out of every calculation.",
    "mean": "The average: the sum of the values divided by how many there are.",
    f"{LEVEL} CI": f"Confidence interval: the range where the true value probably lies ({LEVEL} confidence); narrow means precise.",
    "std dev": "Standard deviation: how far values typically are from the average; small means they are alike.",
    "min": "The lowest value.",
    "q1": "First quartile: a quarter of the values are at or below this.",
    "median": "The middle value: half of the values are below it and half above; one extreme value hardly moves it.",
    "q3": "Third quartile: three quarters of the values are at or below this.",
    "max": "The highest value.",
    "skewness": "Which side has the longer tail: about 0 is even, above 0 is a tail of high values, below 0 of low values.",
    "kurtosis": "How common extreme values are: about 0 is like a normal distribution, a high number means a few very extreme values.",
    "outliers": "How many values lie unusually far from the middle half (more than 1.5 times its width); check them, they may be correct.",
    "categories": "How many different values the column has.",
    "most common": "The value that appears most often.",
    "its share %": "The share of filled-in rows that have the most common value.",
    "count": "How many rows have this value.",
    "percent": "The share of all filled-in rows that have this value.",
    "cumulative %": "The share of rows with this value or one listed above it.",
    "test": "The name of the statistical test, for looking it up or for a report.",
    "measure": "The name of the measure, for looking it up or for a report.",
    "question": "What the test answers, in plain words.",
    "statistic": "The number the test calculates on the way to the p-value; you rarely need it by itself.",
    "df": "Degrees of freedom: follows from the size of the table and is needed to look up the p-value.",
    "p-value": f"How likely a result at least this strong is by chance alone; below {config.STATS_ALPHA} it is usually called significant.",
    "corrected p": "The p-value made stricter because many pairs are compared at once; use this one to decide.",
    "effect size": "The name of the measure that says how big the difference or link is; a p-value does not tell that.",
    "value": "How big the effect is: 0 means none, and further from 0 means stronger.",
    "size": "The effect in words, by common rules of thumb (Cohen).",
    "A minus B": "The average of group A minus the average of group B; below 0 means that B is higher.",
}
CORRELATION = "From -1 to +1: +1 means they rise together, -1 means one rises while the other falls, 0 means no link."


def _colors() -> dict:
    """The chart colours have a light and a dark step (validated palette of the dataviz guide)."""
    if is_dark():
        return {"main": "#338ced", "bar": "#1b64be", "ink": "#ededef", "second": "#e76624", "low": "#eb6263",
                "mid": "#2a2a2f", "high": "#338ced", "empty": "#0a0a0b"}
    return {"main": "#257de0", "bar": "#257de0", "ink": "#18181b", "second": "#f47230", "low": "#ec4647",
            "mid": "#efefef", "high": "#257de0", "empty": "#ffffff"}


def _table(df: pd.DataFrame, terms: dict | None = None) -> None:
    """A result table whose headers explain themselves. 'terms': other explanations for this table only."""
    out = df.rename(columns={"sd": "std dev"})
    if "ci_low" in out:                                  # two numbers that belong together: one column
        both = [f"{stat.short(a)} to {stat.short(b)}" if pd.notna(a) and pd.notna(b) else ""
                for a, b in zip(out["ci_low"], out["ci_high"])]
        out.insert(out.columns.get_loc("ci_low"), f"{LEVEL} CI", both)
        out = out.drop(columns=["ci_low", "ci_high"])
    config_of = {}
    for c in out.columns:
        info = {"label": f"{c} {HELP_MARK}", "help": {**TERMS, **(terms or {})}.get(c)}
        if c in ("p-value", "corrected p"):
            out[c] = out[c].map(lambda p: "" if pd.isna(p) else "< 0.001" if p < 0.001 else f"{p:.3f}")
        elif c in ("percent", "cumulative %", "its share %"):
            out[c] = out[c].round(1)
        elif out[c].dtype.kind == "f":
            out[c] = out[c].map(stat.rounded)
        config_of[c] = (st.column_config.NumberColumn(format="localized", **info) if out[c].dtype.kind in "iuf"
                        else st.column_config.Column(**info))
    st.dataframe(out, width="stretch", hide_index=True, column_config=config_of)


def _digits(values: pd.Series) -> str:
    """Number format of a tooltip: 2 decimals, or 4 significant digits when everything is small."""
    return ",.2~f" if values.abs().max() >= 1 else ",.4~r"


def _chart(data: pd.DataFrame, spec: dict, height: int = 280) -> None:
    st.vega_lite_chart(data, {"height": height, "config": {"axisQuantitative": {"tickCount": 8}},
                              "padding": {"left": 12, "top": 14, "right": 24, "bottom": 10}, **spec}, width="stretch")


def _bars(freq: pd.DataFrame, title: str) -> None:
    _chart(freq, {"mark": {"type": "bar", "size": 22, "cornerRadiusEnd": 4, "color": _colors()["main"]}, "encoding": {
        "y": {"field": "value", "type": "nominal", "sort": None, "title": title, "axis": {"labelLimit": 220}},
        "x": {"field": "count", "type": "quantitative", "title": "rows", "axis": {"tickMinStep": 1}},
        "tooltip": [{"field": "value"}, {"field": "count"}, {"field": "percent", "format": ".1f"}]}},
        height=60 + 32 * len(freq))


def _boxes(groups: pd.DataFrame, title: str, group_title: str | None) -> None:
    """Box plots drawn from the summary, so no rows are sent to the browser."""
    st.markdown("**How spread out are the values?**", help="The box holds the middle half of the values and the line "
                "inside it is the median. The thin line shows the usual range; values outside it are the outliers. "
                "A long box means that the values differ a lot from each other.")
    color = _colors()
    y = {"field": "group", "type": "nominal", "sort": None, "title": group_title, "axis": {"labelLimit": 220}}
    tip = [{"field": f, "type": "nominal" if f == "group" else "quantitative",
            "format": "" if f == "group" else _digits(groups["max"])}
           for f in ("group", "n", "min", "q1", "median", "mean", "q3", "max", "outliers")]
    x = {"type": "quantitative", "title": title, "scale": {"zero": False}}
    _chart(groups, {"encoding": {"y": y, "tooltip": tip}, "layer": [
        {"mark": {"type": "rule", "color": color["main"]},
         "encoding": {"x": {**x, "field": "whisker_low"}, "x2": {"field": "whisker_high"}}},
        {"mark": {"type": "bar", "size": 20, "color": color["main"], "opacity": .45},
         "encoding": {"x": {**x, "field": "q1"}, "x2": {"field": "q3"}}},
        {"mark": {"type": "tick", "size": 20, "thickness": 3, "color": color["main"]},
         "encoding": {"x": {**x, "field": "median"}}}]}, height=60 + 40 * len(groups))


def _means(groups: pd.DataFrame, title: str, group_title: str) -> None:
    """Bars of the averages, highest first, with the number written after the bar."""
    st.markdown(f"**Average {plain(title)} in each {plain(group_title)}**", help="A longer bar is a higher average, and "
                "the number of rows is in brackets. The thin line shows how precise the average is: if you asked other "
                "people from the same group, the average would probably fall inside it. When the lines of two groups "
                "overlap a lot, the difference between them may be chance.")
    shown = groups.sort_values("mean", ascending=False).assign(
        label=lambda g: [f"{k} ({n:,})" for k, n in zip(g["group"], g["n"])], text=lambda g: g["mean"].map(stat.short),
        end=lambda g: g[["mean", "ci_high"]].max(axis=1).clip(lower=0))
    color = _colors()
    low, high = min(0, shown[["mean", "ci_low"]].min().min()), shown["end"].max()
    x = {"type": "quantitative", "title": f"average {title}",
         "scale": {"domain": [low, high + 0.12 * (high - low or 1)]}}           # room for the number after the bar
    _chart(shown, {"encoding": {
        "y": {"field": "label", "type": "nominal", "sort": None, "title": None, "axis": {"labelLimit": 220}},
        "tooltip": [{"field": "group", "title": group_title}, {"field": "n", "title": "rows"},
                    *({"field": f, "title": t, "type": "quantitative", "format": _digits(groups["max"])} for f, t in
                      (("mean", "average"), ("ci_low", "probably from"), ("ci_high", "to"), ("median", "median")))]},
        "layer": [
            {"mark": {"type": "bar", "size": 22, "cornerRadiusEnd": 4, "color": color["bar"]},
             "encoding": {"x": {**x, "field": "mean"}}},
            {"mark": {"type": "rule", "strokeWidth": 2, "color": color["ink"]},
             "encoding": {"x": {**x, "field": "ci_low"}, "x2": {"field": "ci_high"}}},
            {"mark": {"type": "text", "align": "left", "dx": 8, "fontWeight": "bold", "color": color["ink"]},
             "encoding": {"x": {**x, "field": "end"}, "text": {"field": "text"}}}]}, height=60 + 36 * len(groups))
    top, bottom = shown.iloc[0], shown.iloc[-1]
    if len(shown) > 1 and top["mean"] > bottom["mean"]:
        st.caption(f"Highest average: {plain(top['group'])} ({top['text']}). Lowest: {plain(bottom['group'])} "
                   f"({bottom['text']}). Whether this is more than chance is in the blue box above.")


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
                          "value": _colors()["ink"]}}}]},
        height=110 + 36 * len(order["y"]))


def _long(matrix: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame([{"row": str(r), "col": str(c), "value": matrix.loc[r, c]}
                         for r in matrix.index for c in matrix.columns if pd.notna(matrix.loc[r, c])])


def _meaning(answers: list[tuple[str, str]]) -> None:
    if answers:
        with st.expander("What does this mean?", icon=":material/lightbulb:"):
            for question, answer in answers:
                st.markdown(f"**{question}**  \n{plain(answer)}")


def _result(r: dict, answers: list[tuple[str, str]], terms: dict | None = None) -> None:
    """Headline sentence, tests and notes: the same place for every kind of comparison."""
    st.info(plain(r["headline"]))
    for note in r["notes"]:
        st.warning(plain(note))
    _meaning(answers)
    if not r["tests"].empty:
        _table(r["tests"], terms)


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
        _table(stat.describe_table(df, numbers))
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
        cards[0].metric("Mean", stat.short(d["mean"]), help=TERMS["mean"])
        cards[1].metric("Median", stat.short(d["median"]), help=TERMS["median"])
        cards[2].metric("Standard deviation", stat.short(d["sd"]), help=TERMS["std dev"])
        cards[3].metric("Values", f"{d['n']:,}", help=f"{TERMS['n']} {plural(d['missing'], 'blank cell')} left out.")
        if not pd.isna(d["ci_low"]):
            st.markdown(f"{LEVEL} confidence interval of the mean: **{stat.short(d['ci_low'])} to "
                        f"{stat.short(d['ci_high'])}**", help=f"{TERMS[f'{LEVEL} CI']} It says something about people or "
                        "cases outside this table only if these rows are a random sample of them.")
        shape = stat.shape_text(d)
        if shape:
            st.markdown(shape)
        _meaning(explain.explain_number(d, col, stat.is_rating(s)))
    rating = col in numbers and stat.is_rating(s)
    if col in categories or rating:
        freq = stat.frequencies(s)
        _bars(freq, col)
        _table(freq, {"value": "The answer or category as it is written in the data."})
        if rating:
            st.caption("Whole numbers with few different values are read as a rating: the steps have an order, but the "
                       "distance between them may differ. The median and the shares are safer than the mean.")
        return
    color = _colors()
    bins = stat.histogram(s)
    varies = d["n"] >= 3 and d["min"] != d["max"]
    st.markdown("**How often does each value occur?**", help="Each bar counts the rows whose value falls in that range; "
                "tall bars are the common values." + (" The orange line is the shape the bars would have if the column "
                "were normally distributed (the bell curve)." if varies else ""))
    layers = [{"mark": {"type": "bar", "color": color["main"], "binSpacing": 2}, "encoding": {
        "x": {"field": "from", "type": "quantitative", "bin": {"binned": True}, "title": col, "scale": {"zero": False}},
        "x2": {"field": "to"}, "y": {"field": "count", "type": "quantitative", "title": "rows", "axis": {"tickMinStep": 1}},
        "tooltip": [{"field": f, "type": "quantitative", "format": _digits(s) if f != "count" else ","}
                    for f in ("from", "to", "count")]}}]
    if varies:
        layers.append({"data": {"values": stat.normal_curve(s, bins).to_dict("records")},
                       "mark": {"type": "line", "strokeWidth": 2, "color": color["second"]},
                       "encoding": {"x": {"field": "x", "type": "quantitative"},
                                    "y": {"field": "expected", "type": "quantitative"}}})
    _chart(bins, {"layer": layers})
    if varies:
        st.caption("Blue bars: your data. Orange line: the bell curve of a normal distribution, for comparison.")
    _boxes(pd.DataFrame([{"group": "all rows", **d}]), col, None)
    if not varies:
        return
    with st.expander("For statisticians: normality check (Q-Q plot, Shapiro-Wilk)"):
        _normality(s, col, color)


def _normality(s: pd.Series, col: str, color: dict) -> None:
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
    st.caption(f"The closer the dots are to the dashed line, the closer the column is to a normal distribution.{shapiro}")


def _two_columns(df: pd.DataFrame, table: str, numbers: list[str], categories: list[str], rules: dict) -> None:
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
        _result(r, explain.explain_correlation(r, a, b), {"value": CORRELATION})
        if r["points"].empty:
            return
        st.markdown(f"**Each dot is a row: {plain(a)} against {plain(b)}**", help="Dots that climb from left to right mean "
                    "that both go up together; dots that fall mean that one goes down when the other goes up; a cloud "
                    "without direction means no link. A bigger dot is several rows at the same point.")
        color, x = _colors(), {"type": "quantitative", "scale": {"zero": False}}
        ends = [{"x": v, "y": r["line"]["intercept"] + r["line"]["slope"] * v}
                for v in (float(r["points"]["x"].min()), float(r["points"]["x"].max()))]
        _chart(None, {"encoding": {"x": {**x, "field": "x", "title": a}, "y": {**x, "field": "y", "title": b}}, "layer": [
            {"data": {"values": r["points"].to_dict("records")},
             "mark": {"type": "point", "filled": True, "opacity": .6, "color": color["main"]},
             "encoding": {"size": {"field": "rows", "type": "quantitative", "legend": None, "scale": {"range": [50, 500]}},
                          "tooltip": [{"field": "x", "title": a}, {"field": "y", "title": b}, {"field": "rows"}]}},
            {"data": {"values": ends}, "mark": {"type": "line", "strokeWidth": 2, "color": color["second"]}}]}, height=380)
        st.caption(f"{plural(r['n'], 'row')} with both values. Orange: the "
                   f"best straight line, {plain(b)} = {stat.short(r['line']['intercept'])} {'-' if r['line']['slope'] < 0 else '+'} "
                   f"{stat.short(abs(r['line']['slope']))} × {plain(a)}; it explains "
                   f"{100 * r['line']['r2']:.0f}% of the variation (R²)."
                   + (f" The chart shows a random {config.STATS_MAX_POINTS:,} of the points; the tests use all rows."
                      if r["sampled"] else ""))
    elif a in categories and b in categories:
        r = stat.cross_table(df, a, b)
        _result(r, explain.explain_cross(r, a, b))
        if r["counts"].empty:
            return
        ramp = [_colors()["mid"], "#1757ac"]
        st.markdown(f"**Of each {plain(a)}, what share has each {plain(b)}? (row %)**",
                    help="Read it row by row: each row adds up to 100%. If the rows look alike, the two columns are "
                         "probably not related; if the dark cells move from row to row, they are.")
        _heatmap(_long(r["percent"]), b, a, {"scale": {"domain": [0, 100], "range": ramp}}, ".0f", "datum.value > 45")
        st.markdown("**Number of rows**")
        st.dataframe(r["counts"], width="stretch")
    else:
        number, category = (a, b) if a in numbers else (b, a)
        r = stat.compare_groups(df, number, category)
        _result(r, explain.explain_groups(r, number, category))
        if r["groups"].empty:
            return
        _means(r["groups"], number, category)
        if not stat.is_rating(df[number]):
            _boxes(r["groups"], number, category)
        st.markdown("**The groups in numbers**")
        _table(r["groups"].drop(columns=["whisker_low", "whisker_high", "kurtosis"]))
        if not r["pairs"].empty:
            st.markdown("**Which groups differ from each other?**")
            _table(r["pairs"])
            st.caption("Differences of the means (Welch's t-test). The p-values are already corrected for comparing "
                       "many pairs (Holm).")
    st.caption("The tests assume that each row is a separate case (one person, one order). A link between two columns "
               "does not show that one causes the other.")


def _correlations(df: pd.DataFrame, table: str, numbers: list[str], categories: list[str], left_out: dict) -> None:
    others = []
    if categories:
        others.append(f"{', '.join(map(plain, categories))} (categories: use **{TWO}** for these)")
    others += [f"{plain(c)} ({why})" for c, why in left_out.items()]
    if others:
        st.caption(f"A correlation needs numbers, so {plural(len(numbers), 'column')} of this table can be used. "
                   f"Not in the list: {'; '.join(others)}.")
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
    st.info(plain(stat.strongest_text(pairs)))
    differ = stat.measures_differ(df, matrix, method.lower())
    if differ:
        st.warning(plain(differ))
    # the ranks of Spearman already keep one extreme row from deciding the result
    top = stat.correlate(df, *pairs.loc[0, ["column A", "column B"]])["one_row"] if method == "Pearson" else None
    _meaning(explain.explain_pairs(pairs, top, bool(differ)))
    st.markdown("**How strongly do the columns move together?**", help=f"{CORRELATION} Stronger colours are stronger "
                "links. A column always has 1 with itself, so ignore the diagonal.")
    c = _colors()
    _heatmap(_long(matrix), None, None, {"scale": {"domain": [-1, 0, 1], "range": [c["low"], c["mid"], c["high"]]}},
             ".2f", "abs(datum.value) > 0.6")
    st.markdown("**Every pair, strongest first**")
    _table(pairs, {"value": CORRELATION})
    st.caption("With many pairs, some look significant by chance alone. 'corrected p' allows for that "
               "(Benjamini-Hochberg): use it rather than the p-value.")


def render(db: DatabaseManager) -> None:
    page_title("Statistics")
    follow_theme()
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
        _correlations(df, table, numbers, categories, left_out)
