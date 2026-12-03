"""Statistical analysis of the study (SPEC §1 research questions, SPEC §14 milestone 7).

Reads the two exports of the experimenter page, blocks.csv and participants.csv, and writes
into the output folder:
    report.md         every result in plain words, with tables (start of the paper's results section)
    descriptives.csv  n, mean, SD, median, quartiles, min, max of every measure, per version
    tests.csv         every statistical test: statistic, df, p, Holm-corrected p, effect size
    fig_*.png         the figures

Usage, from the repo root:
    python analysis/analyze.py                                  # reads analysis/data/, writes analysis/output/
    python analysis/analyze.py --data some/folder --out some/other/folder
    python analysis/analyze.py --include-pilots --include-incomplete

By default, sessions that are not completed and pilot sessions (time_scale != 1) are excluded.

Analyses (within-subjects: every participant used the 3 versions):
    Manipulation check  Wilcoxon signed-rank on manip_check, learner vs system
    RQ1    Friedman on gain (post - pre), then pairwise Wilcoxon tests with Holm correction
    RQ1.2  Spearman correlation full_solution_share vs gain, within system and within learner
    RQ2    Friedman on gap (predicted - post), then pairwise Wilcoxon tests with Holm correction
Effect sizes: Kendall's W (Friedman), matched-pairs rank-biserial r (Wilcoxon), Spearman's rho.
A test needs every value it uses: a participant missing one of them is left out of that test (see n).

Only numpy, scipy and matplotlib are needed (no pandas: Windows Smart App Control blocks it on our laptop).
"""

import argparse
import csv
import datetime
import math
import sys
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # write image files, never open a window
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from scipy import stats  # noqa: E402

HERE = Path(__file__).resolve().parent
NAN = math.nan

VERSIONS = ["answer_first", "system", "learner"]
VERSION_LABELS = {"answer_first": "Answer-first", "system": "System-controlled", "learner": "Learner-controlled"}
PAIRS = [("answer_first", "system"), ("answer_first", "learner"), ("system", "learner")]

# One fixed color per version (colorblind-safe, validated as a set), plus neutral inks.
VERSION_COLORS = {"answer_first": "#257de0", "system": "#f47230", "learner": "#00b894"}
INK, INK_SECONDARY, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"

MEASURES = {  # blocks.csv column -> label
    "pre_score": "Pre-test score",
    "train_score": "Training score (with help)",
    "post_score": "Post-test score",
    "gain": "Learning gain (post - pre)",
    "full_solution_share": "Share of training problems where the full solution was shown",
    "jumped_to_solution_count": "Training problems where the first help was the full solution",
    "highest_level_max": "Highest hint level shown",
    "help_requests": "Help requests",
    "time_to_first_help_s": "Seconds to the first help request",
    "predicted": "Predicted post-test score",
    "gap": "Prediction gap (predicted - post)",
    "perceived_control": "Perceived control (1-7)",
    "manip_check": "Manipulation check (1-7)",
    "time_pre_s": "Time on the pre-test (s)",
    "time_train_s": "Time on training (s)",
    "time_post_s": "Time on the post-test (s)",
}
REPORT_MEASURES = [  # the ones shown in report.md (all of them are in descriptives.csv)
    "pre_score", "train_score", "post_score", "gain", "full_solution_share", "help_requests",
    "highest_level_max", "predicted", "gap", "perceived_control", "manip_check",
]


# --- data ------------------------------------------------------------------------------------------


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def write_csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def to_number(text: str) -> float:
    """CSV cell -> float; an empty cell (missing value) -> NaN."""
    return float(text) if text not in ("", None) else NAN


def load_data(data_dir: Path, include_pilots=False, include_incomplete=False):
    """The blocks.csv rows of the participants kept for the analysis, those participants, and exclusion notes."""
    participants = read_csv(data_dir / "participants.csv")
    notes = []

    if not include_incomplete:
        incomplete = [p["participant_code"] for p in participants if p["status"] != "completed"]
        if incomplete:
            notes.append(f"{len(incomplete)} unfinished session(s) excluded: {', '.join(incomplete)}")
        participants = [p for p in participants if p["status"] == "completed"]
    if not include_pilots:
        pilots = [p["participant_code"] for p in participants if float(p["time_scale"]) != 1]
        if pilots:
            notes.append(f"{len(pilots)} pilot session(s) (time_scale != 1) excluded: {', '.join(pilots)}")
        participants = [p for p in participants if float(p["time_scale"]) == 1]

    kept = {p["participant_code"] for p in participants}
    blocks = []
    for row in read_csv(data_dir / "blocks.csv"):
        if row["participant_code"] not in kept:
            continue
        block = {"participant_code": row["participant_code"], "version": row["version"],
                 "block_index": int(row["block_index"]), "needs_review": row["needs_review"] == "True"}
        block.update({measure: to_number(row[measure]) for measure in MEASURES})
        blocks.append(block)
    return blocks, participants, notes


def values_of(blocks: list[dict], measure: str, version: str) -> np.ndarray:
    """All non-missing values of a measure for one version."""
    values = [b[measure] for b in blocks if b["version"] == version]
    return np.array([v for v in values if not math.isnan(v)], dtype=float)


def by_participant(blocks: list[dict], measure: str) -> np.ndarray:
    """Array with one row per participant and one column per version (VERSIONS order).

    Participants missing a value for one of the versions are left out.
    """
    values = {}
    for b in blocks:
        values.setdefault(b["participant_code"], {})[b["version"]] = b[measure]
    rows = [[v.get(version, NAN) for version in VERSIONS] for v in values.values()]
    complete = [row for row in rows if not any(math.isnan(x) for x in row)]
    return np.array(complete, dtype=float).reshape(-1, len(VERSIONS))


def describe(blocks: list[dict]) -> list[dict]:
    rows = []
    for measure, label in MEASURES.items():
        for version in VERSIONS:
            v = values_of(blocks, measure, version)
            empty = len(v) == 0
            rows.append({
                "measure": measure, "label": label, "version": version, "n": len(v),
                "mean": NAN if empty else v.mean(),
                "sd": v.std(ddof=1) if len(v) > 1 else NAN,
                "median": NAN if empty else np.median(v),
                "q1": NAN if empty else np.percentile(v, 25),
                "q3": NAN if empty else np.percentile(v, 75),
                "min": NAN if empty else v.min(),
                "max": NAN if empty else v.max(),
            })
    return rows


# --- statistics --------------------------------------------------------------------------------------


def empty_result(analysis, test, comparison, n, effect_name):
    return {
        "analysis": analysis, "test": test, "comparison": comparison, "n": n, "statistic": NAN, "df": NAN,
        "p": NAN, "p_holm": NAN, "effect_size": NAN, "effect_name": effect_name,
        "median_a": NAN, "median_b": NAN, "note": "",
    }


def holm(p_values: list[float]) -> list[float]:
    """Holm-Bonferroni adjusted p-values, in the original order (NaN = test not computable, left out)."""
    valid = [i for i, p in enumerate(p_values) if not math.isnan(p)]
    order = sorted(valid, key=lambda i: p_values[i])
    adjusted = [NAN] * len(p_values)
    running_max = 0.0
    for rank, i in enumerate(order):
        running_max = max(running_max, min(1.0, (len(order) - rank) * p_values[i]))
        adjusted[i] = running_max
    return adjusted


def rank_biserial(differences: np.ndarray) -> float:
    """Matched-pairs rank-biserial correlation: +1 if every difference is positive, -1 if every one is negative."""
    nonzero = differences[differences != 0]
    if len(nonzero) == 0:
        return NAN
    ranks = stats.rankdata(np.abs(nonzero))
    return float((ranks[nonzero > 0].sum() - ranks[nonzero < 0].sum()) / ranks.sum())


def wilcoxon_test(table: np.ndarray, a: str, b: str, analysis: str) -> dict:
    """Paired Wilcoxon signed-rank test of version a against version b (positive r: a higher)."""
    x, y = table[:, VERSIONS.index(a)], table[:, VERSIONS.index(b)]
    result = empty_result(analysis, "Wilcoxon signed-rank", f"{a} vs {b}", len(table), "rank-biserial r")
    if len(table):
        result.update(median_a=float(np.median(x)), median_b=float(np.median(y)))
    differences = x - y
    if len(table) < 2 or np.all(differences == 0):
        result["note"] = "not computable: fewer than 2 participants or no differences"
        return result
    test = stats.wilcoxon(x, y)
    result.update(statistic=float(test.statistic), p=float(test.pvalue), effect_size=rank_biserial(differences))
    return result


def friedman_test(table: np.ndarray, analysis: str) -> dict:
    n = len(table)
    result = empty_result(analysis, "Friedman", " vs ".join(VERSIONS), n, "Kendall's W")
    if n < 2 or np.all(table.max(axis=1) == table.min(axis=1)):
        result["note"] = "not computable: fewer than 2 participants or no differences"
        return result
    test = stats.friedmanchisquare(*table.T)
    df = len(VERSIONS) - 1
    result.update(statistic=float(test.statistic), df=df, p=float(test.pvalue), effect_size=float(test.statistic) / (n * df))
    return result


def post_hoc(table: np.ndarray, analysis: str) -> list[dict]:
    results = [wilcoxon_test(table, a, b, analysis) for a, b in PAIRS]
    for result, adjusted in zip(results, holm([r["p"] for r in results])):
        result["p_holm"] = adjusted
    return results


def solution_and_gain(blocks: list[dict], version: str) -> tuple[np.ndarray, np.ndarray]:
    pairs = [(b["full_solution_share"], b["gain"]) for b in blocks if b["version"] == version]
    pairs = [(s, g) for s, g in pairs if not (math.isnan(s) or math.isnan(g))]
    return np.array([s for s, _ in pairs], dtype=float), np.array([g for _, g in pairs], dtype=float)


def spearman_test(blocks: list[dict], version: str, analysis: str) -> dict:
    share, gain = solution_and_gain(blocks, version)
    result = empty_result(analysis, "Spearman", f"full_solution_share vs gain ({version})", len(share), "rho")
    if len(share) < 3 or len(set(share)) < 2 or len(set(gain)) < 2:
        result["note"] = "not computable: fewer than 3 participants or a constant variable"
        return result
    rho, p = stats.spearmanr(share, gain)
    result.update(statistic=float(rho), p=float(p), effect_size=float(rho))
    return result


def run_tests(blocks: list[dict]) -> dict[str, list[dict]]:
    gain = by_participant(blocks, "gain")
    gap = by_participant(blocks, "gap")
    return {
        "manipulation": [wilcoxon_test(by_participant(blocks, "manip_check"), "learner", "system", "Manipulation check")],
        "rq1": [friedman_test(gain, "RQ1 gain")] + post_hoc(gain, "RQ1 gain"),
        "rq12": [spearman_test(blocks, version, "RQ1.2") for version in ("system", "learner")],
        "rq2": [friedman_test(gap, "RQ2 gap")] + post_hoc(gap, "RQ2 gap"),
    }


# --- figures -----------------------------------------------------------------------------------------


def setup_style():
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Segoe UI", "Helvetica", "Arial", "DejaVu Sans"],
        "font.size": 10,
        "text.color": INK,
        "axes.labelcolor": INK_SECONDARY,
        "axes.titlesize": 11,
        "xtick.color": INK_SECONDARY,
        "ytick.color": INK_SECONDARY,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    })


def style_axes(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(AXIS)
    ax.tick_params(length=0)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def paired_panel(ax, blocks, measure, title, reference=None):
    """Box per version, one dot per participant, and a grey line joining each participant's values."""
    table = by_participant(blocks, measure)
    offsets = np.random.default_rng(0).uniform(-0.12, 0.12, len(table))  # same small shift for a participant
    for offset, row in zip(offsets, table):
        ax.plot(np.arange(3) + offset, row, color=AXIS, linewidth=0.8, alpha=0.7, zorder=1)
    for i, version in enumerate(VERSIONS):
        color = VERSION_COLORS[version]
        if len(table):
            ax.boxplot(
                table[:, i], positions=[i], widths=0.38, patch_artist=True, showfliers=False, zorder=2,
                boxprops={"facecolor": color + "22", "edgecolor": color, "linewidth": 1.5},
                medianprops={"color": INK, "linewidth": 2},
                whiskerprops={"color": INK_SECONDARY, "linewidth": 1},
                capprops={"color": INK_SECONDARY, "linewidth": 1},
            )
        ax.scatter(i + offsets, table[:, i], s=28, color=color, edgecolor="white", linewidth=1, zorder=3)
    if reference is not None:
        ax.axhline(reference, color=AXIS, linewidth=1, zorder=0)
    ax.set_xticks(range(3), [VERSION_LABELS[v] for v in VERSIONS])
    ax.set_xlim(-0.6, 2.6)
    ax.set_title(f"{title} (n = {len(table)})", loc="left")
    style_axes(ax)


def save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def ci95(values: np.ndarray) -> float:
    """Half-width of the 95% confidence interval of the mean (t distribution)."""
    if len(values) < 2:
        return 0.0
    return float(stats.t.ppf(0.975, len(values) - 1) * values.std(ddof=1) / math.sqrt(len(values)))


def make_figures(blocks: list[dict], tests: dict, out_dir: Path) -> list[tuple[str, str]]:
    setup_style()
    figures = []

    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    paired_panel(ax, blocks, "gain", "Learning gain (post - pre)", reference=0)
    ax.set_ylabel("Points (post-test minus pre-test)")
    save(fig, out_dir / "fig_gain.png")
    figures.append(("fig_gain.png", "RQ1: learning gain per version (box, participants, and their paired values)."))

    fig, axes = plt.subplots(1, 3, figsize=(9, 3.8), sharey=True)
    for ax, version in zip(axes, VERSIONS):
        rows = [b for b in blocks if b["version"] == version]
        for b in rows:
            ax.plot([0, 1], [b["pre_score"], b["post_score"]], color=AXIS, linewidth=0.8, alpha=0.7, zorder=1)
        scores = [values_of(blocks, column, version) for column in ("pre_score", "post_score")]
        means = [s.mean() if len(s) else NAN for s in scores]
        ax.errorbar([0, 1], means, yerr=[ci95(s) for s in scores], color=VERSION_COLORS[version], linewidth=2,
                    elinewidth=1.5, marker="o", markersize=8, markeredgecolor="white", markeredgewidth=1.5,
                    capsize=0, zorder=3)
        ax.set_xticks([0, 1], ["Pre-test", "Post-test"])
        ax.set_xlim(-0.4, 1.4)
        ax.set_ylim(-5, 105)
        ax.set_title(VERSION_LABELS[version], loc="left")
        style_axes(ax)
    axes[0].set_ylabel("Score (0-100)")
    fig.suptitle("Pre-test and post-test scores: mean with 95% CI, grey lines = participants",
                 x=0.01, ha="left", fontsize=11)
    save(fig, out_dir / "fig_pre_post.png")
    figures.append(("fig_pre_post.png", "Pre-test and post-test scores per version (mean, 95% CI, participants)."))

    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    paired_panel(ax, blocks, "gap", "Prediction gap (predicted - post)", reference=0)
    ax.set_ylabel("Points (above 0 = overconfident)")
    save(fig, out_dir / "fig_gap.png")
    figures.append(("fig_gap.png", "RQ2: gap between predicted and actual post-test score per version."))

    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True)
    paired_panel(axes[0], blocks, "manip_check", "Manipulation check")
    paired_panel(axes[1], blocks, "perceived_control", "Perceived control")
    axes[0].set_ylabel("1 = not at all ... 7 = completely / very true")
    for ax in axes:
        ax.set_ylim(0.5, 7.5)
    save(fig, out_dir / "fig_manipulation.png")
    figures.append(("fig_manipulation.png", "Manipulation check and perceived control per version."))

    fig, axes = plt.subplots(1, 2, figsize=(9, 3.8), sharey=True)
    jitter = np.random.default_rng(1)
    for ax, version, result in zip(axes, ("system", "learner"), tests["rq12"]):
        share, gain = solution_and_gain(blocks, version)
        x = share + jitter.uniform(-0.07, 0.07, len(share))  # spread the many equal values a little
        ax.scatter(x, gain, s=30, color=VERSION_COLORS[version], edgecolor="white", linewidth=1, zorder=3)
        ax.axhline(0, color=AXIS, linewidth=1, zorder=0)
        ax.set_xticks([0, 0.5, 1], ["0", "0.5", "1"])
        ax.set_xlim(-0.2, 1.2)
        ax.set_xlabel("Share of training problems with the full solution shown")
        ax.set_title(f"{VERSION_LABELS[version]}\n{stat_text(result)}", loc="left")
        style_axes(ax)
    axes[0].set_ylabel("Learning gain (points)")
    save(fig, out_dir / "fig_rq12_solution_vs_gain.png")
    figures.append(("fig_rq12_solution_vs_gain.png", "RQ1.2: reaching the full solution vs learning gain (system, learner)."))

    return figures


# --- report ------------------------------------------------------------------------------------------


def fmt(value, digits=1) -> str:
    return "–" if value is None or math.isnan(value) else f"{value:.{digits}f}"


def p_value(p) -> str:
    if math.isnan(p):
        return "–"
    return "< .001" if p < 0.001 else f"{p:.3f}"


def p_text(p) -> str:
    value = p_value(p)
    return f"p {value}" if value.startswith("<") else f"p = {value}"


def stat_text(result: dict) -> str:
    """Short APA-like text, e.g. 'χ²(2) = 7.32, p = 0.026, Kendall's W = 0.15, n = 24'."""
    if result["note"]:
        return f"{result['note']} (n = {result['n']})"
    if result["test"] == "Friedman":
        return (f"χ²({int(result['df'])}) = {result['statistic']:.2f}, {p_text(result['p'])}, "
                f"Kendall's W = {result['effect_size']:.2f}, n = {result['n']}")
    if result["test"] == "Spearman":
        return f"ρ = {result['statistic']:.2f}, {p_text(result['p'])}, n = {result['n']}"
    return f"W = {result['statistic']:.1f}, {p_text(result['p'])}, r = {result['effect_size']:.2f}, n = {result['n']}"


def verdict(p, alpha) -> str:
    if math.isnan(p):
        return "not computable"
    return f"**significant** at α = {alpha}" if p < alpha else f"not significant at α = {alpha}"


def markdown_table(headers: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return "\n".join(lines)


def post_hoc_table(results: list[dict]) -> str:
    rows = []
    for r in results:
        a, b = r["comparison"].split(" vs ")
        rows.append([f"{VERSION_LABELS[a]} vs {VERSION_LABELS[b]}", r["n"], f"{fmt(r['median_a'])} vs {fmt(r['median_b'])}",
                     fmt(r["statistic"]), p_value(r["p"]), p_value(r["p_holm"]), fmt(r["effect_size"], 2)])
    return markdown_table(["Comparison", "n", "Medians", "W", "p", "p (Holm)", "r"], rows)


def write_report(path, data_dir, alpha, blocks, participants, notes, descriptives, tests, figures):
    codes = {b["participant_code"] for b in blocks}
    lines = [
        '# Analysis report: "Who Controls the Help?"',
        "",
        f"Generated {datetime.datetime.now():%Y-%m-%d %H:%M} from `{data_dir}`. α = {alpha}. "
        "Scores use the experimenter's override when there is one.",
        "",
        "## Data",
        "",
        f"- Participants analysed: **{len(codes)}** ({len(blocks)} blocks).",
    ]
    lines += [f"- {note}" for note in notes] or ["- No session excluded."]
    to_review = sum(b["needs_review"] for b in blocks)
    if to_review:
        lines.append(f"- **Warning:** {to_review} block(s) still contain attempts that need review. "
                     "Their scores may change after the experimenter's overrides.")
    orders = sorted(Counter(p["order_letter"] for p in participants).items())
    rotations = sorted(Counter(p["rotation"] for p in participants).items())
    lines.append("- Counterbalancing: orders " + ", ".join(f"{k}: {v}" for k, v in orders)
                 + "; rotations " + ", ".join(f"{k}: {v}" for k, v in rotations)
                 + ". (Balanced when every order has the same count; a full design needs a multiple of 18.)")

    summary = {(d["measure"], d["version"]): d for d in descriptives}
    rows = []
    for measure in REPORT_MEASURES:
        cells = [MEASURES[measure]]
        for version in VERSIONS:
            d = summary[(measure, version)]
            cells.append(f"{fmt(d['mean'])} ({fmt(d['sd'])}), {fmt(d['median'])} [{fmt(d['q1'])}–{fmt(d['q3'])}]")
        rows.append(cells)
    lines += ["", "## Descriptive statistics", "",
              "Mean (SD), median [Q1–Q3]. All measures are in `descriptives.csv`.", "",
              markdown_table(["Measure"] + [VERSION_LABELS[v] for v in VERSIONS], rows)]

    manipulation = tests["manipulation"][0]
    direction = "" if manipulation["note"] else " (positive r: higher with the learner-controlled tutor)"
    lines += [
        "", "## Manipulation check", "",
        "Wilcoxon signed-rank test on the manipulation check (\"How much did the tutor let you decide what to do "
        "next?\"), learner-controlled vs system-controlled:",
        "",
        f"{stat_text(manipulation)}. Medians: learner {fmt(manipulation['median_a'])}, system "
        f"{fmt(manipulation['median_b'])}. The difference is {verdict(manipulation['p'], alpha)}{direction}.",
    ]

    for key, title, question in [
        ("rq1", "RQ1: learning gain", "Does the learning gain (post - pre) differ between the 3 versions?"),
        ("rq2", "RQ2: prediction gap", "Does the gap between predicted and actual post-test score differ between versions?"),
    ]:
        omnibus, pairwise = tests[key][0], tests[key][1:]
        lines += [
            "", f"## {title}", "", f"*{question}*", "",
            f"Friedman test: {stat_text(omnibus)}. The difference between versions is {verdict(omnibus['p'], alpha)}.",
            "", "Pairwise Wilcoxon signed-rank tests, Holm-corrected (interpret them only if the Friedman test is "
            "significant; positive r: the first version is higher):",
            "", post_hoc_table(pairwise),
        ]

    lines += [
        "", "## RQ1.2: reaching the full solution and learning gain", "",
        "*Is reaching the full solution during training associated with a lower learning gain?* "
        "Spearman correlation between `full_solution_share` and `gain`, within the system-controlled and the "
        "learner-controlled versions (in answer-first, any help request shows the full solution):", "",
    ]
    for result, version in zip(tests["rq12"], ("system", "learner")):
        lines.append(f"- {VERSION_LABELS[version]}: {stat_text(result)} ({verdict(result['p'], alpha)}).")

    position_rows = []
    for position in (1, 2, 3):
        gains = np.array([b["gain"] for b in blocks if b["block_index"] == position and not math.isnan(b["gain"])])
        position_rows.append([position, len(gains), fmt(gains.mean() if len(gains) else NAN),
                              fmt(gains.std(ddof=1) if len(gains) > 1 else NAN)])
    lines += [
        "", "## Order check (descriptive only)", "",
        "Mean gain by block position, all versions together. A strong trend would suggest practice or fatigue effects.",
        "", markdown_table(["Block", "n", "Mean gain", "SD"], position_rows),
        "", "## Figures", "",
    ]
    lines += [f"- `{name}`: {caption}" for name, caption in figures]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


# --- main --------------------------------------------------------------------------------------------


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Analyse the exports of the study (blocks.csv, participants.csv).")
    parser.add_argument("--data", type=Path, default=HERE / "data", help="folder with blocks.csv and participants.csv")
    parser.add_argument("--out", type=Path, default=HERE / "output", help="folder for the report, tables and figures")
    parser.add_argument("--alpha", type=float, default=0.05, help="significance level (default 0.05)")
    parser.add_argument("--include-pilots", action="store_true", help="keep sessions with time_scale != 1")
    parser.add_argument("--include-incomplete", action="store_true", help="keep sessions that are not completed")
    args = parser.parse_args(argv)

    for name in ("blocks.csv", "participants.csv"):
        if not (args.data / name).exists():
            print(f"Missing {args.data / name}. Download it with the Export buttons of the experimenter page.")
            return 1

    blocks, participants, notes = load_data(args.data, args.include_pilots, args.include_incomplete)
    if not blocks:
        print("No participant left after the exclusions: nothing to analyse.")
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    descriptives = describe(blocks)
    write_csv(args.out / "descriptives.csv", descriptives)
    tests = run_tests(blocks)
    write_csv(args.out / "tests.csv", [row for results in tests.values() for row in results])
    figures = make_figures(blocks, tests, args.out)
    write_report(args.out / "report.md", args.data, args.alpha, blocks, participants, notes, descriptives, tests, figures)

    print(f"{len({b['participant_code'] for b in blocks})} participants analysed. Results in {args.out}:")
    for name in ["report.md", "descriptives.csv", "tests.csv"] + [name for name, _ in figures]:
        print(f"  {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
