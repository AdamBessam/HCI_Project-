"""Builds the linear list of steps for one participant (SPEC §4).

A step is a plain dict:
    {"index": 4, "type": "training", "block_index": 1, "version": "system",
     "subtopic": "sliding_window", "problem_id": "sw_train1", "time_limit_s": 180.0}

`time_limit_s` is already multiplied by TIME_SCALE, and is None for untimed steps.
Only steps with a `problem_id` have an enforced timer; the break countdown is soft.

v2: there is no pre-test any more. The `*_pre` problems stay in problems.json but are not used.
v3: a "guide" step (how the session works) comes between the background and the tutorial: 28 steps.
"""

# Base time limits in seconds, before TIME_SCALE. Step types not listed here are untimed.
TIME_LIMITS = {
    "tutorial": 120,
    "training": 180,  # per problem
    "post_test": 120,  # per problem
    "break": 120,  # soft: "Continue" is always available
}

# Problem ids are "<prefix>_<train1|train2|post1|post2>", e.g. "sw_train1" ("<prefix>_pre" is unused since v2).
PROBLEM_PREFIX = {
    "two_pointers": "tp",
    "sliding_window": "sw",
    "prefix_sums": "ps",
}


def make_step(step_type, time_scale, block_index=None, version=None, subtopic=None, problem_id=None):
    base_limit = TIME_LIMITS.get(step_type)
    return {
        "type": step_type,
        "block_index": block_index,
        "version": version,
        "subtopic": subtopic,
        "problem_id": problem_id,
        "time_limit_s": None if base_limit is None else base_limit * time_scale,
    }


def block_steps(block_index, version, subtopic, time_scale):
    """The 7 steps of one block."""
    prefix = PROBLEM_PREFIX[subtopic]

    def step(step_type, problem_id=None):
        return make_step(step_type, time_scale, block_index, version, subtopic, problem_id)

    return [
        step("version_intro"),
        step("training", f"{prefix}_train1"),
        step("training", f"{prefix}_train2"),
        step("prediction"),
        step("post_test", f"{prefix}_post1"),
        step("post_test", f"{prefix}_post2"),
        step("questionnaire"),
    ]


def build_plan(blocks, time_scale=1.0):
    """Full session plan.

    `blocks` is [(version, subtopic), x3], as returned by counterbalance.assign / blocks_for.
    """
    steps = [
        make_step("consent", time_scale),
        make_step("background", time_scale),
        make_step("guide", time_scale),
        make_step("tutorial", time_scale, problem_id="tutorial"),
    ]
    for block_index, (version, subtopic) in enumerate(blocks, start=1):
        if block_index == 3:
            steps.append(make_step("break", time_scale))
        steps += block_steps(block_index, version, subtopic, time_scale)
    steps.append(make_step("debrief", time_scale))
    steps.append(make_step("done", time_scale))

    for index, step in enumerate(steps):
        step["index"] = index
    return steps
