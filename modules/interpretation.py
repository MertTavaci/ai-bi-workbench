"""'What does this mean?': a statistics result in everyday words, from fixed rules. No AI, no Streamlit.

Every function returns [(question, answer), ...], or [] when there was no result. The answers say what was found, how
far to trust it, what it does not show and what to check next. They only use numbers from modules/statistics.py (R4).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import config
from modules.statistics import R_STEPS, r_text, short, size_word

MEANING, TRUST, LIMITS, NEXT = ("In plain words", "How sure can I be?", "What it does not say", "What to check next")

SIZE = {
    "negligible": "The effect is so small that it hardly matters in practice.",
    "small": "The effect is small: it shows over many rows, but says little about a single one.",
    "medium": "The effect is medium: worth attention, with many exceptions.",
    "large": "The effect is large: it should be easy to see in the chart.",
}


def _chance(p: float) -> str:
    """The p-value as a frequency. It is about the data if nothing were going on, not the chance of being wrong."""
    if p < 0.001:
        often = "in fewer than 1 of 1,000 samples"
    elif p < 0.01:
        often = f"in about {1000 * p:.0f} of 1,000 samples"
    else:
        # 0.049 and 0.051 are on different sides of the limit, so they must not both read "5"
        often = f"in about {100 * p:{'.3g' if round(100 * p) == 5 else '.0f'}} of 100 samples"
    return f"If there were nothing going on, chance alone would give a result at least this strong {often}."


def _trust(r: dict) -> str:
    text = _chance(r["lead"]["p"])
    if r["lead"]["p"] >= config.STATS_ALPHA:
        text += " That is too often to rule chance out."
    if r["notes"]:
        text += " Read the warning above first: it makes this result less certain."
    return text


NO_PROOF = "It is not proof that there is nothing: with few rows, a real difference or link can stay hidden."


def explain_groups(r: dict, number: str, category: str) -> list[tuple[str, str]]:
    if "lead" not in r:
        return []
    groups = r["groups"][r["groups"]["n"] >= config.STATS_MIN_GROUP]
    means = groups.set_index("group")["mean"]
    order = r["lead"].get("mean_ranks", means)
    top, bottom = order.idxmax(), order.idxmin()
    high, low = means[top], means[bottom]
    if np.isclose(order[top], order[bottom]):
        averages = f"{number} is about the same in every group."
    elif order is means:
        averages = f"The average {number} is highest for {top} ({short(high)}) and lowest for {bottom} ({short(low)})."
    else:
        averages = f"The values of {number} tend to be highest for {top} and lowest for {bottom}."
        if high < low:
            averages += (f" The averages point the other way ({short(high)} and {short(low)}), so compare the share of "
                         "each answer too.")
    found = r["lead"]["p"] < config.STATS_ALPHA
    many, outliers = len(groups) > 2, int(groups["outliers"].sum())
    limits = (f"It does not say that {category} is the reason. The groups may also differ in other ways." if found
              else NO_PROOF)
    if found and many:
        limits += " Nor does it say that every group differs from every other."
    steps = []
    if outliers:
        steps.append(f"Look at the unusual values ({outliers} in the groups): are they real or typing errors?")
    if found:
        if many:
            steps.append("See in the table of pairs which groups differ.")
        steps.append(f"Ask what else is different between the {category} groups.")
    else:
        steps.append(f"See how many rows each group has; the smallest has {int(groups['n'].min())}.")
    return [(MEANING, f"{averages} {SIZE.get(r['lead']['size'], '')}".strip() if found
             else f"{averages} This data does not show a clear difference."),
            (TRUST, _trust(r)), (LIMITS, limits), (NEXT, " ".join(steps))]


def explain_correlation(r: dict, a: str, b: str) -> list[tuple[str, str]]:
    if "lead" not in r:
        return []
    found, one = r["lead"]["p"] < config.STATS_ALPHA, r["one_row"]
    if found:
        way = "higher" if r["lead"]["value"] > 0 else "lower"
        meaning = f"Rows with a higher {a} tend to have a {way} {b}. {SIZE[r['lead']['size']]}"
    else:
        meaning = f"This data does not show a clear link between {a} and {b}."
    trust, steps = _trust(r), []
    if one:
        trust += (f" One row has a big say: without the row where {a} is {short(one['x'])} and {b} is {short(one['y'])}, "
                  f"Pearson r goes from {r_text(one['r'])} to {r_text(one['without'])}.")
        steps.append("Check that row: is it real or a typing error?")
    elif r["notes"]:
        steps.append("Look at the chart: do the dots follow a curve, or do a few of them stand far apart?")
    steps.append("Think of a third thing that could move both columns, such as time or size." if found
                 else "Look at the chart: a curve that goes up and then down can hide from these measures.")
    return [(MEANING, meaning), (TRUST, trust),
            (LIMITS, f"It does not say that {a} causes {b}. It could be the other way round, or something else could "
                             "drive both." if found else NO_PROOF),
            (NEXT, " ".join(steps))]


def explain_cross(r: dict, a: str, b: str) -> list[tuple[str, str]]:
    if "lead" not in r:
        return []
    found = r["lead"]["p"] < config.STATS_ALPHA
    percent = r["percent"][r["counts"].sum(axis=1) >= config.STATS_SMALL_GROUP]       # 1 of 2 rows is not a "50%"
    example = ""
    if len(percent) > 1:
        col = (percent.max() - percent.min()).idxmax()
        high, low = percent[col].idxmax(), percent[col].idxmin()
        example = (f" The widest gap: {b} is {col} in {percent.loc[high, col]:.0f}% of the {high} rows and "
                   f"{percent.loc[low, col]:.0f}% of the {low} rows.")
    if found:
        meaning = f"The mix of {b} is not the same for every {a}.{example} {SIZE[r['lead']['size']]}"
    else:
        meaning = f"This data does not show a clear link between {a} and {b}."
    return [(MEANING, meaning), (TRUST, _trust(r)),
            (LIMITS, f"It does not say that {a} causes {b}, or which combinations make the difference." if found
             else NO_PROOF),
            (NEXT, "Compare the rows of the percentage table, and see in the table of counts how many rows are behind "
                   "each percentage.")]


def explain_number(d: dict, column: str, rating: bool) -> list[tuple[str, str]]:
    if d["n"] < 2:
        return []
    meaning = (f"At least half of the {column} values are {short(d['median'])} or less. The middle half lies between "
               f"{short(d['q1'])} and {short(d['q3'])}.")
    trust = f"The average is based on {d['n']:,} values."
    if not pd.isna(d["ci_low"]) and d["min"] != d["max"]:
        trust += (f" If the rows are a random sample, the true average is probably between {short(d['ci_low'])} "
                  f"and {short(d['ci_high'])}.")
    share = 100 * d["missing"] / (d["n"] + d["missing"])
    if d["missing"]:
        trust += (f" {'Less than 1' if share < 1 else f'{share:.0f}'}% of the cells are blank; if those rows are "
                  "different from the rest, the average is off.")
    steps = []
    if d["outliers"]:
        steps.append(f"Look at the unusual values ({d['outliers']}): are they real or typing errors?")
    if rating:
        steps.append("Report the share of each answer, not only the average.")
    steps.append(f"Compare {column} between groups under Two columns, if the table has groups.")
    return [(MEANING, meaning), (TRUST, trust),
            (LIMITS, "It does not say why the values are high or low, or whether they are good. For that you need "
                     "something to compare with: a target, last year, another group."),
            (NEXT, " ".join(steps))]


def explain_pairs(pairs: pd.DataFrame, one_row: dict | None, warned: bool = False) -> list[tuple[str, str]]:
    """The correlation matrix. one_row: what correlate() says about the strongest pair (Pearson only)."""
    if pairs.empty:
        return []
    clear = pairs[pairs["corrected p"] < config.STATS_ALPHA]
    total, top = len(pairs), pairs.iloc[0]
    meaning = (f"{len(clear)} of the {total} pairs {'shows' if len(clear) == 1 else 'show'} a clear link." if total > 1 and len(clear)
               else "This data does not show a clear link between any of these columns." if clear.empty else "The two columns show a clear link.")
    for rows, way in ((clear[clear["value"] > 0], "go up together"), (clear[clear["value"] < 0], "go in opposite directions")):
        if len(rows):
            r = rows.iloc[0]
            meaning += (f" {r['column A']} and {r['column B']} {way}{' most clearly' if len(rows) > 1 else ''} "
                        f"({r_text(r['value'])}, {size_word(r['value'], R_STEPS)}).")
    trust = (f"The more pairs you compare, the more of them look linked by chance: of {total} pairs with no real link, about "
             f"{short(round(total * config.STATS_ALPHA, 1))} would have a p-value below {config.STATS_ALPHA}. The count above "
             "uses the corrected p-values, which allow for that." if total > 1 else _chance(top["p-value"]))
    if warned:
        trust += " Read the warning above first: the two measures do not agree."
    steps = []
    if one_row:
        trust += (f" One row has a big say in the strongest pair: without it, {top['column A']} and {top['column B']} go "
                  f"from {r_text(one_row['r'])} to {r_text(one_row['without'])}.")
        steps.append("Check that row: is it real or a typing error?")
    steps.append(f"Open {top['column A']} and {top['column B']} under Two columns and look at the chart: one number can hide "
                 "a curve or a few extreme rows.")
    return [(MEANING, meaning), (TRUST, trust),
            (LIMITS, NO_PROOF if clear.empty else "It does not say that one column causes the other. Two columns can also "
             "move together because they measure almost the same thing."),
            (NEXT, " ".join(steps))]
