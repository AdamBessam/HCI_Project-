"""Step-level error table (R16): which of the four steps succeed, by topic, unaided form and condition.

Usage:
    python analysis/step_errors.py --dump /restricted/study/dump.json --out step_errors.csv
           [--judgments /restricted/resolved/results_PRIVATE.json]

Without --judgments the automatic step results are used. With the resolved adjudication bundle, the
adjudicated step decisions replace them where available (column `source`).
Output: one row per topic x form x condition with n and the share of attempts crediting steps 1-4.
"""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

TOPIC_PREFIXES = {"lp": "loops", "ls": "lists", "st": "strings",  # since 16 Dec 2026
                  "tp": "two_pointers", "sw": "sliding_window", "ps": "prefix_sums"}  # earlier builds


def adjudicated_steps(path):
    """attempt id -> four 0/1 decisions, from the private result bundle when it carries them."""
    if path is None:
        return {}
    return adjudicated_steps_from(json.loads(Path(path).read_text(encoding="utf-8")))


def adjudicated_steps_from(bundle):
    steps = {}
    for record in bundle.get("results", {}).values():
        decision = record.get("adjudicated_steps")
        # unresolved steps are "?": keep the automatic result for that attempt
        if decision and len(decision) == 4 and all(str(value) in ("0", "1") for value in decision):
            steps[record["attempt_id"]] = [int(value) for value in decision]
    return steps


def table(dump, judged=None):
    judged = judged or {}
    versions = {(b["session_key"], int(b["block_index"])): b["version"] for b in dump["blocks"]}
    cells = defaultdict(lambda: {"n": 0, "steps": [0, 0, 0, 0], "source": set()})
    for attempt in dump["attempts"]:
        if attempt.get("role") not in ("pre", "post") or not attempt.get("step_results"):
            continue
        version = versions.get((attempt["session_key"], int(attempt.get("block_index") or 0)))
        if version is None:
            continue
        form = "pre" if attempt["role"] == "pre" else ("post1" if attempt["problem_id"].endswith("post1") else "post2")
        steps = judged.get(attempt["id"])
        source = "adjudicated" if steps else "automatic"
        steps = steps or [int(bool(value)) for value in attempt["step_results"]]
        cell = cells[(TOPIC_PREFIXES[attempt["problem_id"][:2]], form, version)]
        cell["n"] += 1
        cell["steps"] = [a + b for a, b in zip(cell["steps"], steps)]
        cell["source"].add(source)
    rows = []
    for (topic, form, version), cell in sorted(cells.items()):
        rows.append({"topic": topic, "form": form, "condition": version, "n": cell["n"],
                     **{f"step_{i + 1}_share": round(cell["steps"][i] / cell["n"], 3) for i in range(4)},
                     "source": "+".join(sorted(cell["source"]))})
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dump", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--judgments", type=Path)
    args = parser.parse_args(argv)
    rows = table(json.loads(args.dump.read_text(encoding="utf-8")), adjudicated_steps(args.judgments))
    with args.out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]) if rows else ["topic"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} rows to {args.out}")


if __name__ == "__main__":
    main()
