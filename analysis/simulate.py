"""Write SIMULATED blocks.csv and participants.csv (FAKE DATA) to try the analysis before the study.

Usage, from the repo root:
    python analysis/simulate.py                         # 24 fake participants -> analysis/simulated/
    python analysis/analyze.py --data analysis/simulated --out analysis/simulated/output

The effects below are INVENTED, only so that the analysis has something to find. The files use the
exact format of the experimenter page's exports (v2: no pre-test, prediction 0-2, chatbot columns).
Never mix them with real data: codes start with "SIM".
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

# Invented effects: mean score of one post-test problem, chance to get the full solution on a training
# problem, overconfidence of the prediction (in problems), felt control (1-7), chat messages (chatbot only).
EFFECTS = {
    "answer_first": {"post": 65, "solution": 0.8, "overconfidence": 0.7, "control": 3.0, "messages": 4},
    "system": {"post": 85, "solution": 0.35, "overconfidence": 0.3, "control": 3.5},
    "learner": {"post": 78, "solution": 0.45, "overconfidence": 0.1, "control": 5.5},
}


def snap(value, step, low=0.0, high=100.0) -> float:
    """Round to a multiple of `step` (scores move by 25 per blank) and keep within [low, high]."""
    return float(min(high, max(low, round(value / step) * step)))


def levels_shown(version, reached, rng) -> list[int]:
    """Hint levels shown, in order, on one training problem (system and learner rules)."""
    if version == "system":
        return [1, 2, 3, 4] if reached else list(range(1, int(rng.integers(0, 4)) + 1))
    if reached:  # learner
        return [4] if rng.random() < 0.5 else [int(rng.integers(1, 4)), 4]
    return [int(rng.integers(1, 4))] if rng.random() < 0.6 else []


def help_columns(version, effect, rng) -> dict:
    """The help measures of one block: from the chat (answer_first) or from the hint clicks."""
    reached = [rng.random() < effect["solution"] for _ in range(2)]
    share = sum(reached) / 2
    if version == "answer_first":
        messages = [int(rng.poisson(effect["messages"] / 2)) for _ in range(2)]
        messages = [max(m, 1) if got else m for m, got in zip(messages, reached)]  # a solution needs a question
        total = min(sum(messages), 10)  # the question limit
        first = [rng.uniform(10, 90) for m in messages if m]
        return {
            "full_solution_share": share,
            "jumped_to_solution_count": sum(1 for got in reached if got and rng.random() < 0.5),
            "highest_level_max": "",
            "help_requests": total,
            "time_to_first_help_s": round(float(np.mean(first)), 2) if first else "",
            "unlock_by_attempt_count": "", "unlock_by_timer_count": "", "mean_time_between_hints_s": "",
            "llm_messages": total,
            "llm_mean_latency_ms": round(float(rng.uniform(1500, 6000))) if total else "",
            "llm_cost_usd": round(total * float(rng.uniform(0.0002, 0.0006)), 6),
        }
    problems = [levels_shown(version, got, rng) for got in reached]
    first = [rng.uniform(10, 90) for levels in problems if levels]
    # Time between two hints; the system tutor's locks (one per hint before the last one shown) open by an
    # attempt or by the 30 s timer, so its gaps are longer.
    gaps = [rng.uniform(15, 30) if version == "system" else rng.uniform(3, 25)
            for levels in problems for _ in levels[1:]]
    locks = sum(len(levels[1:]) for levels in problems) if version == "system" else 0
    by_attempt = int(rng.binomial(locks, 0.6)) if locks else 0
    return {
        "full_solution_share": share,
        "jumped_to_solution_count": sum(1 for levels in problems if levels and levels[0] == 4),
        "highest_level_max": max((max(levels) for levels in problems if levels), default=0),
        "help_requests": sum(len(levels) for levels in problems),
        "time_to_first_help_s": round(float(np.mean(first)), 2) if first else "",
        "unlock_by_attempt_count": by_attempt,
        "unlock_by_timer_count": locks - by_attempt,
        "mean_time_between_hints_s": round(float(np.mean(gaps)), 2) if gaps else "",
        "llm_messages": "", "llm_mean_latency_ms": "", "llm_cost_usd": "",
    }


def protection_columns(rng) -> dict:
    """The protection counters of one block (SPEC §4.1): rare, the same in every version (nothing is analysed)."""
    lost_train, lost_post = int(rng.poisson(0.4)), int(rng.poisson(0.15))
    return {
        "focus_lost_count_train": lost_train,
        "time_away_s_train": round(sum(float(rng.uniform(1, 15)) for _ in range(lost_train)), 2),
        "focus_lost_count_post": lost_post,
        "time_away_s_post": round(sum(float(rng.uniform(1, 25)) for _ in range(lost_post)), 2),
        "screenshot_key_count": int(rng.binomial(1, 0.03)),
        "paste_blocked_count": int(rng.poisson(0.1)),
        "fullscreen_exit_count": int(rng.poisson(0.1)),
    }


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
            help_measures = help_columns(version, effect, rng)
            share = help_measures["full_solution_share"]
            post_problems = [snap(rng.normal(effect["post"] + 15 * skill - 20 * share, 25), 25) for _ in range(2)]
            solved = sum(1 for score in post_problems if score == 100)
            predicted = int(min(2, max(0, round(solved + rng.normal(effect["overconfidence"], 0.7)))))
            control = rng.normal(effect["control"], 1)
            blocks.append({
                "participant_code": code, "number": number, "order_letter": order_letter, "rotation": rotation,
                "block_index": block_index, "version": version, "subtopic": subtopic,
                "train_score": snap(rng.normal(55 + 25 * share + 10 * skill, 20), 12.5),
                "post_score": sum(post_problems) / 2, "post_solved": solved,
                **help_measures,
                "predicted": predicted, "gap": predicted - solved,
                "perceived_control": round(float(min(7, max(1, control))), 3),
                "manip_check": int(min(7, max(1, round(control + rng.normal(0, 0.7))))),
                "time_train_s": round(float(rng.uniform(150, 360)), 2),
                "time_post_s": round(float(rng.uniform(120, 240)), 2),
                **protection_columns(rng),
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
