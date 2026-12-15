"""Supported step contexts for the fixed study scaffolds."""

# Replacement post-tests (R17) have no semantic profile yet: scored by reference substitution and always
# flagged for the blinded adjudication that is the proposed primary score for unaided pre/post attempts.
GENERIC_REVIEW_TASKS = frozenset({"tp_post1", "tp_post2", "sw_post1", "ps_post1", "ps_post2"})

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
