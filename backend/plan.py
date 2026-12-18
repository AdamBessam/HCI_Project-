"""Builds the linear list of steps for one participant (SPEC §4).

A step is a plain dict:
    {"index": 4, "type": "training", "block_index": 1, "version": "system",
     "subtopic": "lists", "problem_id": "ls_train1", "time_limit_s": 240.0}

`time_limit_s` is already multiplied by TIME_SCALE, and is None for untimed steps.
Only steps with a `problem_id` have an enforced timer; the break countdown is soft.
"""

# Base time limits in seconds, before TIME_SCALE. Step types not listed here are untimed.
TIME_LIMITS = {
    "tutorial": 180,
    "pre_test": 180,
    "training": 240,  # per problem
    "post_test": 180,  # per problem
    "break": 120,  # soft: "Continue" is always available
}

# Each subtopic has one pre-test, two training problems and one post-test problem (pilot amendment of 16 Dec 2026:
# post-test 2 was dropped to shorten the session; older sessions keep the two post-tests stored in their plan).
# Beginner topics since 16 Dec 2026 (team decision after the test session): one topic per part.
PROBLEM_PREFIX = {
    "loops": "lp",  # for-loops with a running total or count
    "lists": "ls",  # building a new list with append
    "strings": "st",  # looping over the characters of a word
}
# Topics of the earlier builds. Sessions recorded with them keep their stored plan and still analyse correctly.
LEGACY_PROBLEM_PREFIX = {
    "two_pointers": "tp",
    "sliding_window": "sw",
    "prefix_sums": "ps",
}
ALL_PROBLEM_PREFIXES = {**PROBLEM_PREFIX, **LEGACY_PROBLEM_PREFIX}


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
    prefix = ALL_PROBLEM_PREFIXES[subtopic]

    def step(step_type, problem_id=None):
        return make_step(step_type, time_scale, block_index, version, subtopic, problem_id)

    return [
        step("pre_test", f"{prefix}_pre"),
        step("version_intro"),
        step("training", f"{prefix}_train1"),
        step("training", f"{prefix}_train2"),
        step("prediction"),
        step("post_test", f"{prefix}_post1"),
        step("questionnaire"),
    ]


def build_plan(blocks, time_scale=1.0):
    """Full session plan.

    `blocks` is [(version, subtopic), x3], as returned by counterbalance.assign / blocks_for.
    """
    steps = [
        make_step("consent", time_scale),
        make_step("background", time_scale),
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


MCQ_TIME_LIMITS = {"pre_test": 120, "post_test": 120, "training": 180}


def build_mcq_plan(blocks, problems, time_scale=1.0, *, original=False, include_break=False):
    steps = [make_step("consent", time_scale), make_step("background", time_scale)]
    for index, (version, domain, pre_form, post_form) in enumerate(blocks, start=1):
        if include_break and index == 2:
            # Inherit TIME_LIMITS["break"] (120 s * time_scale) without mutating historical MCQ_TIME_LIMITS.
            steps.append(make_step("break", time_scale))
        block = []

        def add(kind, problem_id=None, **metadata):
            step = make_step(kind, time_scale, index, version, domain, problem_id)
            limit = MCQ_TIME_LIMITS.get(kind)
            step["time_limit_s"] = limit * time_scale if limit is not None else None
            if problem_id is not None:
                step["question_ids"] = [question.id for question in problems[problem_id].questions]
            block.append({**step, **metadata})

        if not original:
            add("reference_intro")
        for page in (1, 2):
            add("pre_test", f"{domain}_pre_{pre_form}_page{page}", form=pre_form, page=page)
        add("version_intro")
        for exercise in (1, 2):
            add("training", f"{domain}_train{exercise}")
        add("prediction")
        for page in (1, 2):
            add("post_test", f"{domain}_post_{post_form}_page{page}", form=post_form, page=page)
        add("questionnaire")
        steps += block
    if not original:
        steps.append(make_step("explanations", time_scale))
    steps += [make_step("debrief", time_scale), make_step("done", time_scale)]
    for index, step in enumerate(steps):
        step["index"] = index
    return steps
