"""Analyse one versioned cohort of the counterbalanced tutor study."""

import argparse
import csv
import itertools
import json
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
if __package__ in (None, ""):
    sys.path.insert(0, str(HERE.parent))

from analysis import interactive, mcq_diagnostics, mcq_release, release  # noqa: E402
from analysis.adjudicate import reviewed_attempts  # noqa: E402

PAPER_PROTOCOL = release.PAPER_PROTOCOL
MEASUREMENT_VERSION = release.MEASUREMENT_VERSION
VERSIONS = ("answer_first", "system", "learner")
VERSION_LABELS = ("Answer-first", "System", "Learner")
TOPICS = ("loops", "lists", "strings")  # beginner topics since 16 Dec 2026
LEGACY_TOPICS = ("two_pointers", "sliding_window", "prefix_sums")  # earlier builds
TOPIC_PREFIXES = {**dict(zip(TOPICS, ("lp", "ls", "st"))), **dict(zip(LEGACY_TOPICS, ("tp", "sw", "ps")))}


def topic_set(rows):
    """The topics of the build these blocks were recorded with."""
    return LEGACY_TOPICS if any(row["subtopic"] in LEGACY_TOPICS for row in rows) else TOPICS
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
PHASES = {"pre": 1, "train": 2, "post": 2}  # post: 2 before the 16 Dec 2026 amendment, 1 after (see post_forms)


def post_forms(row):
    """Number of post-test problems in this block: 1 (since the 16 Dec 2026 amendment) or 2 (earlier builds)."""
    count = int(row["post_expected"])
    if count not in (1, 2):
        raise ValueError("Invalid post phase aggregate or completeness")
    return count


def phase_size(row, role):
    return post_forms(row) if role == "post" else PHASES[role]
FLAGS = ("integrity_flag", "needs_review")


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
    for role in PHASES:
        expected = phase_size(row, role)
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
    forms = post_forms(row)
    if (row["post1_problem_id"] != f"{TOPIC_PREFIXES[row['subtopic']]}_post1"
            or any(math.isfinite(x) and x not in range(0, 101, 25) for x in (post1, post2))
            or (forms == 1 and math.isfinite(post2))
            or (math.isfinite(post) and not same_measure((post1 + post2) / 2 if forms == 2 else post1, post))):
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


def score_block(row, attempts, judgments=None):
    phase_attempts = defaultdict(list)
    for attempt in attempts:
        phase_attempts[attempt["role"]].append(attempt)
    scores = {}
    for role in PHASES:
        expected = phase_size(row, role)
        members = phase_attempts[role]
        if len(members) != int(row[f"{role}_submitted"]):
            raise ValueError(f"Raw {role} attempts disagree with block count")
        if not boolean(row[f"{role}_complete"]):
            continue
        suffixes = ("pre",) if role == "pre" else tuple(f"{role}{i}" for i in range(1, expected + 1))
        ids = {f"{TOPIC_PREFIXES[row['subtopic']]}_{suffix}" for suffix in suffixes}
        if len(members) != expected or {a["problem_id"] for a in members} != ids:
            raise ValueError(f"Raw {role} attempts disagree with complete block")
        automatic = {a["problem_id"]: a["score"] for a in members}
        if sum(automatic.values()) / expected != row[f"{role}_score"]:
            raise ValueError(f"Raw {role} scores disagree with block aggregate")
        if role == "post" and any(automatic[f"{TOPIC_PREFIXES[row['subtopic']]}_post{i}"] != number(row[f"post{i}_score"])
                                  for i in range(1, expected + 1)):
            raise ValueError("Raw post scores disagree with matched forms")
        scores[role] = {a["problem_id"]: judgments[a["id"]] if judgments is not None and role != "train" else a["score"]
                        for a in members}
    if judgments is not None:
        pre, = scores["pre"].values()
        post1 = scores["post"][row["post1_problem_id"]]
        if post_forms(row) == 2:
            post2 = scores["post"][f"{TOPIC_PREFIXES[row['subtopic']]}_post2"]
            post, solved = (post1 + post2) / 2, int(post1 == 100) + int(post2 == 100)
        else:
            post2, post, solved = NAN, post1, int(post1 == 100)
        gap = row["predicted"] - post
        row.update(pre_score=pre, post1_score=post1, post2_score=post2, post_score=post,
                   post_solved=solved, learning_gain=post-pre,
                   matched_learning_gain=post1-pre, gap=gap, absolute_gap=abs(gap))


def load_data(data_dir, origin="real", completeness="complete", *, manifest=None, exclude_other_releases=False,
              score_mode="automatic", judgments_file=None, exercises=None, positions=None):
    if score_mode not in ("automatic", "adjudicated"):
        raise ValueError("Unknown unaided scoring mode")
    if score_mode == "adjudicated" and judgments_file is None:
        raise ValueError("Adjudicated analysis requires resolved judgments")
    if judgments_file and completeness != "complete":
        raise ValueError("Analysis using adjudication requires complete experimental sessions")
    if manifest is None:
        if origin != "synthetic":
            raise ValueError("Select a frozen release with --release for recorded or pilot data")
        manifest = release.load_manifest()
    source = data_dir / "dump.json"
    dump = release.read_json(source)
    selected, release_flow = release.validate_cohort(dump, manifest, origin, exclude_other_releases=exclude_other_releases)
    if manifest["experiment"]["protocol_version"] in mcq_release.PROTOCOLS:
        if judgments_file or score_mode != "automatic":
            raise ValueError("The multiple-choice study uses objective scoring without adjudication.")
        blocks, flow = load_mcq_data(dump, selected, release_flow, completeness)
        rows = mcq_diagnostics.add_diagnostics(dump, blocks)
        if exercises is not None:
            exercises.extend(rows)
        if positions is not None and manifest["experiment"]["protocol_version"] == interactive.V3:
            from analysis.navigation import item_rows
            positions.extend(item_rows(dump, blocks))
        return blocks, flow
    review = (reviewed_attempts(judgments_file, source, manifest, origin, dump["attempts"], selected)
              if judgments_file else None)
    release_rows = {row["session_key"]: row for row in release_flow}
    grouped, attempts = defaultdict(list), defaultdict(list)
    for block in dump["blocks"]:
        grouped[block["session_key"]].append(block)
    for attempt in dump["attempts"]:
        attempts[attempt["session_key"]].append(attempt)

    included, flow = [], []
    for p in dump["participants"]:
        key = p["session_key"]
        rows = grouped[key]
        release_row = release_rows[key]
        status = release_row["release_status"]
        skipped = any(b.get("session_admin_skip_count", 0) > 0 for b in rows)
        complete = p.get("status") == "completed" and not skipped and len(rows) == 3 and all(b.get("block_complete") for b in rows)
        reason = status if status != "selected" else "included"
        checked = []
        if status == "selected":
            try:
                order_letter, rotation = p["order_letter"], p["rotation"]
                if order_letter not in tuple("ABCDEF") or type(rotation) is not int or rotation not in range(3):
                    raise ValueError("Unknown assigned order or rotation")
                order = tuple(itertools.permutations(VERSIONS))["ABCDEF".index(order_letter)]
                era = topic_set(rows)
                topics = era[rotation:] + era[:rotation]
                for raw in rows:
                    index = raw["block_index"]
                    if (index not in (1, 2, 3) or raw["version"] != order[index - 1] or raw["subtopic"] != topics[index - 1]
                            or raw["session_status"] != p["status"]
                            or any(raw[k] != p[k] for k in ("protocol_version", "is_pilot", "data_origin", "participant_code"))):
                        raise ValueError("Block metadata disagrees with the assigned session")
                    if raw["session_complete"] != complete:
                        raise ValueError("Session completeness conflicts with block export")
                    block = validated_block({field: "" if value is None else str(value) for field, value in raw.items()})
                    score_block(block, [a for a in attempts[key] if a["block_index"] == index])
                    checked.append(block)
                if len({b["block_index"] for b in checked}) != len(checked):
                    raise ValueError("Duplicate block index")
                if len({b["session_admin_skip_count"] for b in checked}) > 1:
                    raise ValueError("Session administrative skip counts disagree")
            except (KeyError, TypeError, ValueError) as error:
                reason = f"invalid_export: {error}"
            if reason == "included" and complete != (completeness == "complete"):
                reason = "other_completeness"
            if reason == "included" and not rows:
                reason = "no_started_blocks"
            if reason == "included" and review is not None:
                unaided = [a["id"] for a in attempts[key] if a["role"] in ("pre", "post")]
                forms = sum(1 + post_forms(b) for b in checked)  # 9 before the 16 Dec 2026 amendment, 6 after
                if len(unaided) != forms or any(attempt_id not in review for attempt_id in unaided):
                    reason = "missing_adjudication"
                elif any(review[attempt_id] is None for attempt_id in unaided):
                    reason = "unresolved_adjudication"
                elif score_mode == "adjudicated":
                    for block in checked:
                        score_block(block, [a for a in attempts[key] if a["block_index"] == int(block["block_index"])], review)
        flow.append({**release_row, "participant_code": p.get("participant_code"), "status": p.get("status"),
                     "block_rows": len(rows), "session_complete": complete, "admin_skip": skipped,
                     "integrity_flag": skipped or any(b.get("integrity_flag") for b in rows),
                     "needs_review": any(b.get("needs_review") for b in rows), "time_scale": p.get("time_scale"),
                     "order_letter": p.get("order_letter"), "rotation": p.get("rotation"), "disposition": reason})
        if reason == "included":
            for block in checked:
                block["unaided_score_source"] = score_mode
                block["training_score_source"] = "automatic"
            included.extend(checked)
    return included, flow


MCQ_MEASURES = tuple(measure for measure in MEASURES
                     if measure not in {"post1_score", "post2_score", "matched_learning_gain"}) + ("time_gain_s",)
MCQ_PAIRED = ("learning_gain", "time_gain_s", "gap", "absolute_gap", "perceived_control", "manip_check", "help_requests")


def load_mcq_data(dump, selected, release_flow, completeness):
    grouped = defaultdict(list)
    for row in dump["blocks"]:
        grouped[row["session_key"]].append(row)
    included, flow = [], []
    for release_row in release_flow:
        key = release_row["session_key"]
        blocks = grouped[key]
        complete = len(blocks) == 2 and all(row["session_complete"] for row in blocks)
        # A missing secondary response must not discard an otherwise usable pair of gains.
        paired = (len(blocks) == 2 and {row["version"] for row in blocks} == set(CENTRAL_PAIR)
                  and all(row["learning_gain"] is not None and row["session_status"] == "completed"
                          and not row["session_admin_skip_count"] for row in blocks))
        reason = release_row["release_status"]
        if key in selected:
            reason = "included" if paired == (completeness == "complete") else "other_completeness"
        flow.append({**release_row, "session_complete": complete, "paired_gains": paired, "disposition": reason,
                     "order_letter": blocks[0]["order_letter"] if blocks else None,
                     "rotation": blocks[0]["rotation"] if blocks else None})
        if reason == "included":
            included.extend({**row, **{m: NAN if row[m] is None else row[m] for m in MCQ_MEASURES}}
                            for row in blocks)
    return included, flow


def mcq_tests(blocks):
    measures = ("learning_gain", "time_gain_s", "gap", "perceived_control")
    rows = []
    for measure in measures:
        table = by_participant(blocks, measure, CENTRAL_PAIR)
        differences = table[:, 0] - table[:, 1]
        # Compare integer IMI sums and millisecond times before deciding whether the SD is zero.
        units = {"perceived_control": 7, "time_gain_s": 1000}.get(measure, 2)
        ticks = np.rint(differences * units)
        if np.allclose(ticks, differences * units, rtol=0, atol=1e-8):
            differences = ticks / units
        n = len(differences)
        estimate = float(differences.mean()) if n else NAN
        sd = float(differences.std(ddof=1)) if n > 1 else NAN
        row = dict(measure=measure, test="paired t", n=n, system_mean=table[:, 0].mean() if n else NAN,
                   learner_mean=table[:, 1].mean() if n else NAN, mean_difference=estimate, paired_sd=sd,
                   ci_low=NAN, ci_high=NAN, statistic=NAN, df=NAN, p=NAN, p_holm=NAN,
                   positive=None, negative=None, ties=None, note="")
        if n < 2:
            row["note"] = "Fewer than two pairs"
        elif np.ptp(differences) == 0:
            row.update(paired_sd=0, note="Constant paired difference, t test skipped")
        else:
            error = sd / math.sqrt(n)
            margin = stats.t.ppf(.975, n - 1) * error
            statistic = estimate / error
            row.update(ci_low=estimate - margin, ci_high=estimate + margin, statistic=statistic,
                       df=n - 1, p=2 * stats.t.sf(abs(statistic), n - 1))
        rows.append(row)
    secondary = rows[1:]
    adjusted = holm([row["p"] if math.isfinite(row["p"]) else 1.0 for row in secondary])
    for row, value in zip(secondary, adjusted):
        if math.isfinite(row["p"]):
            row["p_holm"] = value

    gains = by_participant(blocks, "learning_gain", CENTRAL_PAIR)
    positive = int(sum(gains[:, 0] > gains[:, 1]))
    negative = int(sum(gains[:, 0] < gains[:, 1]))
    nonzero = positive + negative
    sign = dict.fromkeys(rows[0])
    sign.update(measure="learning_gain", test="exact sign", n=nonzero, positive=positive, negative=negative,
                ties=len(gains) - nonzero, p=stats.binomtest(positive, nonzero, .5).pvalue if nonzero else NAN,
                note="Two-sided, excluding ties")
    return [*rows, sign]


def answered_timing(blocks):
    answered = [b for b in blocks if b["pre_omissions"] == b["post_omissions"] == 0]
    timing = by_participant(answered, "time_gain_s", CENTRAL_PAIR)
    return dict(n=len(timing), mean_difference=float(np.mean(timing[:, 0] - timing[:, 1])) if len(timing) else None)


def display_sensitivity(blocks, positions):
    """Descriptive only. Reaching every question may itself depend on assignment."""
    reached = Counter(r["session_key"] for r in positions
                      if r["group_trace"] == "linked" and r["display_evidence"] == "recorded")
    full = [b for b in blocks if reached[b["session_key"]] == 32]
    for name, sample in (("primary", blocks), ("all_displays_logged", full)):
        for measure in ("learning_gain", "time_gain_s"):
            table = by_participant(sample, measure, CENTRAL_PAIR)
            yield {"subset": name, "measure": measure, "n": len(table),
                   "mean_difference": float(np.mean(table[:, 0] - table[:, 1])) if len(table) else None}


def write_mcq_analysis(blocks, destination, cohort):
    write_csv(destination / "descriptives.csv", describe(blocks, MCQ_MEASURES, CENTRAL_PAIR))
    pairs = paired_rows(blocks, MCQ_PAIRED, CENTRAL_PAIR)
    write_csv(destination / "participant_pairs.csv", pairs)
    write_csv(destination / "answered_timing.csv", [answered_timing(blocks)])
    write_csv(destination / "allocation_sensitivity.csv", [mcq_diagnostics.allocation_check(blocks)])
    write_csv(destination / "period_summary.csv", list(mcq_diagnostics.period_summary(blocks)))
    if blocks[0]["protocol_version"] in interactive.COUNT_PROTOCOLS:
        write_csv(destination / "explanation_counts.csv", list(interactive.explanation_counts(blocks)))
    results = mcq_tests(blocks)
    write_csv(destination / "tests.csv", results)
    exposure = [spearman_test([row for row in blocks if row["version"] == version
                               and math.isfinite(row["full_solution_share"]) and math.isfinite(row["learning_gain"])],
                              "learning_gain", version) for version in CENTRAL_PAIR]
    write_csv(destination / "exposure.csv", exposure)
    quality = Counter((row["subtopic"], phase, row[f"{phase}_form"],
                       row[f"{phase}_complete"], row[f"{phase}_timeout_count"])
                      for row in blocks for phase in ("pre", "post"))
    write_csv(destination / "form_quality.csv",
              [{"domain": d, "phase": p, "form": f, "complete": c, "timeout_pages": t, "blocks": n}
               for (d, p, f, c, t), n in quality.items()])
    (destination / "report.md").write_text(
        f"# Two-domain tutor study ({cohort})\n\n"
        + ("" if cohort == "real" else "Pipeline check only. Do not interpret these tests as study findings.\n\n")
        + "Scores are percentages of items correct. Learning gain is post minus pre, in percentage points. "
        "Time gain is pre minus post, in seconds, summed over the two submitted pages. "
        "It includes pages submitted at the time limit. See form_quality.csv for timeout counts. "
        "Signed calibration is predicted minus actual post-test percentage.\n\n"
        "Paired effects use system minus learner. The primary two-sided paired t-test uses α = .05. "
        "The exact sign test excludes ties. The three secondary tests use Holm adjustment with a placeholder "
        "of 1 for skipped tests. All confidence intervals are unadjusted 95% intervals. "
        "See tests.csv for the paired estimates, sample sizes and test results. "
        "answered_timing.csv uses pairs with all 32 answers, including filled timeouts. "
        "allocation_sensitivity.csv estimates the balanced gain contrast when the design supports it. "
        "exercise_help.csv records accepted reveals. Sequential access requires extra requests to reach level 4. "
        "Reference opening and closing events indicate visibility. They cannot establish reading time. "
        "Full-solution exposure is participant-selected, so its association with gain is descriptive.\n",
        encoding="utf-8",
    )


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


def describe(blocks, measures=MEASURES, versions=VERSIONS):
    rows = []
    for measure, version in itertools.product(measures, versions):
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


# Decision R18: which learning gain is primary. "mean_post" (paper §2.6): mean of both post-tests minus the
# pre-test. "post1": post-test 1 minus the pre-test, with the mean of both post-tests as the secondary measure.
PRIMARY_GAINS = {"mean_post": ("learning_gain", "matched_learning_gain", "RQ1 secondary matched post1"),
                 "post1": ("matched_learning_gain", "learning_gain", "RQ1 secondary mean of both post-tests")}


def run_tests(blocks, primary_gain="mean_post"):
    flagged = {b["session_key"] for b in blocks if any(b[flag] for flag in FLAGS)}
    pair = CENTRAL_PAIR
    primary, secondary, secondary_label = PRIMARY_GAINS[primary_gain]
    return [
        *omnibus_and_pairs(blocks, primary, "RQ1 learning gain", central=True),
        wilcoxon_test(by_participant(blocks, secondary, pair), *pair, secondary_label),
        wilcoxon_test(by_participant([b for b in blocks if b["session_key"] not in flagged], primary, pair),
                      *pair, "RQ1 sensitivity without flagged sessions"),
        *exposure_analysis(blocks),
        *omnibus_and_pairs(blocks, "gap", "RQ2 signed calibration gap"),
        *omnibus_and_pairs(blocks, "perceived_control", "Perceived control"),
        wilcoxon_test(by_participant(blocks, "manip_check", pair), *pair, "Manipulation check"),
    ]


def paired_rows(blocks, measures=("learning_gain", "matched_learning_gain", "gap", "perceived_control", "manip_check"),
                versions=VERSIONS):
    keys = sorted({b["session_key"] for b in blocks})
    codes = {b["session_key"]: b["participant_code"] for b in blocks}
    rows = []
    for measure in measures:
        data = participant_values(blocks, measure)
        for key in keys:
            values = data.get(key, {})
            rows.append({"session_key": key, "participant_code": codes[key], "measure": measure,
                         **{v: values.get(v) for v in versions},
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
        if row.get("pre_form"):
            counts["included", "domain_pre_form", row["subtopic"], row["pre_form"]] += 1
    return [{"disposition": group, "dimension": dim, "level": a, "other_level": b, "n": n}
            for (group, dim, a, b), n in counts.items()]


def phase_quality(blocks):
    output = []
    for version, topic, role in itertools.product(VERSIONS, topic_set(blocks), PHASES):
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
    for version, topic, form in itertools.product(VERSIONS, topic_set(blocks), ("pre", "post1", "post2")):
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


def write_report(path, cohort, completeness, blocks, flow, results, descriptives, run):
    lines = [f"# Tutor study analysis ({cohort}, {completeness}, {run['unaided_score_source']} unaided scores)", "",
             f"Release `{run['release_id']}`. Training scores are automatic. Run inputs are fingerprinted in `run.json`.", ""]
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
    parser.add_argument("--data", type=Path, default=HERE / "data", help="directory containing one frozen dump.json")
    parser.add_argument("--out", type=Path, default=HERE / "output", help="new output directory")
    parser.add_argument("--cohort", choices=("real", "pilot", "synthetic"), default="real")
    parser.add_argument("--completeness", choices=("complete", "incomplete"), default="complete")
    parser.add_argument("--release", type=Path, help="frozen release manifest, required for recorded and pilot runs")
    parser.add_argument("--exclude-other-releases", action="store_true", help="select this release from a mixed dump and report exclusions")
    parser.add_argument("--score-mode", choices=("automatic", "adjudicated"), default="automatic")
    parser.add_argument("--primary-gain", choices=tuple(PRIMARY_GAINS), default="mean_post",
                        help="primary learning gain (decision R18): mean of both post-tests (paper) or post-test 1 only")
    parser.add_argument("--judgments", type=Path, help="private resolved result bundle, or restrict automatic comparison to its paired sample")
    args = parser.parse_args(argv)
    if args.release is None and (args.cohort != "synthetic" or args.exclude_other_releases):
        parser.error("--release is required for this cohort or explicit release selection")
    try:
        manifest = release.load_manifest(args.release or release.CANDIDATE)
        args.out.mkdir(mode=0o700, parents=True)
        exercises, positions = [], []
        blocks, flow = load_data(args.data, args.cohort, args.completeness, manifest=manifest,
                                 exclude_other_releases=args.exclude_other_releases, score_mode=args.score_mode,
                                 judgments_file=args.judgments, exercises=exercises, positions=positions)
    except release.ReleaseError as error:
        write_csv(args.out / "session_flow.csv", error.flow)
        print(f"Cannot analyse export. {error}", file=sys.stderr)
        return 1
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"Cannot analyse export. {error}", file=sys.stderr)
        return 1
    write_csv(args.out / "session_flow.csv", flow)
    write_csv(args.out / "assignment_counts.csv", counts_by_assignment(flow, blocks))
    if not blocks:
        print("No eligible blocks. See session_flow.csv for exclusions.", file=sys.stderr)
        return 1
    mcq = manifest["experiment"]["protocol_version"] in mcq_release.PROTOCOLS
    if mcq and args.primary_gain != "mean_post":
        parser.error("The multiple-choice study uses the full eight-item post-test.")
    run = {"release_id": release.canonical_hash(manifest), "source_sha256": release.digest(args.data / "dump.json"),
           "judgments_sha256": release.digest(args.judgments) if args.judgments else None,
           "cohort": args.cohort, "completeness": args.completeness, "excluded_other_releases": args.exclude_other_releases,
           "unaided_score_source": args.score_mode, "training_score_source": "automatic",
           "primary_learning_gain": args.primary_gain,
           "scorer_version": manifest["experiment"]["build"]["scoring_implementation"], "rubric": manifest["rubric"],
           "analysis_files_sha256": {name: release.digest(HERE / name) for name in (
               "analyze.py", "release.py", "adjudicate.py", "mcq_release.py", "mcq_diagnostics.py", "interactive.py", "visual.py", "navigation.py")}}
    (args.out / "run.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    if mcq:
        if positions:
            write_csv(args.out / "assessment_positions.csv", positions)
            if args.completeness == "complete":
                write_csv(args.out / "display_sensitivity.csv", list(display_sensitivity(blocks, positions)))
        write_csv(args.out / "exercise_help.csv", exercises)
        write_csv(args.out / "participant_blocks.csv", blocks)
        if args.completeness == "complete":
            write_mcq_analysis(blocks, args.out, args.cohort)
        print(f"Analysed {len({b['session_key'] for b in blocks})} multiple-choice sessions. Output in {args.out}")
        return 0
    descriptives = describe(blocks)
    results = run_tests(blocks, args.primary_gain)
    write_csv(args.out / "descriptives.csv", descriptives)
    write_csv(args.out / "tests.csv", results)
    write_csv(args.out / "participant_blocks.csv", blocks)
    write_csv(args.out / "participant_pairs.csv", paired_rows(blocks))
    write_csv(args.out / "phase_quality.csv", phase_quality(blocks))
    write_csv(args.out / "form_quality.csv", form_quality(blocks))
    figures(blocks, args.out, f"{args.cohort}, {args.score_mode} unaided")
    write_report(args.out / "report.md", args.cohort, args.completeness, blocks, flow, results, descriptives, run)
    print(f"Analysed {len({b['session_key'] for b in blocks})} {args.cohort} sessions with {args.score_mode} unaided scores. Output in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
