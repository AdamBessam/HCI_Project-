"""Descriptive checks on one reconciled two-domain export."""

from collections import defaultdict

import numpy as np
from scipy import stats

from analysis import interactive


def exercise_rows(attempts, events, blocks):
    by_step = defaultdict(list)
    for event in events:
        if event["type"] in ("help_requested", "hint_revisited"):
            by_step[event["session_key"], event["step_index"]].append(event)
    for attempt in attempts:
        key = attempt["session_key"], attempt["block_index"]
        if key not in blocks or attempt["role"] != "train":
            continue
        block = blocks[key]
        actions = sorted(by_step[key[0], attempt["step_index"]], key=lambda event: event["id"])
        reveals = [event for event in actions if event["type"] == "help_requested"]
        levels = [event["payload"].get("level_shown") for event in reveals]
        start, end = attempt["started_at_ms"], attempt["submitted_at_ms"]
        times = [e["ts_server"] for e in reveals]
        valid = (block["help_log_valid"] and all(type(level) is int and 1 <= level <= 4 for level in levels)
                 and times == sorted(times) and all(start <= t <= end for t in times))
        solution = reveals[levels.index(4)] if 4 in levels else None
        yield dict(session_key=key[0], block_index=key[1], version=block["version"],
                   domain=block["subtopic"], exercise=attempt["problem_id"], reason=attempt["submit_reason"],
                   valid=valid, any_reveal=bool(levels) if valid else None,
                   requests=len(reveals) if valid else None,
                   unique_reveals=len(set(levels)) if valid else None,
                   levels="|".join(map(str, levels)) if valid else None,
                   highest=max(levels, default=0) if valid else None,
                   revisits=len(actions) - len(reveals) if valid else None,
                   first_s=(reveals[0]["ts_server"] - start) / 1000 if valid and reveals else None,
                   solution_revealed=bool(solution) if valid else None,
                   direct_solution=levels[:1] == [4] if valid and block["version"] == "learner" else None,
                   solution_to_end_s=(end - solution["ts_server"]) / 1000 if valid and solution else None)


def allocation_check(blocks):
    pairs = defaultdict(dict)
    for block in blocks:
        pairs[block["session_key"]][block["version"]] = block
    domains = sorted({block["subtopic"] for block in blocks})
    design, gains = [], []
    for pair in pairs.values():
        if len(pair) != 2:
            continue
        system, learner = pair["system"], pair["learner"]
        if not all(np.isfinite(row["learning_gain"]) for row in pair.values()):
            continue
        by_domain = {row["subtopic"]: row for row in pair.values()}
        if len(domains) != 2 or set(by_domain) != set(domains):
            raise ValueError("Expected the same two domains in each pair")
        direction = [1 if by_domain[d]["pre_form"] == "X" else -1 for d in domains]
        topic = 1 if system["subtopic"] == domains[0] else -1
        period = 1 if system["block_index"] == 1 else -1
        design.append([1, topic, period, topic * direction[0], -topic * direction[1]])
        gains.append(system["learning_gain"] - learner["learning_gain"])
    n = len(gains)
    result = dict(n=n, estimate=None, ci_low=None, ci_high=None, note="")
    if n < 16:
        return dict(result, note="Fewer than 16 usable pairs")
    x = np.asarray(design)
    if np.linalg.matrix_rank(x) < 5:
        return dict(result, note="Allocation terms are linearly dependent")
    beta = np.linalg.lstsq(x, gains, rcond=None)[0]
    residual = gains - x @ beta
    if np.allclose(residual, 0, atol=1e-10):
        return dict(result, estimate=beta[0], note="No residual variation")
    variance = residual @ residual / (n - 5)
    margin = stats.t.ppf(.975, n - 5) * np.sqrt(variance * np.linalg.inv(x.T @ x)[0, 0])
    return dict(result, estimate=beta[0], ci_low=beta[0] - margin, ci_high=beta[0] + margin)


def add_diagnostics(dump, included):
    interactive.add_context(included, dump["step_responses"])
    blocks = {(b["session_key"], b["block_index"]): b for b in included}
    if any(b["protocol_version"] == interactive.V3 for b in included):
        from analysis.visual import add_visibility
        add_visibility(dump, blocks)
    items = defaultdict(list)
    for item in dump["quiz_items"]:
        items[item["session_key"], item["block_index"], item["role"]].append(item)
    for key, block in blocks.items():
        for phase in ("pre", "post"):
            answers = items[key[0], key[1], phase]
            block[f"{phase}_omissions"] = sum(i["option_id"] == "" for i in answers) if len(answers) == 8 else None
    return list(exercise_rows(dump["attempts"], dump["events"], blocks))


def period_summary(blocks):
    groups = defaultdict(list)
    for block in blocks:
        groups[block["subtopic"], block["block_index"], block["version"]].append(block)
    for (topic, period, tutor), rows in sorted(groups.items()):
        yield dict(domain=topic, period=period, version=tutor, n=len(rows),
                   pre_mean=np.mean([b["pre_score"] for b in rows]),
                   post_mean=np.mean([b["post_score"] for b in rows]),
                   gain_mean=np.mean([b["learning_gain"] for b in rows]),
                   pre_perfect=sum(b["pre_score"] == 100 for b in rows),
                   post_perfect=sum(b["post_score"] == 100 for b in rows),
                   pre_zero=sum(b["pre_score"] == 0 for b in rows),
                   post_zero=sum(b["post_score"] == 0 for b in rows),
                   pre_blanks=sum(b["pre_omissions"] for b in rows),
                   post_blanks=sum(b["post_omissions"] for b in rows),
                   pre_timeouts=sum(b["pre_timeout_count"] for b in rows),
                   post_timeouts=sum(b["post_timeout_count"] for b in rows))
