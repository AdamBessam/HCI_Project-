"""Model-based sensitivity analysis of the learning gain (R15). numpy only (no pandas, no statsmodels).

Usage:
    python analysis/model_sensitivity.py --dump /restricted/study/dump.json [--resamples 2000] [--seed 20261215]

Each unaided pre-test and post-test problem is one observation (score 0-100). The model is
    score ~ participant + topic + period + post + condition + condition x post
fitted by least squares with one intercept per participant (fixed effects), learner as the reference
condition. The coefficient of system x post estimates (system gain - learner gain) in percentage points,
using all observations and adjusting for topic and block position. The 95% interval resamples whole
participants (cluster bootstrap). Only blocks marked complete are used. This is a sensitivity analysis next
to the pre-registered signed-rank test, not a replacement for it.
"""

import argparse
import json
from pathlib import Path

import numpy as np

CONDITIONS = ("answer_first", "system", "learner")  # learner is the reference


def observations(dump):
    blocks = {(b["session_key"], int(b["block_index"])): b for b in dump["blocks"]
              if b.get("block_complete") in (True, "True", "true", 1)}
    rows = []
    for attempt in dump["attempts"]:
        block = blocks.get((attempt["session_key"], int(attempt.get("block_index") or 0)))
        if block is None or attempt.get("role") not in ("pre", "post") or attempt.get("score") is None:
            continue
        rows.append({"session": attempt["session_key"], "topic": block["subtopic"], "period": int(block["block_index"]),
                     "post": attempt["role"] == "post", "condition": block["version"], "score": float(attempt["score"])})
    return rows


def design(rows):
    sessions = sorted({r["session"] for r in rows})
    topics = sorted({r["topic"] for r in rows})
    periods = sorted({r["period"] for r in rows})
    names = ([f"participant {s[:8]}" for s in sessions] + [f"topic {t}" for t in topics[1:]]
             + [f"period {p}" for p in periods[1:]] + ["post"]
             + [f"{c}" for c in CONDITIONS[:2]] + [f"{c} x post" for c in CONDITIONS[:2]])
    x = []
    for r in rows:
        x.append([float(r["session"] == s) for s in sessions] + [float(r["topic"] == t) for t in topics[1:]]
                 + [float(r["period"] == p) for p in periods[1:]] + [float(r["post"])]
                 + [float(r["condition"] == c) for c in CONDITIONS[:2]]
                 + [float(r["condition"] == c and r["post"]) for c in CONDITIONS[:2]])
    return np.array(x), np.array([r["score"] for r in rows]), names


def fit(rows):
    x, y, names = design(rows)
    if np.linalg.matrix_rank(x) < x.shape[1]:
        return None
    coefficients, *_ = np.linalg.lstsq(x, y, rcond=None)
    return dict(zip(names, coefficients))


def estimate(dump, resamples=2000, seed=20261215):
    rows = observations(dump)
    point = fit(rows)
    if point is None:
        return {"n_participants": len({r["session"] for r in rows}), "estimate": None, "note": "rank-deficient design"}
    by_session = {}
    for r in rows:
        by_session.setdefault(r["session"], []).append(r)
    sessions = sorted(by_session)
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(resamples):
        sample = []
        for index, s in enumerate(rng.choice(len(sessions), size=len(sessions), replace=True)):
            sample += [{**r, "session": f"{sessions[s]}#{index}"} for r in by_session[sessions[s]]]
        result = fit(sample)
        if result is not None:
            draws.append(result["system x post"])
    low, high = np.percentile(draws, [2.5, 97.5]) if draws else (None, None)
    return {"n_participants": len(sessions), "n_observations": len(rows),
            "system_minus_learner_gain_pp": round(float(point["system x post"]), 2),
            "answer_first_minus_learner_gain_pp": round(float(point["answer_first x post"]), 2),
            "ci95_system_minus_learner": [round(float(low), 2), round(float(high), 2)] if draws else None,
            "bootstrap_resamples_used": len(draws), "seed": seed}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dump", type=Path, required=True)
    parser.add_argument("--resamples", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20261215)
    args = parser.parse_args(argv)
    print(json.dumps(estimate(json.loads(args.dump.read_text(encoding="utf-8")), args.resamples, args.seed), indent=2))


if __name__ == "__main__":
    main()
