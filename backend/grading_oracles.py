"""Direct solutions for short, deterministic grading inputs."""

import random
from itertools import combinations

from backend.content import Example
from backend.grading_profiles import MIRROR, PAIR_SUM, PREFIX, WINDOWS

PROBE_SEED = 70271


def expected_output(problem_id, args):
    data = args[0]
    if problem_id == "tutorial":
        return max(data)
    if problem_id in PAIR_SUM:
        return {(left, right) for left, right in combinations(data, 2) if left + right == args[1]}
    if problem_id in MIRROR:
        return data == data[::-1]
    if problem_id in WINDOWS:
        size = args[1]
        windows = [sum(data[i:i + size]) for i in range(len(data) - size + 1)]
        if problem_id == "sw_train1":
            return round(max(windows) / size, 2)
        if problem_id == "sw_train2":
            return sum(value >= args[2] for value in windows)
        return min(windows) if problem_id == "sw_post2" else max(windows)
    if problem_id == "ps_post2":
        a, b = [sum(data[i:j + 1]) for i, j in args[1:]]
        return "A" if a > b else "B"
    totals = [sum(data[i:j + 1]) for i, j in args[1]]
    if problem_id == "ps_train2":
        return [round(total / (j - i + 1), 2) for total, (i, j) in zip(totals, args[1])]
    return totals


def probe_inputs(problem_id, seed):
    rng = random.Random(seed)
    for size in range(1, 13):
        data = [rng.randrange(1, 15) for _ in range(size)]
        first, last = sorted((rng.randrange(size), rng.randrange(size)))
        if problem_id == "tutorial":
            yield [[value - 15 for value in data]]
        elif problem_id in PAIR_SUM:
            yield [sorted(value - 6 for value in data), rng.randrange(-8, 24)]
        elif problem_id in MIRROR:
            values = data if size % 2 else data + data[::-1]
            yield ["".join(chr(97 + value) for value in values) if problem_id == "tp_train2" else values]
        elif problem_id in WINDOWS:
            width = (1, size, rng.randrange(1, size + 1))[size % 3]
            args = [data, width]
            if problem_id == "sw_train2":
                args.append(sum(data[:width]) if size % 2 else rng.randrange(0, 20))
            yield args
        elif problem_id == "ps_post2":
            periods = [[first, last], [0, size - 1]]
            if sum(data[first:last + 1]) != sum(data):
                yield [data, *periods[:: -1 if size % 2 else 1]]
        elif problem_id in PREFIX:
            yield [data, [[first, last], [size - 1, size - 1], [0, size - 1], [first, last]]]

    if problem_id in WINDOWS:
        for data, width in (([1, 200], 1), ([60, 70], 2)):
            yield [data, width, 150] if problem_id == "sw_train2" else [data, width]


def oracle_cases(problem_id, seed=PROBE_SEED):
    tests = []
    for args in probe_inputs(problem_id, seed):
        result = expected_output(problem_id, args)
        if problem_id in PAIR_SUM:
            result = min(result) if result else None
        tests.append(Example(args=args, expected=result))
    return tests
