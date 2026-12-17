"""Check the pilot acceptance gates (R02) on one frozen pilot export.

Usage:
    python analysis/pilot_gates.py --dump /restricted/pilot/dump.json [--max-minutes 75]

Gates (a gate marked REVIEW is a reason to discuss before freezing, not an automatic rejection):
  1. Timeouts:   no problem times out in more than half of its exposures.
  2. Floor/ceiling: within each topic, at most half of the pre, post1 and post2 scores sit at 0 or at 100.
  3. Duration:   every completed session finishes within --max-minutes.
  4. Manipulation: the manipulation check is higher for learner than for system for most pilots.
Pilots are few, so these are descriptive checks, never significance tests.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

TOPIC_PREFIXES = {"lp": "loops", "ls": "lists", "st": "strings",  # since 16 Dec 2026
                  "tp": "two_pointers", "sw": "sliding_window", "ps": "prefix_sums"}  # earlier builds


def form(attempt):
    """'pre', 'post1' or 'post2' for an unaided attempt, else None."""
    if attempt.get("role") == "pre":
        return "pre"
    if attempt.get("role") == "post":
        return "post1" if attempt["problem_id"].endswith("post1") else "post2"
    return None


def gates(dump, max_minutes=75.0):
    attempts = [a for a in dump["attempts"] if a.get("role") in ("pre", "train", "post")]
    results = []

    exposures, timeouts = defaultdict(int), defaultdict(int)
    for attempt in attempts:
        exposures[attempt["problem_id"]] += 1
        timeouts[attempt["problem_id"]] += attempt.get("submit_reason") == "timeout"
    worst = sorted(((timeouts[p] / exposures[p], p) for p in exposures), reverse=True)
    failing = [f"{p} {timeouts[p]}/{exposures[p]}" for share, p in worst if share > 0.5]
    has_reason = any("submit_reason" in a for a in attempts)
    results.append(("1. Timeouts", "REVIEW" if failing else ("PASS" if has_reason else "N/A"),
                    ", ".join(failing) if failing else ("no problem above half" if has_reason else "export has no submit_reason")))

    extremes = defaultdict(lambda: [0, 0])
    for attempt in attempts:
        name = form(attempt)
        if name is None or attempt.get("score") is None:
            continue
        key = (TOPIC_PREFIXES[attempt["problem_id"][:2]], name)
        extremes[key][0] += attempt["score"] in (0, 100)
        extremes[key][1] += 1
    heavy = [f"{topic}/{name} {n}/{total}" for (topic, name), (n, total) in sorted(extremes.items()) if n * 2 > total]
    results.append(("2. Floor/ceiling", "REVIEW" if heavy else "PASS",
                    ", ".join(heavy) if heavy else "at most half at 0 or 100 in every topic and form"))

    long_sessions, durations = [], []
    for participant in dump["participants"]:
        start, end = participant.get("started_at_ms"), participant.get("completed_at_ms")
        if start and end:
            minutes = (end - start) / 60000
            durations.append(minutes)
            if minutes > max_minutes:
                long_sessions.append(f"{participant['participant_code']} {minutes:.0f} min")
    detail = ", ".join(long_sessions) if long_sessions else (
        f"longest {max(durations):.0f} min" if durations else "no completed session")
    results.append(("3. Duration", "REVIEW" if long_sessions else ("PASS" if durations else "N/A"), detail))

    by_session = defaultdict(dict)
    for block in dump["blocks"]:
        if block.get("manip_check") not in (None, ""):
            by_session[block["session_key"]][block["version"]] = float(block["manip_check"])
    pairs = [(v["learner"], v["system"]) for v in by_session.values() if {"learner", "system"} <= v.keys()]
    higher = sum(learner > system for learner, system in pairs)
    results.append(("4. Manipulation check", "PASS" if pairs and higher * 2 > len(pairs) else ("REVIEW" if pairs else "N/A"),
                    f"learner > system for {higher} of {len(pairs)} pilots" if pairs else "no paired answers"))
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dump", type=Path, required=True)
    parser.add_argument("--max-minutes", type=float, default=75.0)
    args = parser.parse_args(argv)
    rows = gates(json.loads(args.dump.read_text(encoding="utf-8")), args.max_minutes)
    print("| Gate | Result | Detail |\n|---|---|---|")
    for name, result, detail in rows:
        print(f"| {name} | {result} | {detail} |")


if __name__ == "__main__":
    main()
