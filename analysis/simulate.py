"""Write SIMULATED blocks.csv and participants.csv (FAKE DATA) to try the analysis before the study.

Usage, from the repo root:
    python analysis/simulate.py                         # 24 fake participants -> analysis/simulated/
    python analysis/analyze.py --data analysis/simulated --out analysis/simulated/output

The effects below are INVENTED, only so that the analysis has something to find. The files use the
exact format of the experimenter page's exports. Never mix them with real data: codes start with "SIM".
"""

import argparse
import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.counterbalance import assign  # noqa: E402
from backend.export import PARTICIPANT_COLUMNS  # noqa: E402
from backend.metrics import BLOCK_COLUMNS  # noqa: E402

# Invented effects: mean gain, chance to reach the full solution on a training problem,
# overconfidence of the prediction, and felt control (1-7).
EFFECTS = {
    "answer_first": {"gain": 5, "solution": 0.85, "overconfidence": 20, "control": 2.5},
    "system": {"gain": 20, "solution": 0.35, "overconfidence": 10, "control": 3.5},
    "learner": {"gain": 15, "solution": 0.45, "overconfidence": 5, "control": 5.5},
}


def snap(value, step, low=0.0, high=100.0) -> float:
    """Round to a multiple of `step` (scores move by 25 per blank) and keep within [low, high]."""
    return float(min(high, max(low, round(value / step) * step)))


def levels_shown(version, reached, rng) -> list[int]:
    """Hint levels shown, in order, on one training problem (follows the rules of each mode)."""
    if version == "answer_first":
        return [4] if reached else []
    if version == "system":
        return [1, 2, 3, 4] if reached else list(range(1, int(rng.integers(0, 4)) + 1))
    if reached:  # learner
        return [4] if rng.random() < 0.5 else [int(rng.integers(1, 4)), 4]
    return [int(rng.integers(1, 4))] if rng.random() < 0.6 else []


def simulate(n: int, seed: int = 1) -> tuple[list[dict], list[dict]]:
    rng = np.random.default_rng(seed)
    participants, blocks = [], []
    for number in range(1, n + 1):
        order_letter, rotation, assignment = assign(number)
        code = f"SIM{number:02d}"
        skill = rng.normal()
        participant = {
            "participant_code": code, "number": number, "order_letter": order_letter, "rotation": rotation,
            "time_scale": 1.0, "status": "completed", "created_at_ms": 0, "started_at_ms": 0, "completed_at_ms": 0,
            "years_programming": round(float(rng.uniform(1, 6)), 1), "python_level": int(rng.integers(2, 6)),
            "know_two_pointers": rng.choice(["never_heard", "heard", "used"]),
            "know_sliding_window": rng.choice(["never_heard", "heard", "used"]),
            "know_prefix_sums": rng.choice(["never_heard", "heard", "used"]),
            "ai_use": rng.choice(["never", "monthly", "weekly", "daily"]), "debrief_comment": "SIMULATED DATA",
        }
        for block_index, (version, subtopic) in enumerate(assignment, start=1):
            participant[f"block{block_index}_version"] = version
            participant[f"block{block_index}_subtopic"] = subtopic
            effect = EFFECTS[version]
            problems = [levels_shown(version, rng.random() < effect["solution"], rng) for _ in range(2)]
            share = sum(4 in levels for levels in problems) / 2
            pre = snap(rng.normal(40 + 15 * skill, 20), 25)
            post = snap(pre + rng.normal(effect["gain"] - 15 * share, 18), 12.5)  # mean of 2 problems
            predicted = snap(post + rng.normal(effect["overconfidence"], 12), 5)
            control = rng.normal(effect["control"], 1)
            first_help = [rng.uniform(10, 90) for levels in problems if levels]
            blocks.append({
                "participant_code": code, "number": number, "order_letter": order_letter, "rotation": rotation,
                "block_index": block_index, "version": version, "subtopic": subtopic,
                "pre_score": pre, "train_score": snap(rng.normal(55 + 25 * share + 10 * skill, 20), 12.5),
                "post_score": post, "gain": post - pre,
                "full_solution_share": share,
                "jumped_to_solution_count": sum(1 for levels in problems if levels and levels[0] == 4),
                "highest_level_max": max((max(levels) for levels in problems if levels), default=0),
                "help_requests": sum(len(levels) for levels in problems),
                "time_to_first_help_s": round(float(np.mean(first_help)), 2) if first_help else "",
                "predicted": predicted, "gap": predicted - post,
                "perceived_control": round(float(min(7, max(1, control))), 3),
                "manip_check": int(min(7, max(1, round(control + rng.normal(0, 0.7))))),
                "time_pre_s": round(float(rng.uniform(50, 120)), 2),
                "time_train_s": round(float(rng.uniform(150, 360)), 2),
                "time_post_s": round(float(rng.uniform(120, 240)), 2),
                "needs_review": False,
            })
        participants.append(participant)
    return participants, blocks


def write(out_dir: Path, participants: list[dict], blocks: list[dict]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, columns, rows in [("participants.csv", PARTICIPANT_COLUMNS, participants), ("blocks.csv", BLOCK_COLUMNS, blocks)]:
        with open(out_dir / name, "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Write simulated (fake) exports to try the analysis.")
    parser.add_argument("--n", type=int, default=24, help="number of fake participants (default 24)")
    parser.add_argument("--seed", type=int, default=1, help="random seed (same seed = same data)")
    parser.add_argument("--out", type=Path, default=ROOT / "analysis" / "simulated", help="output folder")
    args = parser.parse_args(argv)
    participants, blocks = simulate(args.n, args.seed)
    write(args.out, participants, blocks)
    print(f"Wrote {args.n} SIMULATED participants to {args.out} (participants.csv, blocks.csv).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
