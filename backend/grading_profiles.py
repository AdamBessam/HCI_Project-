"""Supported step contexts for the fixed study scaffolds."""

import hashlib

# Replacement post-tests (R17) have no semantic profile: scored by reference substitution and always
# flagged for the blinded adjudication that is the primary score for unaided pre/post attempts.
GENERIC_REVIEW_TASKS = frozenset({"tp_post1", "tp_post2", "sw_post1", "ps_post1", "ps_post2"})

# The semantic profiles below were written for these exact skeletons (sha256 of the skeleton text). A problem whose
# skeleton differs, such as the simpler skeletons of the pilot amendment of 16 Dec 2026, has no semantic profile:
# it is scored by reference substitution and its attempted pre/post-tests go to blind review.
PROFILED_SKELETONS = {
    "tutorial": "6343f25d91fe4ae8641ff661e2722f8c7c217f7d28c87779d6ad2c1d0ef7e3fd",
    "tp_pre": "10f1e038c6c9813bf66c47ce4f6b280d7808a2b2a9b6384094d5eabd2e089259",
    "tp_train1": "e9ba50e2151cdfec8da2090b6392ce6687124d26ad3e64e8b6c1f3b297d20933",
    "tp_train2": "b09287b42f0a577a01b19da0e6e2be303546b3d5898c0f6891a41416c7530b44",
    "sw_pre": "cca23ad0c9e48bb82c31903e2c58666ac03930c0c21e9cbd657b2abef8afb3e0",
    "sw_train1": "db99b0da24dc85bcdf11dfb112d53338a508b18a9b98ed078509046537d49b5c",
    "sw_train2": "b3bbbcf626290081bfe9e04bbf96235c03f3a93434c76c6561e077e94a453fa3",
    "sw_post2": "e8cd792698be80f14537142e9a97e6bcd88764898562bb171eb887eae7d840bc",
    "ps_pre": "959ea483662d3fa754d2e9040e89b146ae6b548f5d286e55c5faea181e6e3206",
    "ps_train1": "505901644400aa349f0b43e5c3d7198d0af532c9796f478b2ea7e8fa293be632",
    "ps_train2": "5474e9b0af03559f4b8ca8f03affc40b8b595d86644df4987a8edb7a3e3c64a2",
}


def has_semantic_profile(problem) -> bool:
    return (problem.id not in GENERIC_REVIEW_TASKS
            and PROFILED_SKELETONS.get(problem.id) == hashlib.sha256(problem.skeleton.encode("utf-8")).hexdigest())

PAIR_SUM = {"tp_pre", "tp_train1"}
PAIR_DATA = {"tp_pre": "prices", "tp_train1": "numbers"}
MIRROR = {"tp_train2": "word"}
WINDOWS = {
    "sw_pre": ("steps", "total", "best", "max"),
    "sw_train1": ("visits", "window", "best", "max"),
    "sw_train2": ("visits", "window", None, None),
    "sw_post2": ("usage", "total", "lowest", "min"),
}
PREFIX = {
    "ps_pre": ("sales", "day", "i", "j"),
    "ps_train1": ("expenses", "month", "a", "b"),
    "ps_train2": ("scores", "pos", "i", "j"),
}
TUTORIAL_VALUE_PROFILES = {
    "scan including the first value": ["values[0]", "values", "i > best", "i"],
    "scan after the first value": ["values[0]", "values[1:]", "i > best", "i"],
    "negative infinity seed with values": ["float('-inf')", "values", "i > best", "i"],
}


def profiles(problem):
    reference = problem.reference_blanks
    options = [("reference", reference)]
    key = problem.id
    if key == "tutorial":
        options.extend([
            ("scan including the first index", [reference[0], "range(len(values))", *reference[2:]]),
            ("negative infinity seed", ["float('-inf')", "range(len(values))", *reference[2:]]),
        ])
        options.extend(TUTORIAL_VALUE_PROFILES.items())
    elif key in PAIR_SUM:
        data = PAIR_DATA[key]
        options.append(("negative right index", ["left, right = 0, -1", f"left < len({data}) + right", *reference[2:]]))
    elif key in MIRROR:
        data = MIRROR[key]
        options.extend([
            ("compare the middle to itself", [reference[0], "left <= right", *reference[2:]]),
            ("negative right index", ["left, right = 0, -1", f"left < len({data}) // 2", *reference[2:]]),
        ])
    elif key in WINDOWS:
        data, window, result, aggregate = WINDOWS[key]
        if result is None:
            finish = "sum(1 for total in totals[k:] if total >= minimum)"
        else:
            finish = f"{aggregate}({result}, {window}) if i >= k - 1 else {result}"
            if aggregate == "min":
                finish = f"{window} if i == k - 1 else ({finish})"
        options.extend([
            ("outgoing index", [reference[0], f"range(len({data}) - k)",
                                f"{window} + {data}[i + k] - {data}[i]", reference[3]]),
            ("one-based outgoing index", [reference[0], f"range(1, len({data}) - k + 1)",
                                          f"{window} - {data}[i - 1] + {data}[i + k - 1]", reference[3]]),
            ("start with an empty window", ["0", f"range(len({data}))",
                                            f"{window} + {data}[i] - ({data}[i - k] if i >= k else 0)", finish]),
        ])
    elif key in PREFIX:
        data, position, first, last = PREFIX[key]
        query = f"prefix[{last}] - (prefix[{first} - 1] if {first} else 0)"
        if key == "ps_train2":
            query = f"({query}) / ({last} - {first} + 1)"
        options.append(("inclusive prefix indexed from zero", [reference[0], f"range(-1, len({data}) - 1)",
                                                                f"prefix[{position}] + {data}[{position} + 1]", query]))
        options.append(("prefill first prefix", [f"[0] + {data}[:1] + [0] * max(0, len({data}) - 1)",
                                                 f"range(1, len({data}))", *reference[2:]]))
    return options
