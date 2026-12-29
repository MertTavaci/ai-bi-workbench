"""Descriptive statistics, group comparisons and associations. Pure pandas + scipy: no Streamlit, no DuckDB.

Every number is computed from the rows passed in; nothing is estimated or filled in (R4). When a test cannot be
calculated its p-value is NaN and a note says why.
"""
from __future__ import annotations

import itertools
import math
import warnings
from functools import lru_cache

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype
from scipy import stats

import config
from modules.data_modeling import name_ends_like_id
from modules.data_profiling import IQR_MULTIPLIER, numeric_columns
from modules.dax_generator import is_iso_date_column
from modules.validation import validate

NAN = float("nan")


# ---------- which columns can be analysed ----------
def _numbers(s: pd.Series) -> pd.Series:
    """The filled-in values as floats; blanks and infinities are left out."""
    out = pd.Series(s.to_numpy(dtype="float64", na_value=np.nan), index=s.index)
    return out[np.isfinite(out)]


def is_rating(s: pd.Series) -> bool:
    """Whole numbers with few distinct values, like 1-5 or 0-10: ordered steps rather than a measurement."""
    x = _numbers(s)
    return len(x) > 0 and x.nunique() <= config.STATS_RATING_MAX_VALUES and bool((x == x.round()).all())


def split_columns(df: pd.DataFrame, rules: dict | None = None) -> tuple[list[str], list[str], dict[str, str]]:
    """(number columns, category columns, {left-out column: why}). An ID is a name, not a quantity, so its average
    means nothing; a saved range rule says that the column really is a quantity."""
    numbers, categories, left_out = [], [], {}
    ranged = {c for c, r in (rules or {}).items() if r["type"] == "range"}
    numeric = set(numeric_columns(df))
    for c in df.columns:
        s = df[c]
        distinct = s.nunique()
        if distinct == 0:
            left_out[c] = "all blank"
        elif name_ends_like_id(c) and c not in ranged:
            left_out[c] = "looks like an ID"
        elif c in numeric and _numbers(s).empty:
            left_out[c] = "no usable numbers"
        elif c in numeric:
            numbers.append(c)
        elif not is_bool_dtype(s) and (is_datetime64_any_dtype(s) or is_iso_date_column(s)):
            left_out[c] = "dates"
        elif distinct == 1:
            left_out[c] = "the same value in every row"
        elif distinct > config.STATS_MAX_CATEGORIES:
            left_out[c] = f"more than {config.STATS_MAX_CATEGORIES} different values"
        else:
            categories.append(c)
    return numbers, categories, left_out


def without_violations(df: pd.DataFrame, rules: dict) -> tuple[pd.DataFrame, int]:
    """A copy in which cells that break a rule are blank, and how many cells that is. For the analysis only."""
    rules = {c: r for c, r in rules.items() if c in df.columns}
    report = validate(df, rules)
    out = df.copy()
    for col, part in report.groupby("column"):
        bad = np.zeros(len(df), dtype=bool)
        bad[part["excel_row"].astype(int).to_numpy() - 2] = True
        out[col] = out[col].mask(bad)
    return out, len(report)


# ---------- one column ----------
def mean_interval(x: pd.Series) -> tuple[float, float]:
    """Confidence interval of the mean (t distribution)."""
    n = len(x)
    if n < 2:
        return NAN, NAN
    half = stats.t.ppf(1 - config.STATS_ALPHA / 2, n - 1) * x.std() / n ** 0.5
    return x.mean() - half, x.mean() + half


def describe(s: pd.Series) -> dict:
    x = _numbers(s)
    if x.empty:
        return {"n": 0, "missing": len(s)}
    low, high = mean_interval(x)
    q1, median, q3 = x.quantile([.25, .5, .75])
    fence_low, fence_high = q1 - IQR_MULTIPLIER * (q3 - q1), q3 + IQR_MULTIPLIER * (q3 - q1)
    inside = x[(x >= fence_low) & (x <= fence_high)]
    varies = x.nunique() > 1                 # a rounding remainder must not give a constant column a shape
    return {"n": len(x), "missing": len(s) - len(x), "mean": x.mean(), "ci_low": low, "ci_high": high,
            "sd": x.std(), "min": x.min(), "q1": q1, "median": median, "q3": q3, "max": x.max(),
            "skewness": x.skew() if varies else NAN, "kurtosis": x.kurt() if varies else NAN,
            "outliers": len(x) - len(inside), "whisker_low": inside.min(), "whisker_high": inside.max()}


def describe_table(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    rows = [{"column": c, **describe(df[c])} for c in columns]
    return pd.DataFrame(rows).drop(columns=["whisker_low", "whisker_high"], errors="ignore")


def category_table(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    rows = []
    for c in columns:
        counts = df[c].value_counts()
        rows.append({"column": c, "n": int(counts.sum()), "missing": int(df[c].isna().sum()), "categories": len(counts),
                     "most common": str(counts.index[0]), "its share %": 100 * counts.iloc[0] / counts.sum()})
    return pd.DataFrame(rows)


def frequencies(s: pd.Series) -> pd.DataFrame:
    """Count and share of each value; blanks are not part of the shares. Numbers in order, text most common first."""
    if is_bool_dtype(s) or s.dtype.kind not in "iuf":
        counts = s.astype("object").where(s.notna()).dropna().map(str).value_counts()
    else:
        counts = _numbers(s).value_counts().sort_index()
        counts.index = [f"{v:.15g}" for v in counts.index]
    share = 100 * counts / counts.sum()
    return pd.DataFrame({"value": counts.index, "count": counts.to_numpy(), "percent": share.to_numpy(),
                         "cumulative %": share.cumsum().to_numpy()})


def histogram(s: pd.Series) -> pd.DataFrame:
    """Freedman-Diaconis bins: their width follows the middle half of the data, so one outlier does not squeeze
    everything into a single bar. Whole numbers get bins of a whole width, centred on the numbers."""
    x = _numbers(s)
    low, high = x.min(), x.max()
    width = 2 * (x.quantile(.75) - x.quantile(.25)) / len(x) ** (1 / 3) or (high - low) / 10 or 1
    width = max(width, (high - low) / config.STATS_MAX_BINS)             # a far outlier would ask for millions
    if (x == x.round()).all():
        width, low = math.ceil(width), low - 0.5
    edges = low + width * np.arange(max(1, math.ceil((high - low) / width)) + 1)
    edges[-1] = max(edges[-1], high)                                     # rounding must not lose the largest value
    counts, edges = np.histogram(x, bins=edges)
    return pd.DataFrame({"from": edges[:-1], "to": edges[1:], "count": counts})


def normal_curve(s: pd.Series, bins: pd.DataFrame) -> pd.DataFrame:
    """Rows per bin if the column were normal, with the same mean and standard deviation."""
    x = _numbers(s)
    at = np.linspace(bins["from"].iloc[0], bins["to"].iloc[-1], 200)
    width = bins["to"].iloc[0] - bins["from"].iloc[0]
    return pd.DataFrame({"x": at, "expected": len(x) * width * stats.norm.pdf(at, x.mean(), x.std())})


def shape_text(d: dict) -> str:
    """The skewness of describe() as a sentence."""
    if pd.isna(d["skewness"]):
        return ""
    if abs(d["skewness"]) < config.STATS_SKEW_LIMIT:
        return "The values are spread about evenly on both sides of the average."
    side, pull = ("high", "above") if d["skewness"] > 0 else ("low", "below")
    return (f"Most values are close together, with a longer tail of {side} values. The tail pulls the mean {pull} the "
            "typical value, so the median describes it better.")


def normality(s: pd.Series) -> dict:
    """Shapiro-Wilk p-value (NaN outside its size limits) and the points of a normal Q-Q plot."""
    x = _numbers(s)
    p = NAN
    if 3 <= len(x) <= config.STATS_SHAPIRO_MAX_ROWS and x.nunique() > 1:
        p = float(stats.shapiro(x).pvalue)
    n = min(len(x), config.STATS_QQ_POINTS)              # big columns: evenly spaced quantiles instead of every row
    position = (np.arange(1, n + 1) - 0.5) / n
    return {"p": p, "qq": pd.DataFrame({"expected": x.mean() + x.std() * stats.norm.ppf(position),
                                        "actual": np.sort(x) if n == len(x) else x.quantile(position).to_numpy()})}


# ---------- wording ----------
def rounded(value: float) -> float:
    """Digits worth reading: 4 significant ones, but whole digits are never rounded away (136,743 stays)."""
    if pd.isna(value) or value == 0:
        return value
    return round(float(value), max(2 if abs(value) < 1e5 else 0, 3 - math.floor(math.log10(abs(value)))))


def short(value: float) -> str:
    return "–" if pd.isna(value) else f"{rounded(value):,.12g}"


def r_text(r: float) -> str:
    """A correlation with two digits, without the minus of '-0.00'."""
    return f"{r:.2f}".replace("-0.00", "0.00")


def p_text(p: float) -> str:
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def size_word(value: float, steps: tuple[float, float, float]) -> str:
    """Cohen's rules of thumb, not laws."""
    small, medium, large = steps
    value = abs(value)
    return "negligible" if value < small else "small" if value < medium else "medium" if value < large else "large"


G_STEPS, R_STEPS, ETA_STEPS = (.2, .5, .8), (.1, .3, .5), (.01, .06, .14)


def _disagree(a: float, b: float) -> bool:
    return not (np.isnan(a) or np.isnan(b)) and (a < config.STATS_ALPHA) != (b < config.STATS_ALPHA)


# ---------- number by category ----------
def _rank_test(a: np.ndarray, b: np.ndarray):
    """Mann-Whitney U. The normal approximation gives p-values that are too small for tiny groups with ties, and
    scipy's exact method takes minutes when a tiny group meets a big one."""
    splits = math.comb(len(a) + len(b), len(a)) if len(a) + len(b) <= 30 else math.inf
    if splits <= config.STATS_EXACT_SPLITS:
        return stats.mannwhitneyu(a, b, method=stats.PermutationMethod(n_resamples=config.STATS_EXACT_SPLITS))
    return stats.mannwhitneyu(a, b, method="asymptotic")


def _welch(a: np.ndarray, b: np.ndarray):
    """Welch's t-test, or None when neither group varies: the test would divide by zero (or by rounding noise)."""
    return None if np.ptp(a) == 0 and np.ptp(b) == 0 else stats.ttest_ind(a, b, equal_var=False)


def compare_groups(df: pd.DataFrame, number: str, category: str) -> dict:
    """Welch tests for the means (equal variances are not assumed) and rank tests next to them.
    {'groups', 'tests', 'pairs' (3+ groups), 'headline', 'notes'}"""
    values = _numbers(df[number])
    labels = df[category].reindex(values.index)
    data = {str(k): x for k, x in values.groupby(labels, observed=True)}         # blank categories are left out
    groups = pd.DataFrame([{"group": k, **describe(x)} for k, x in data.items()]).drop(columns="missing", errors="ignore")
    notes = []
    small = [k for k, x in data.items() if len(x) < config.STATS_MIN_GROUP]
    if small:
        notes.append(f"Left out of the tests (fewer than {config.STATS_MIN_GROUP} values): {', '.join(small)}.")
    tested = {k: x.to_numpy() for k, x in data.items() if k not in small}
    result = {"groups": groups, "tests": pd.DataFrame(), "pairs": pd.DataFrame(), "headline": "", "notes": notes}
    if len(tested) < 2:
        result["headline"] = "Not enough groups to compare: at least two groups with enough values are needed."
        return result
    names, samples = list(tested), list(tested.values())
    everything = np.concatenate(samples)
    if np.ptp(everything) == 0:
        result["headline"] = "Every value is the same, so there is nothing to compare."
        return result
    flat = [k for k, x in tested.items() if np.ptp(x) == 0]
    n = len(everything)
    with warnings.catch_warnings(), np.errstate(all="ignore"):
        warnings.simplefilter("ignore")
        if len(samples) == 2:
            a, b = samples
            welch, rank = _welch(a, b), _rank_test(a, b)
            pooled = (((len(a) - 1) * a.var(ddof=1) + (len(b) - 1) * b.var(ddof=1)) / (n - 2)) ** 0.5
            effect = (a.mean() - b.mean()) / pooled * (1 - 3 / (4 * n - 9)) if welch else NAN
            rank_effect = 2 * rank.statistic / (len(a) * len(b)) - 1
            rows = [("Welch's t-test", "Do the averages differ?", welch.statistic if welch else NAN, welch.pvalue if welch else NAN, "Hedges' g", effect, G_STEPS),
                    ("Mann-Whitney U", "Does one group rank higher?", rank.statistic, rank.pvalue, "rank-biserial r", rank_effect, R_STEPS)]
            ci = welch.confidence_interval(1 - config.STATS_ALPHA) if welch else None
            difference = (f" {names[0]} minus {names[1]}: {short(a.mean() - b.mean())} "
                          f"({100 * (1 - config.STATS_ALPHA):.0f}% confidence interval {short(ci.low)} to {short(ci.high)})."
                          if ci else "")
        else:
            welch = stats.f_oneway(*samples, equal_var=False)
            rank = stats.kruskal(*samples)
            between = sum(len(x) * (x.mean() - everything.mean()) ** 2 for x in samples)
            eta = between / ((everything - everything.mean()) ** 2).sum()
            # epsilon squared = H / (n - 1), the share of the rank variation between the groups
            rows = [("Welch's ANOVA", "Do the averages differ?", welch.statistic, welch.pvalue, "eta squared", eta, ETA_STEPS),
                    ("Kruskal-Wallis", "Do some groups rank higher?", rank.statistic, rank.pvalue, "epsilon squared",
                     rank.statistic / (n - 1), ETA_STEPS)]
            difference = ""
            result["pairs"] = _pairs(names, samples)
    result["tests"] = pd.DataFrame([
        {"test": t, "question": what, "statistic": stat, "p-value": p, "effect size": e, "value": v,
         "size": "" if np.isnan(v) else size_word(v, steps)} for t, what, stat, p, e, v, steps in rows])
    if flat:
        notes.append(f"No variation inside: {', '.join(flat)}. The test of the means may not be possible.")
    if len(samples) > 2 and min(map(len, samples)) < config.STATS_SMALL_GROUP:
        notes.append(f"Some groups have fewer than {config.STATS_SMALL_GROUP} values, so the p-values are approximate.")
    p_mean, p_rank = float(rows[0][3]), float(rows[1][3])
    if _disagree(p_mean, p_rank):
        notes.append("The two tests disagree: one is below the limit and the other is not. Look at the groups and "
                     "the outliers before you conclude anything.")
    # steps of a rating are ordered but not surely equally far apart, so the rank test leads there
    lead = rows[1] if is_rating(df[number]) or np.isnan(p_mean) else rows[0]
    if lead[3] < config.STATS_ALPHA:
        verdict = f"{number} differs between the {category} groups more than chance alone easily explains"
    else:
        verdict = f"No clear difference in {number} between the {category} groups. Chance alone could explain it"
    result["lead"] = {"p": float(lead[3]), "size": "" if np.isnan(lead[5]) else size_word(lead[5], lead[6])}
    if lead is rows[1]:                          # what the rank test compares; the means can point the other way
        ranks = np.split(stats.rankdata(everything), np.cumsum([len(x) for x in samples])[:-1])
        result["lead"]["mean_ranks"] = pd.Series([x.mean() for x in ranks], index=names)
    size = "" if np.isnan(lead[5]) else f"; the effect is {size_word(lead[5], lead[6])}"
    result["headline"] = f"{verdict} ({lead[0]}, {p_text(lead[3])}{size}).{difference}"
    return result


def _pairs(names: list[str], samples: list[np.ndarray]) -> pd.DataFrame:
    """Welch's t-test for every pair of groups, p-values corrected for the number of pairs (Holm).
    Not Games-Howell: scipy needs about 0.6 s per pair for it, minutes with 20 groups."""
    rows = [{"group A": names[i], "group B": names[j], "A minus B": samples[i].mean() - samples[j].mean(),
             "corrected p": getattr(_welch(samples[i], samples[j]), "pvalue", NAN)}
            for i in range(len(names)) for j in range(i + 1, len(names))]
    pairs = pd.DataFrame(rows).sort_values("corrected p", kind="stable", ignore_index=True)
    known = int(pairs["corrected p"].notna().sum())              # NaN (no variation) sorts last and is not a test
    pairs["corrected p"] = (pairs["corrected p"] * (known - np.arange(len(pairs)))).cummax().clip(upper=1)
    return pairs


# ---------- number by number ----------
@lru_cache(maxsize=config.STATS_EXACT_ROWS)
def _orders(n: int) -> np.ndarray:
    return np.array(list(itertools.permutations(range(n))))


def _spearman_p(x: pd.Series, y: pd.Series, rho: float) -> float:
    """Exact for a few rows: the share of all orders of y that give a rho at least this strong. The usual
    approximation says p < 0.001 for 4 rows in perfect order, where 2 of the 24 orders do as well (0.083)."""
    n = len(x)
    if n > config.STATS_EXACT_ROWS:
        return _r_p(rho, n)
    a, b = stats.zscore(stats.rankdata(x)), stats.zscore(stats.rankdata(y))
    return float((np.abs(b[_orders(n)] @ a / n) >= abs(rho) - 1e-9).mean())


def _r_p(r: float, n: int) -> float:
    return float(2 * stats.t.sf(abs(r) * ((n - 2) / max(1 - r * r, 1e-300)) ** 0.5, n - 2))


def _one_row(x: pd.Series, y: pd.Series, r: float) -> dict | None:
    """The row whose removal changes Pearson's r most, if that is more than STATS_MAX_R_GAP."""
    n = len(x)
    dx, dy = (x - x.mean()).to_numpy(), (y - y.mean()).to_numpy()
    k = n / (n - 1)                                             # sums without row i = sums - k * its own part
    with np.errstate(all="ignore"):
        sx, sy = (dx ** 2).sum() - k * dx ** 2, (dy ** 2).sum() - k * dy ** 2
        without = ((dx * dy).sum() - k * dx * dy) / np.sqrt(sx * sy)
    # a column that is constant without the row has no r (only a rounding remainder)
    without[(sx <= 1e-9 * (dx ** 2).sum()) | (sy <= 1e-9 * (dy ** 2).sum())] = NAN
    if np.isnan(without).all():
        return None
    i = int(np.nanargmax(np.abs(without - r)))
    if abs(without[i] - r) <= config.STATS_MAX_R_GAP:
        return None
    return {"x": float(x.iloc[i]), "y": float(y.iloc[i]), "r": float(r), "without": float(without[i])}


def correlate(df: pd.DataFrame, a: str, b: str) -> dict:
    x, y = _numbers(df[a]), _numbers(df[b])
    both = x.index.intersection(y.index)
    x, y = x[both], y[both]
    result = {"n": len(x), "tests": pd.DataFrame(), "points": pd.DataFrame(), "line": None, "sampled": False,
              "headline": "", "notes": []}
    if len(x) < 4 or x.nunique() < 2 or y.nunique() < 2:
        result["headline"] = "Not possible: at least 4 rows with both values are needed, and both columns must vary."
        return result
    pearson, rho = stats.pearsonr(x, y), float(stats.spearmanr(x, y).statistic)
    rho_p = _spearman_p(x, y, rho)
    ci = pearson.confidence_interval(1 - config.STATS_ALPHA)
    rho_low = rho_high = NAN
    if abs(rho) < 1 - 1e-12:                                    # Fisher z interval, Bonett-Wright standard error
        half = stats.norm.ppf(1 - config.STATS_ALPHA / 2) * ((1 + rho ** 2 / 2) / (len(x) - 3)) ** 0.5
        rho_low, rho_high = np.tanh(np.arctanh(rho) - half), np.tanh(np.arctanh(rho) + half)
    line = stats.linregress(x, y)
    result["line"] = {"slope": line.slope, "intercept": line.intercept, "r2": line.rvalue ** 2}
    result["tests"] = pd.DataFrame([
        {"measure": "Pearson r", "question": "Do they follow a straight line?", "value": pearson.statistic, "ci_low": ci.low,
         "ci_high": ci.high, "p-value": pearson.pvalue},
        {"measure": "Spearman rho", "question": "Do they rise or fall together?", "value": rho, "ci_low": rho_low,
         "ci_high": rho_high, "p-value": rho_p}])
    points = pd.DataFrame({"x": x, "y": y}).value_counts().rename("rows").reset_index()
    if len(points) > config.STATS_MAX_POINTS:
        points = points.sample(config.STATS_MAX_POINTS, random_state=0)
        result["sampled"] = True
    result["points"] = points
    if _disagree(pearson.pvalue, rho_p) or abs(pearson.statistic - rho) > config.STATS_MAX_R_GAP:
        result["notes"].append("Pearson and Spearman are far apart: often an outlier or a curved relationship. "
                               "Look at the chart.")
    ranks = is_rating(df[a]) or is_rating(df[b])
    name, r, p = (("Spearman rho", rho, rho_p) if ranks
                  else ("Pearson r", pearson.statistic, pearson.pvalue))
    result["lead"] = {"p": float(p), "size": size_word(r, R_STEPS), "value": float(r)}
    result["one_row"] = _one_row(x, y, pearson.statistic)
    if p < config.STATS_ALPHA:
        result["headline"] = (f"When {a} goes up, {b} tends to go {'up' if r > 0 else 'down'}. The link is "
                              f"{size_word(r, R_STEPS)} ({name} = {r_text(r)}, {p_text(p)}).")
    else:
        result["headline"] = f"No clear link between {a} and {b} ({name} = {r_text(r)}, {p_text(p)})."
    return result


def correlation_pairs(df: pd.DataFrame, columns: list[str], method: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(matrix, every pair with n, p-value and the p-value corrected for testing many pairs)."""
    x = pd.DataFrame({c: _numbers(df[c]).reindex(df.index) for c in columns})
    varies = [c for c in columns if x[c].nunique() > 1]
    matrix = x[varies].corr(method=method, min_periods=4).reindex(index=columns, columns=columns)
    rows = []
    for i, a in enumerate(varies):
        for b in varies[i + 1:]:
            r, n = matrix.loc[a, b], int((x[a].notna() & x[b].notna()).sum())
            if np.isnan(r):
                continue
            both = x[[a, b]].dropna()
            p = _spearman_p(both[a], both[b], r) if method == "spearman" else _r_p(r, n)
            rows.append({"column A": a, "column B": b, "value": r, "n": n, "p-value": p})
    pairs = pd.DataFrame(rows, columns=["column A", "column B", "value", "n", "p-value"])
    if len(pairs):
        pairs["corrected p"] = stats.false_discovery_control(pairs["p-value"])         # Benjamini-Hochberg
        pairs = pairs.sort_values("value", key=abs, ascending=False, ignore_index=True)
    return matrix, pairs


def measures_differ(df: pd.DataFrame, matrix: pd.DataFrame, method: str) -> str:
    """A sentence about the pair on which Pearson and Spearman differ most, or '' when they roughly agree everywhere."""
    names = {"pearson": "Pearson", "spearman": "Spearman"}
    other = next(m for m in names if m != method)
    columns = list(matrix.columns)
    gap = (matrix - correlation_pairs(df, columns, other)[0]).abs().where(np.triu(np.ones(matrix.shape, dtype=bool), 1)).stack()
    if gap.empty or gap.max() <= config.STATS_MAX_R_GAP:
        return ""
    a, b = gap.idxmax()
    here, there = matrix.loc[a, b], correlation_pairs(df, [a, b], other)[0].loc[a, b]
    return (f"{a} and {b}: {names[method]} says {r_text(here)}, but {names[other]} says {r_text(there)}. A few extreme values "
            "or a curve can cause this, and Pearson is the one they mislead. Look at the pair under Two columns.")


def strongest_text(pairs: pd.DataFrame) -> str:
    top = pairs.iloc[0]
    names, r = f"{top['column A']} and {top['column B']}", r_text(top['value'])
    if top["corrected p"] < config.STATS_ALPHA:
        return f"Strongest link: {names} ({r}, {size_word(top['value'], R_STEPS)})."
    return f"No clear link between these columns: even the strongest pair, {names} ({r}), could be chance."


# ---------- category by category ----------
def cross_table(df: pd.DataFrame, a: str, b: str) -> dict:
    """Counts, row percentages, chi-squared with Cramer's V, and Fisher's exact test for a 2x2 table."""
    both = df[[a, b]].dropna()
    counts = pd.crosstab(both[a].map(str), both[b].map(str))
    result = {"counts": counts, "percent": 100 * counts.div(counts.sum(axis=1), axis=0), "tests": pd.DataFrame(),
              "headline": "", "notes": []}
    if min(counts.shape, default=0) < 2:
        result["headline"] = "Not possible: both columns need at least two categories in the rows where both are filled."
        return result
    chi = stats.chi2_contingency(counts, correction=False)
    k = min(counts.shape) - 1
    v = (chi.statistic / (counts.to_numpy().sum() * k)) ** 0.5
    word = size_word(v * k ** 0.5, R_STEPS)                      # Cohen's w = V * sqrt(k)
    rows = [{"test": "Chi-squared", "question": "Are the two columns related?", "statistic": chi.statistic, "df": chi.dof, "p-value": chi.pvalue,
             "effect size": "Cramér's V", "value": v, "size": word}]
    lead, p = "Chi-squared", chi.pvalue
    expected = chi.expected_freq
    if (expected < 5).mean() > 0.2 or expected.min() < 1:                       # Cochran's rule
        note = (f"Some combinations are rare ({(expected < 5).sum()} of {expected.size} cells expect fewer than 5 "
                "rows), so the chi-squared p-value is not reliable.")
        if counts.shape == (2, 2):
            p, lead = stats.fisher_exact(counts).pvalue, "Fisher's exact test"
            rows.append({"test": lead, "question": "The same, exact for small tables", "p-value": p})
            note += " Fisher's exact test is used instead."
        else:
            note += " Merging small categories would help."
        result["notes"].append(note)
    result["tests"] = pd.DataFrame(rows)
    result["lead"] = {"p": float(p), "size": word}
    start = f"{a} and {b} are related" if p < config.STATS_ALPHA else f"No clear link between {a} and {b}"
    result["headline"] = f"{start} ({lead}, {p_text(p)}; Cramér's V = {v:.2f}, {word})."
    return result
