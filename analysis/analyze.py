"""Analyse one versioned cohort of the counterbalanced tutor study."""

import argparse
import csv
import itertools
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
import numpy as np
from scipy import stats

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
PAPER_PROTOCOL = "paper-aligned-v1"
MEASUREMENT_VERSION = "block-metrics-v1"
VERSIONS = ("answer_first", "system", "learner")
VERSION_LABELS = ("Answer-first", "System", "Learner")
TOPICS = ("two_pointers", "sliding_window", "prefix_sums")
TOPIC_PREFIXES = dict(zip(TOPICS, ("tp", "sw", "ps")))
CENTRAL_PAIR = ("system", "learner")
PAIRS = (CENTRAL_PAIR, ("answer_first", "system"), ("answer_first", "learner"))
NAN = math.nan
SEED = 173
RESAMPLES = 19_999
MEASURES = (
    "pre_score", "train_score", "post_score", "post1_score", "post2_score", "learning_gain", "matched_learning_gain",
    "predicted", "gap", "absolute_gap", "perceived_control", "manip_check", "full_solution_share",
    "time_pre_s", "time_train_s", "time_post_s", "help_requests", "time_to_first_help_s", "highest_level_max",
)
PHASES = {"pre": 1, "train": 2, "post": 2}
FLAGS = ("integrity_flag", "needs_review")


def read_csv(path, required):
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        missing = set(required) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path.name} lacks {', '.join(sorted(missing))}. Use the versioned export.")
        return list(reader)


def write_csv(path, rows, columns=None):
    with path.open("w", newline="", encoding="utf-8") as file:
        if columns or rows:
            writer = csv.DictWriter(file, fieldnames=columns or list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows({key: "" if isinstance(value, float) and not math.isfinite(value) else value
                              for key, value in row.items()} for row in rows)


def boolean(cell):
    return {"true": True, "false": False}.get((cell or "").lower())


def number(cell):
    value = float(cell) if cell not in ("", None) else NAN
    if math.isinf(value):
        raise ValueError("An export contains an infinite measurement.")
    return value


def same_measure(actual, expected):
    return math.isclose(actual, expected, abs_tol=1e-10) if math.isfinite(expected) else math.isnan(actual)


def validated_block(row):
    block = dict(row)
    block.update({measure: number(row[measure]) for measure in MEASURES})
    for flag in (*FLAGS, "block_complete", "session_complete", "sequence_valid", "help_log_valid"):
        block[flag] = boolean(row[flag])
    if any(block[flag] is None for flag in (*FLAGS, "block_complete", "session_complete", "sequence_valid", "help_log_valid")):
        raise ValueError("Missing completeness or integrity indicator")
    for role, expected in PHASES.items():
        score = block[f"{role}_score"]
        complete = boolean(row[f"{role}_complete"])
        submitted = int(row[f"{role}_submitted"])
        duration = block[f"time_{role}_s"]
        timeouts = int(row[f"{role}_timeout_count"])
        reviews = int(row[f"{role}_review_count"])
        if (int(row[f"{role}_expected"]) != expected or not 0 <= submitted <= expected or complete is None
                or not 0 <= timeouts <= submitted or not 0 <= reviews <= submitted
                or (complete and (submitted != expected or score not in np.arange(0, 101, 25 / expected)
                                  or not math.isfinite(duration) or duration < 0))
                or (not complete and (math.isfinite(score) or math.isfinite(duration)))):
            raise ValueError(f"Invalid {role} phase aggregate or completeness")
    all_phases = all(boolean(row[f"{role}_complete"]) for role in PHASES)
    skip = int(row["admin_skip_count"])
    if skip < 0 or int(row["session_admin_skip_count"]) < skip:
        raise ValueError("Invalid administrative skip count")
    valid_path = not skip and block["sequence_valid"]
    pre, post, predicted = (block[key] for key in ("pre_score", "post_score", "predicted"))
    if math.isfinite(predicted) and predicted not in range(101):
        raise ValueError("Prediction must be an integer percentage")
    post1, post2 = block["post1_score"], block["post2_score"]
    if (row["post1_problem_id"] != f"{TOPIC_PREFIXES[row['subtopic']]}_post1"
            or any(math.isfinite(x) and x not in range(0, 101, 25) for x in (post1, post2))
            or (math.isfinite(post) and not same_measure((post1 + post2) / 2, post))):
        raise ValueError("Post-test mean does not match the two rubric scores")
    raw_items = [number(row[f"imi_pc_{i}"]) for i in range(1, 8)]
    valid_imi = all(value in range(1, 8) for value in raw_items)
    imi = sum(value if index in (1, 6) else 8 - value for index, value in enumerate(raw_items, 1)) / 7
    expected = {
        "learning_gain": post - pre if all_phases and valid_path else NAN,
        "matched_learning_gain": post1 - pre if all_phases and valid_path else NAN,
        "gap": predicted - post if valid_path else NAN,
        "absolute_gap": abs(predicted - post) if valid_path else NAN,
        "perceived_control": imi if valid_imi else NAN,
    }
    if any(not same_measure(block[key], value) for key, value in expected.items()):
        raise ValueError("Derived value conflicts with the corrected measurement rules")
    if block["block_complete"] != (all_phases and valid_path and block["help_log_valid"] and math.isfinite(predicted) and valid_imi
                                  and math.isfinite(block["manip_check"])):
        raise ValueError("Block completeness conflicts with its measurements")
    share, check = block["full_solution_share"], block["manip_check"]
    if ((math.isfinite(share) and (share not in (0, 0.5, 1) or not boolean(row["train_complete"]) or not block["help_log_valid"]))
            or (math.isfinite(check) and check not in range(1, 8))):
        raise ValueError("Invalid exposure or manipulation-check measure")
    return block


def load_data(data_dir, origin="real", completeness="complete"):
    session_columns = ("session_key", "participant_code", "protocol_version", "is_pilot", "data_origin")
    participants = read_csv(data_dir / "participants.csv", (*session_columns, "status", "time_scale", "order_letter", "rotation",
                            *[f"block{i}_{key}" for i in range(1, 4) for key in ("subtopic", "version")]))
    raw_blocks = read_csv(data_dir / "blocks.csv", (
        *session_columns, *MEASURES, *FLAGS, "block_index", "version", "subtopic", "measurement_version", "session_status",
        "block_complete", "session_complete", "sequence_valid", "help_log_valid", "admin_skip_count", "session_admin_skip_count", "integrity_reasons",
        "post1_problem_id",
        *[f"{role}_{part}" for role in PHASES for part in ("expected", "submitted", "complete", "timeout_count", "review_count")],
        *[f"imi_pc_{i}" for i in range(1, 8)],
    ))
    sessions = {p["session_key"]: p for p in participants}
    if len(sessions) != len(participants) or "" in sessions:
        raise ValueError("Participants export contains missing or duplicate session keys.")
    grouped = defaultdict(list)
    for block in raw_blocks:
        if block["session_key"] not in sessions:
            raise ValueError("Block session missing from participants export. Use exports from the same snapshot.")
        grouped[block["session_key"]].append(block)

    included, flow = [], []
    for key, p in sessions.items():
        rows = grouped[key]
        pilot = boolean(p["is_pilot"])
        session_origin = ("synthetic" if p["data_origin"] == "synthetic" else
                          "pilot" if p["data_origin"] == "recorded" and pilot is True else
                          "real" if p["data_origin"] == "recorded" and pilot is False else "unknown")
        protocol = p["protocol_version"]
        finished = p["status"] == "completed"
        skipped = any((b["session_admin_skip_count"] or "0") != "0" for b in rows)
        complete = finished and not skipped and len(rows) == 3 and all(boolean(b["block_complete"]) for b in rows)
        reason = "included"
        checked = []
        if protocol != PAPER_PROTOCOL:
            reason = "legacy_or_unknown_protocol"
        elif p.get("provenance_status") == "legacy-unversioned":
            reason = "unknown_session_provenance"
        elif session_origin == "unknown" or pilot is None:
            reason = "unknown_origin_or_pilot_status"
        else:
            try:
                order_letter, rotation = p["order_letter"], int(p["rotation"])
                if order_letter not in tuple("ABCDEF") or rotation not in range(3):
                    raise ValueError("Unknown assigned order or rotation")
                order = tuple(itertools.permutations(VERSIONS))["ABCDEF".index(order_letter)]
                topics = TOPICS[rotation:] + TOPICS[:rotation]
                for row in rows:
                    index = int(row["block_index"])
                    if (index not in (1, 2, 3) or row["version"] not in VERSIONS or row["subtopic"] not in TOPICS
                            or row["version"] != order[index - 1] or row["subtopic"] != topics[index - 1]
                            or row["measurement_version"] != MEASUREMENT_VERSION or row["session_status"] != p["status"]
                            or any(row[column] != p[column] for column in session_columns)
                            or any(row[column] != p[f"block{index}_{column}"] for column in ("version", "subtopic"))):
                        raise ValueError("Block metadata conflicts with the session or expected versions")
                    checked.append(validated_block(row))
                if any(len({b[field] for b in checked}) != len(checked) for field in ("block_index", "version", "subtopic")):
                    raise ValueError("Duplicate block index, condition or topic")
                if len({b["session_admin_skip_count"] for b in checked}) > 1:
                    raise ValueError("Session administrative skip counts disagree")
                if any(b["session_complete"] != complete for b in checked):
                    raise ValueError("Session completeness conflicts with block export")
            except (TypeError, ValueError) as error:
                reason = f"invalid_export: {error}"
            if reason == "included" and session_origin != origin:
                reason = "other_cohort"
            if reason == "included" and complete != (completeness == "complete"):
                reason = "other_completeness"
            if reason == "included" and not rows:
                reason = "no_started_blocks"
        flow.append({**{column: p[column] for column in session_columns}, "cohort": session_origin,
                     "status": p["status"], "block_rows": len(rows), "session_complete": complete, "admin_skip": skipped,
                     "integrity_flag": skipped or any(boolean(b["integrity_flag"]) for b in rows),
                     "needs_review": any(boolean(b["needs_review"]) for b in rows), "time_scale": p["time_scale"],
                     "order_letter": p["order_letter"], "rotation": p["rotation"], "disposition": reason})
        if reason == "included":
            included.extend(checked)
    return included, flow


def participant_values(blocks, measure):
    values = defaultdict(dict)
    for block in blocks:
        if math.isfinite(block[measure]):
            values[block["session_key"]][block["version"]] = block[measure]
    return values


def by_participant(blocks, measure, versions=VERSIONS):
    values = participant_values(blocks, measure)
    complete = [[row[version] for version in versions] for row in values.values() if all(v in row for v in versions)]
    return np.array(complete, dtype=float).reshape(-1, len(versions))


def describe(blocks):
    rows = []
    for measure, version in itertools.product(MEASURES, VERSIONS):
        subgroup = [b for b in blocks if b["version"] == version]
        values = np.array([b[measure] for b in subgroup if math.isfinite(b[measure])])
        n = len(values)
        bounded_score = measure in {"pre_score", "train_score", "post_score", "post1_score", "post2_score"}
        rows.append({"measure": measure, "version": version, "n": n, "missing": len(subgroup) - n,
                     "mean": values.mean() if n else NAN, "sd": values.std(ddof=1) if n > 1 else NAN,
                     "median": np.median(values) if n else NAN, "q1": np.quantile(values, .25) if n else NAN,
                     "q3": np.quantile(values, .75) if n else NAN, "min": values.min() if n else NAN,
                     "max": values.max() if n else NAN, "floor_n": int(sum(values == 0)) if bounded_score else None,
                     "ceiling_n": int(sum(values == 100)) if bounded_score else None})
    return rows


def result_for(analysis, test, comparison, n, effect_name):
    return {"analysis": analysis, "test": test, "comparison": comparison, "n": n, "n_nonzero": None,
            "n_positive": None, "n_negative": None, "n_tied": None, "statistic": NAN, "df": NAN, "p": NAN,
            "p_holm": NAN, "effect_size": NAN, "effect_name": effect_name, "median_a": NAN, "median_b": NAN,
            "mean_difference": NAN, "median_difference": NAN, "median_ci_low": NAN, "median_ci_high": NAN,
            "median_ci_nominal_coverage": NAN, "method": "", "note": ""}


def holm(p_values):
    valid = sorted((i for i, p in enumerate(p_values) if math.isfinite(p)), key=lambda i: p_values[i])
    adjusted = [NAN] * len(p_values)
    previous = 0.0
    for rank, i in enumerate(valid):
        previous = max(previous, min(1.0, (len(p_values) - rank) * p_values[i]))
        adjusted[i] = previous
    return adjusted


def rank_biserial(differences):
    nonzero = differences[differences != 0]
    if not len(nonzero):
        return NAN
    ranks = stats.rankdata(np.abs(nonzero))
    return float(np.sign(nonzero) @ ranks / ranks.sum())


def median_interval(values):
    """Central order-statistic interval for the population median (at least 95% nominal coverage)."""
    n = len(values)
    candidates = [(k, 1 - 2 * stats.binom.cdf(k, n, .5)) for k in range(n // 2)]
    valid = [(k, coverage) for k, coverage in candidates if coverage >= .95]
    if not valid:
        return NAN, NAN, NAN
    k, coverage = valid[-1]
    ordered = np.sort(values)
    return ordered[k], ordered[-k - 1], coverage


def wilcoxon_test(table, a, b, analysis):
    """Exact signed-rank null from all signs of the observed midranks, using subset-sum counts."""
    x, y = table.T
    difference = np.round(x - y, 10)
    n = len(difference)
    nonzero = difference[difference != 0]
    result = result_for(analysis, "Wilcoxon signed-rank", f"{a} minus {b}", n, "matched-pairs rank-biserial r")
    result.update(n_nonzero=len(nonzero), n_tied=n - len(nonzero), n_positive=int(sum(nonzero > 0)),
                  n_negative=int(sum(nonzero < 0)), method="exact sign flips; average ranks; zeros omitted from test")
    if n:
        low, high, coverage = median_interval(difference)
        result.update(median_a=np.median(x), median_b=np.median(y), mean_difference=difference.mean(),
                      median_difference=np.median(difference), median_ci_low=low, median_ci_high=high,
                      median_ci_nominal_coverage=coverage, effect_size=rank_biserial(difference))
    if n < 2 or not len(nonzero):
        result["note"] = "Test unavailable with fewer than two pairs or all zero paired differences."
        return result
    doubled_ranks = (2 * stats.rankdata(np.abs(nonzero))).astype(int)
    positive = sum(int(rank) for rank in doubled_ranks[nonzero > 0])
    total = int(doubled_ranks.sum())
    small_rank_sum = min(positive, total - positive)
    counts = [1]
    for rank in doubled_ranks:
        updated = counts + [0] * int(rank)
        for subtotal, count in enumerate(counts):
            updated[subtotal + rank] += count
        counts = updated
    extreme = sum(count for subtotal, count in enumerate(counts) if min(subtotal, total - subtotal) <= small_rank_sum)
    result.update(statistic=small_rank_sum / 2, p=extreme / (2 ** len(nonzero)))
    return result


def friedman_test(table, analysis):
    n = len(table)
    result = result_for(analysis, "Friedman", " / ".join(VERSIONS), n, "Kendall's W")
    result["df"] = 2
    if n < 2 or np.all(np.ptp(table, axis=1) == 0):
        result["note"] = "Test unavailable with fewer than two complete triplets or fully tied within-participant scores."
        return result
    ranks = (2 * stats.rankdata(np.round(table, 10), axis=1)).astype(int)
    observed = np.sum(ranks.sum(axis=0) ** 2)
    order = np.array(list(itertools.permutations(range(3))))
    by_order = ranks[:, order]
    exact = n <= 6
    if exact:
        draws = np.array(list(itertools.product(range(6), repeat=n)))
    else:
        draws = np.random.default_rng(SEED).integers(0, 6, size=(RESAMPLES, n))
    totals = by_order[np.arange(n), draws].sum(axis=1)
    extreme = int(sum(np.sum(totals ** 2, axis=1) >= observed))
    p = extreme / len(draws) if exact else (extreme + 1) / (len(draws) + 1)
    statistic = stats.friedmanchisquare(*np.round(table, 10).T).statistic
    result.update(statistic=statistic, p=p, effect_size=statistic / (2 * n),
                  method="exact within-session permutations" if exact else f"{RESAMPLES} within-session permutations, seed {SEED}")
    return result


def omnibus_and_pairs(blocks, measure, analysis, central=False):
    results = [friedman_test(by_participant(blocks, measure), analysis)]
    paired = [wilcoxon_test(by_participant(blocks, measure, pair), *pair, analysis) for pair in PAIRS]
    family = paired[1:] if central else paired
    for row, adjusted in zip(family, holm([result["p"] for result in family])):
        row["p_holm"] = adjusted
    if central:
        paired[0]["note"] = "Prespecified central contrast. " + paired[0]["note"]
    return results + paired


def spearman_test(rows, outcome, version):
    analysis = "RQ1.2 exploratory"
    result = result_for(analysis, "Spearman", f"full_solution_share vs {outcome} ({version})", len(rows), "Spearman rho")
    x, y = (np.array([row[key] for row in rows]) for key in ("full_solution_share", outcome))
    if len(rows) < 3 or len(set(x)) < 2 or len(set(y)) < 2:
        result["note"] = "Association unavailable with fewer than three observations or a constant variable."
        return result
    x, y = stats.rankdata(x), stats.rankdata(y)
    x, y = x - x.mean(), y - y.mean()
    norm = np.linalg.norm(x) * np.linalg.norm(y)
    rho = float(x @ y / norm)
    permuted = stats.permutation_test(
        (x,), lambda sample, axis: np.abs(np.sum(sample * y, axis=axis)), permutation_type="pairings",
        alternative="greater", n_resamples=math.inf if len(rows) <= 8 else RESAMPLES, batch=2_000,
        rng=np.random.default_rng(SEED),
    )
    result.update(statistic=rho, p=permuted.pvalue, effect_size=rho,
                  method="exact permutation of midranks" if len(rows) <= 8 else f"{RESAMPLES} permutations, seed {SEED}")
    return result


def exposure_analysis(blocks):
    unavailable = result_for("RQ1.2 exploratory", "Unavailable", "full_solution_share vs learning_gain (answer_first)",
                             0, "")
    unavailable["note"] = ("Answer-first has no gradual escalation. Its exposure is described by condition; "
                           "the progressive-hint association is structurally inapplicable.")
    results = [unavailable]
    for version in ("system", "learner"):
        rows = [b for b in blocks if b["version"] == version and math.isfinite(b["full_solution_share"])
                and math.isfinite(b["learning_gain"])]
        results.extend(spearman_test(rows, outcome, version) for outcome in ("learning_gain", "pre_score"))
        adjusted = result_for("RQ1.2 exploratory", "OLS descriptive", f"post_score vs exposure adjusted for pre_score and topic ({version})",
                              len(rows), "percentage points per 100 pp more exposure")
        topics = sorted({row["subtopic"] for row in rows})
        design = np.array([[1, row["full_solution_share"], row["pre_score"],
                            *(int(row["subtopic"] == t) for t in topics[1:])] for row in rows])
        if rows and len(rows) > design.shape[1] and np.linalg.matrix_rank(design) == design.shape[1]:
            coefficients, *_ = np.linalg.lstsq(design, [row["post_score"] for row in rows], rcond=None)
            adjusted["effect_size"] = coefficients[1]
            adjusted["note"] = "Descriptive sensitivity to measured baseline ability and topic. Self-selected exposure."
        else:
            adjusted["note"] = "Adjustment unavailable with insufficient observations or a rank-deficient design."
        results.append(adjusted)
    return results


def run_tests(blocks):
    flagged = {b["session_key"] for b in blocks if any(b[flag] for flag in FLAGS)}
    pair = CENTRAL_PAIR
    return [
        *omnibus_and_pairs(blocks, "learning_gain", "RQ1 learning gain", central=True),
        wilcoxon_test(by_participant(blocks, "matched_learning_gain", pair), *pair, "RQ1 secondary matched post1"),
        wilcoxon_test(by_participant([b for b in blocks if b["session_key"] not in flagged], "learning_gain", pair),
                      *pair, "RQ1 sensitivity without flagged sessions"),
        *exposure_analysis(blocks),
        *omnibus_and_pairs(blocks, "gap", "RQ2 signed calibration gap"),
        *omnibus_and_pairs(blocks, "perceived_control", "Perceived control"),
        wilcoxon_test(by_participant(blocks, "manip_check", pair), *pair, "Manipulation check"),
    ]


def paired_rows(blocks):
    keys = sorted({b["session_key"] for b in blocks})
    codes = {b["session_key"]: b["participant_code"] for b in blocks}
    rows = []
    for measure in ("learning_gain", "matched_learning_gain", "gap", "perceived_control", "manip_check"):
        data = participant_values(blocks, measure)
        for key in keys:
            values = data.get(key, {})
            rows.append({"session_key": key, "participant_code": codes[key], "measure": measure,
                         **{v: values.get(v) for v in VERSIONS},
                         "system_minus_learner": values["system"] - values["learner"] if all(v in values for v in CENTRAL_PAIR) else None})
    return rows


def counts_by_assignment(flow, blocks):
    counts = Counter()
    for row in flow:
        group = row["disposition"]
        counts[group, "order_rotation", f"{row['order_letter']}/{row['rotation']}", ""] += 1
    for row in blocks:
        counts["included", "condition_topic", row["version"], row["subtopic"]] += 1
        counts["included", "condition_period", row["version"], row["block_index"]] += 1
    return [{"disposition": group, "dimension": dim, "level": a, "other_level": b, "n": n}
            for (group, dim, a, b), n in counts.items()]


def phase_quality(blocks):
    output = []
    for version, topic, role in itertools.product(VERSIONS, TOPICS, PHASES):
        rows = [row for row in blocks if row["version"] == version and row["subtopic"] == topic]
        scores = [row[f"{role}_score"] for row in rows if math.isfinite(row[f"{role}_score"])]
        output.append({"version": version, "subtopic": topic, "phase": role, "assigned_blocks": len(rows),
                       "scored_blocks": len(scores), "floor_blocks": scores.count(0), "ceiling_blocks": scores.count(100),
                       "expected_attempts": sum(int(row[f"{role}_expected"]) for row in rows),
                       "submitted_attempts": sum(int(row[f"{role}_submitted"]) for row in rows),
                       "timeout_attempts": sum(int(row[f"{role}_timeout_count"]) for row in rows),
                       "review_attempts": sum(int(row[f"{role}_review_count"]) for row in rows)})
    return output



def form_quality(blocks):
    rows = []
    for version, topic, form in itertools.product(VERSIONS, TOPICS, ("pre", "post1", "post2")):
        measure = f"{form}_score"
        assigned = [row for row in blocks if row["version"] == version and row["subtopic"] == topic]
        scores = [row[measure] for row in assigned if math.isfinite(row[measure])]
        rows.append({"version": version, "subtopic": topic, "form": form, "assigned": len(assigned), "scored": len(scores),
                     "mean": np.mean(scores) if scores else NAN, "median": np.median(scores) if scores else NAN,
                     "floor": scores.count(0), "ceiling": scores.count(100)})
    return rows


def figures(blocks, out, cohort):
    plots = [("learning_gain", "Learning gain (percentage points)"), ("gap", "Signed prediction gap (percentage points)"),
             ("perceived_control", "Perceived control (1–7)")]
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.5), constrained_layout=True)
    for ax, (measure, label) in zip(axes, plots):
        for values in participant_values(blocks, measure).values():
            ax.plot(range(3), [values.get(v, NAN) for v in VERSIONS], "o-", color="#315d76", alpha=.30)
        ax.set(xticks=range(3), xticklabels=VERSION_LABELS, ylabel=label)
        ax.grid(axis="y", alpha=.22)
        if measure in {"learning_gain", "gap"}:
            ax.axhline(0, color="#555555", lw=.8)
    fig.suptitle(f"Participant outcomes ({cohort} cohort)")
    fig.savefig(out / "participant_outcomes.png", dpi=140)
    plt.close(fig)


def format_value(value):
    return f"{value:.3g}" if isinstance(value, (int, float, np.number)) and math.isfinite(value) else "—"


def write_report(path, cohort, completeness, blocks, flow, results, descriptives):
    lines = [f"# Tutor study analysis ({cohort}, {completeness})", ""]
    if cohort == "synthetic":
        lines += ["**Simulated data. All measurements and effects are invented.**", ""]
    lines += [f"{len({b['session_key'] for b in blocks})} sessions and {len(blocks)} block records in this run.",
              "`session_flow.csv` lists protocol, cohort, completion status, flags and disposition for every session.",
              "`participant_blocks.csv`, `participant_pairs.csv`, `assignment_counts.csv`, `phase_quality.csv` and `form_quality.csv` support review of individual results, assignment balance, timeouts and scoring flags.", "",
              "## Cohort flow", ""]
    def escape(text):
        return str(text).replace("|", "\\|").replace("\n", " ")

    lines.extend(f"- {escape(reason)} ({n})" for reason, n in Counter(r["disposition"] for r in flow).items())
    lines += ["", "## Comparisons", "",
              "| Analysis | Comparison | N | Effect (scale) | Median paired difference [≥95% CI] | p | Holm p |",
              "|---|---|---:|---|---|---:|---:|"]
    for result in results:
        effect = f"{format_value(result['effect_size'])} ({result['effect_name']})" if result["effect_name"] else "—"
        interval = ""
        if math.isfinite(result["median_ci_low"]):
            interval = f" [{format_value(result['median_ci_low'])}, {format_value(result['median_ci_high'])}]"
        cells = [result["analysis"], result["comparison"], result["n"], effect,
                 format_value(result["median_difference"]) + interval, format_value(result["p"]), format_value(result["p_holm"])]
        lines.append("| " + " | ".join(map(escape, cells)) + " |")
    lines += ["", "Signed-rank contrasts are first condition minus second. Midranks handle tied absolute differences. "
              "Zeros count towards pair N and the median interval. Six observations are needed for finite central 95% median bounds. "
              "Friedman requires three observed conditions. Each pair uses its own available pairs within the selected cohort.", "",
              "The system–learner RQ1 contrast is prespecified. Its two answer-first contrasts form a secondary Holm family. "
              "RQ2 and perceived choice each have their own three-comparison Holm family. Omnibus and sensitivity results are reported separately. "
              "Use effect magnitudes, uncertainty, missingness and the task audit when interpreting the results.", "",
              "The signed-rank null assumes symmetric paired differences. Permutation models assume independent participants "
              "and exchangeability under their respective nulls. "
              "The within-participant permutations do not reconstruct the allocation schedule. Topic, period, carryover and selective completion can limit interpretation.", "",
              "RQ1.2 is exploratory. Levels 0%, 50% and 100% reflect zero, one or two training problems with level 4 shown. "
              "The baseline association and adjusted post-test slope examine measured prior ability. Coarse baseline scores and self-selection limit interpretation.", "",
              "## Absolute calibration error (descriptive)", "",
              "| Condition | N | Mean (pp) | Median (pp) |", "|---|---:|---:|---:|"]
    for row in descriptives:
        if row["measure"] == "absolute_gap":
            lines.append(f"| {row['version']} | {row['n']} | {format_value(row['mean'])} | {format_value(row['median'])} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=HERE / "data")
    parser.add_argument("--out", type=Path, default=HERE / "output")
    parser.add_argument("--cohort", choices=("real", "pilot", "synthetic"), default="real")
    parser.add_argument("--completeness", choices=("complete", "incomplete"), default="complete")
    args = parser.parse_args(argv)
    try:
        blocks, flow = load_data(args.data, args.cohort, args.completeness)
    except (OSError, ValueError) as error:
        print(f"Cannot analyse export. {error}", file=sys.stderr)
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "session_flow.csv", flow)
    write_csv(args.out / "assignment_counts.csv", counts_by_assignment(flow, blocks))
    if not blocks:
        print("No eligible blocks. See session_flow.csv for exclusions.", file=sys.stderr)
        return 1
    descriptives = describe(blocks)
    results = run_tests(blocks)
    write_csv(args.out / "descriptives.csv", descriptives)
    write_csv(args.out / "tests.csv", results)
    write_csv(args.out / "participant_blocks.csv", blocks)
    write_csv(args.out / "participant_pairs.csv", paired_rows(blocks))
    write_csv(args.out / "phase_quality.csv", phase_quality(blocks))
    write_csv(args.out / "form_quality.csv", form_quality(blocks))
    figures(blocks, args.out, args.cohort)
    write_report(args.out / "report.md", args.cohort, args.completeness, blocks, flow, results, descriptives)
    print(f"Analysed {len({b['session_key'] for b in blocks})} {args.cohort} sessions. Output in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
