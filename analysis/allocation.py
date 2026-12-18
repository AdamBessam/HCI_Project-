"""Print an offline allocation schedule. Reserve a seed before enrolment and record each assigned slot."""

import argparse
import csv
from collections import Counter
from itertools import product
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import mcq_release  # noqa: E402
from backend.counterbalance import ORDERS, blocks_for, shuffled_cells  # noqa: E402


def schedule(seed, cycles=1):
    """Use all 18 cells per cycle, grouped into three marginally balanced batches of six."""
    rng = random.Random(seed)
    candidates = [rotations for rotations in product(range(3), repeat=len(ORDERS))
                  if set(Counter(rotations).values()) == {2}
                  and set(Counter(pair for order, rot in zip(ORDERS, rotations)
                                  for pair in blocks_for(order, rot)).values()) == {2}]
    rows = []
    for cycle in range(cycles):
        rotations = rng.choice(candidates)
        offsets = rng.sample(range(3), 3)
        for batch_number, offset in enumerate(offsets, start=1):
            batch = [(order, (rotation + offset) % 3) for order, rotation in zip(ORDERS, rotations)]
            rng.shuffle(batch)
            for order, rotation in batch:
                rows.append({"slot": len(rows) + 1, "cycle": cycle + 1, "batch": 3 * cycle + batch_number,
                             "order_letter": order, "rotation": rotation,
                             **{f"block_{i}": f"{version}/{topic}" for i, (version, topic) in
                                enumerate(blocks_for(order, rotation), 1)}})
    return rows


def mcq_schedule(seed, cycles=1, protocol=mcq_release.PROTOCOL):
    rows = []
    for slot, (order, rotation) in enumerate(shuffled_cells(seed, cycles), 1):
        blocks = mcq_release.allocation(order, rotation, protocol)
        rows.append({"slot": slot, "cycle": (slot - 1) // 16 + 1, "order_letter": order, "rotation": rotation,
                     **{f"block_{i}": f"{tutor}/{domain}/{pre}→{post}"
                        for i, (tutor, domain, pre, post) in enumerate(blocks, 1)}})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--cycles", type=int, default=1)
    parser.add_argument("--protocol", choices=(*mcq_release.PROTOCOLS, "paper-aligned-v1"), default="dual-domain-mcq-v1")
    args = parser.parse_args()
    if args.cycles < 1:
        parser.error("--cycles must be at least one")
    rows = (mcq_schedule(args.seed, args.cycles, args.protocol) if args.protocol in mcq_release.PROTOCOLS
            else schedule(args.seed, args.cycles))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
