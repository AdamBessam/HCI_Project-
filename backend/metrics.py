"""Derive block measures from a session's plan, submissions and event log."""

from math import isfinite

from sqlmodel import Session, col, select

from backend import config, llm
from backend.counterbalance import mcq_blocks, study_domains
from backend.models import Attempt, Event, Participant, StepResponse

from backend.plan import ALL_PROBLEM_PREFIXES, LEGACY_PROBLEM_PREFIX, PROBLEM_PREFIX

PAPER_PROTOCOL = "paper-aligned-v1"
LEGACY_PROTOCOL = "legacy-unversioned"
MEASUREMENT_VERSION = "block-metrics-v1"
MCQ_MEASUREMENT_VERSION = "dual-domain-block-metrics-v1"
INTERACTIVE_MEASUREMENT_VERSION = "interactive-block-metrics-v2"
VISUAL_MEASUREMENT_VERSION = "visual-block-metrics-v3"
FULL_SOLUTION = 4
SOLVED_SCORE = 100
IMI_ITEMS = tuple(f"imi_pc_{i}" for i in range(1, 8))
IMI_POSITIVE = {"imi_pc_1", "imi_pc_6"}
PHASES = {"pre": ("pre_test", ("pre",)), "train": ("training", ("train1", "train2")),
          "post": ("post_test", ("post1", "post2"))}
SESSION_COLUMNS = ["session_key", "participant_code", "protocol_version", "is_pilot", "data_origin"]
BLOCK_COLUMNS = [
    *SESSION_COLUMNS, "measurement_version", "number", "order_letter", "rotation", "session_status",
    "session_complete", "session_admin_skip_count", "block_index", "version", "subtopic", "block_complete", "sequence_valid", "help_log_valid", "admin_skip_count",
    *[column for role in PHASES for column in (
        f"{role}_expected", f"{role}_submitted", f"{role}_complete", f"{role}_score", f"time_{role}_s",
        f"{role}_timeout_count", f"{role}_review_count",
    )],
    "post_solved", "post1_problem_id", "post1_score", "post2_score", "learning_gain", "matched_learning_gain",
    "full_solution_share", "jumped_to_solution_count", "highest_level_max", "help_requests", "time_to_first_help_s",
    "unlock_by_attempt_count", "unlock_by_timer_count", "mean_time_between_hints_s",
    "predicted_correct", "predicted", "gap", "absolute_gap", "perceived_control", *IMI_ITEMS, "manip_check",
    "legacy_predicted_count", "legacy_count_gap", "legacy_perceived_control",
    "llm_messages", "llm_mean_latency_ms", "llm_cost_usd",
    "focus_lost_count_pre", "time_away_s_pre", "focus_lost_count_train", "time_away_s_train",
    "focus_lost_count_post", "time_away_s_post", "screenshot_key_count", "paste_blocked_count", "fullscreen_exit_count",
    "away_warning", "integrity_flag", "integrity_reasons", "needs_review",
    "train_extension_count",  # optional extra minute on practice problems (16 Dec 2026)
    "pre_form", "post_form", "time_gain_s",
]


def session_fields(participant: Participant) -> dict:
    # Legacy joins are scoped to their archive. Only new sessions receive a persistent UUID.
    session_key = participant.session_key or f"legacy-row:{participant.created_at_ms}:{participant.id}"
    pilot = getattr(participant, "is_pilot", None)
    return {
        "session_key": session_key,
        "participant_code": participant.code,
        "protocol_version": getattr(participant, "protocol_version", None) or LEGACY_PROTOCOL,
        "is_pilot": pilot if type(pilot) is bool else None,
        "data_origin": (participant.provenance or {}).get("data_origin", "recorded"),
    }


def mean(values: list) -> float | None:
    return sum(values) / len(values) if values else None


def difference(a, b):
    return None if a is None or b is None else a - b


def seconds_between(start: Event, end: Event) -> float:
    """Browser clock when both events have it, otherwise server clock."""
    if start.ts_client is not None and end.ts_client is not None:
        return (end.ts_client - start.ts_client) / 1000
    return (end.ts_server - start.ts_server) / 1000


def bounded_integer(value, minimum, maximum):
    return value if type(value) is int and minimum <= value <= maximum else None


def perceived_control(answers: dict | None) -> float | None:
    if not answers or any(bounded_integer(answers.get(item), 1, 7) is None for item in IMI_ITEMS):
        return None
    if any(item.startswith("pc_") for item in answers):
        return None
    return mean([answers[item] if item in IMI_POSITIVE else 8 - answers[item] for item in IMI_ITEMS])


def legacy_control(answers: dict) -> float | None:
    items = ("pc_1", "pc_2", "pc_3")
    if any(bounded_integer(answers.get(item), 1, 7) is None for item in items):
        return None
    return round((answers["pc_1"] + 8 - answers["pc_2"] + answers["pc_3"]) / 3, 3)


def solved_count(post_scores: list[int], post_problems: int) -> int | None:
    """Number of post-test problems solved completely; None unless every post-test problem was submitted."""
    if not post_problems or len(post_scores) != post_problems:
        return None
    return sum(1 for score in post_scores if score == SOLVED_SCORE)


# --- help measures ---------------------------------------------------------------------------------------


def problem_start(step: int, events: list[Event]) -> Event | None:
    """When the participant first saw this problem: problem_shown (browser), else step_started (server)."""
    shown = [e for e in events if e.step_index == step and e.type == "problem_shown"]
    if shown:
        return min(shown, key=lambda e: e.ts_client if e.ts_client is not None else e.ts_server)
    started = [e for e in events if e.step_index == step and e.type == "step_started"]
    return started[0] if started else None


def mean_seconds_to_first_help(first_help: dict[int, Event], events: list[Event]) -> float | None:
    """Mean over the training problems with help of the seconds from the problem's start to the first help."""
    delays = []
    for step, help_event in first_help.items():
        start = problem_start(step, events)
        if start is not None:
            delay = seconds_between(start, help_event)
            if delay >= 0:
                delays.append(delay)
    return round(mean(delays), 2) if delays else None


NO_LLM = {"llm_messages": None, "llm_mean_latency_ms": None, "llm_cost_usd": None}


def event_order(event: Event):
    return event.id if event.id is not None else event.ts_server


def hint_metrics(training_steps: list[int], events: list[Event]) -> dict:
    """system / learner: tutor use on the training problems of one block (`events`: that block's events)."""
    helps = sorted((e for e in events if e.type == "help_requested" and e.step_index in training_steps
                    and bounded_integer(e.payload.get("level_shown"), 1, 4) is not None), key=event_order)
    levels_by_step = {step: [e.payload["level_shown"] for e in helps if e.step_index == step] for step in training_steps}
    first_help = {}
    gaps = []  # seconds between two consecutive hints on the same problem
    for step in training_steps:
        step_helps = [e for e in helps if e.step_index == step]
        if step_helps:
            first_help[step] = step_helps[0]
        gaps += [gap for before, after in zip(step_helps, step_helps[1:])
                 if (gap := seconds_between(before, after)) >= 0]
    unlocks = [e for e in events if e.type == "hint_unlocked" and e.step_index in training_steps]

    all_levels = [level for levels in levels_by_step.values() for level in levels]
    reached_solution = [FULL_SOLUTION in levels for levels in levels_by_step.values()]
    return {
        "full_solution_share": sum(reached_solution) / len(training_steps) if training_steps else None,
        "jumped_to_solution_count": sum(1 for levels in levels_by_step.values() if levels and levels[0] == FULL_SOLUTION),
        "highest_level_max": max(all_levels, default=0),
        "help_requests": len(helps),
        "time_to_first_help_s": mean_seconds_to_first_help(first_help, events),
        "unlock_by_attempt_count": sum(1 for e in unlocks if e.payload.get("reason") == "attempt"),
        "unlock_by_timer_count": sum(1 for e in unlocks if e.payload.get("reason") == "timer"),
        "mean_time_between_hints_s": round(mean(gaps), 2) if gaps else None,
        **NO_LLM,
    }



def valid_corrected_help(version, training_steps, events):
    if any(event.type in {"llm_message", "hint_locked", "hint_unlocked"} for event in events):
        return False
    levels_by_step = {index: [] for index in training_steps}
    for event in sorted((e for e in events if e.type == "help_requested"), key=event_order):
        level = bounded_integer(event.payload.get("level_shown"), 1, 4)
        if event.step_index not in levels_by_step or level is None:
            return False
        levels_by_step[event.step_index].append(level)
    for levels in levels_by_step.values():
        if version == "answer_first" and levels not in ([], [FULL_SOLUTION]):
            return False
        if version == "system" and levels != list(range(1, len(levels) + 1)):
            return False
        if version == "learner" and len(levels) != len(set(levels)):
            return False
    return True


def sent_at(message: Event) -> Event:
    """When a chat message was SENT. llm_message is logged when the reply ends, so its server time minus the
    latency is the sending time; the browser time (ts_client) is already the sending time."""
    return Event(ts_server=message.ts_server - (message.payload.get("latency_ms") or 0), ts_client=message.ts_client)


def chat_metrics(training_steps: list[int], events: list[Event]) -> dict:
    """answer_first: the same help measures, from the chat, plus the llm_* columns (`events`: that block's events)."""
    messages = sorted((e for e in events if e.type == "llm_message" and e.step_index in training_steps), key=event_order)
    by_step = {step: [e for e in messages if e.step_index == step] for step in training_steps}
    replies = {step: [e for e in step_messages if not e.payload.get("error")] for step, step_messages in by_step.items()}
    first_message = {step: sent_at(step_messages[0]) for step, step_messages in by_step.items() if step_messages}

    def has_solution(event: Event) -> bool:
        return event.payload.get("contains_solution") is True

    complete = [e for e in messages if not e.payload.get("error") and not e.payload.get("cancelled")]
    latencies = [e.payload["latency_ms"] for e in complete if e.payload.get("latency_ms") is not None]
    cost = sum(llm.cost_usd(e.payload.get("tokens_in"), e.payload.get("tokens_out")) for e in messages)
    return {
        "full_solution_share": (
            sum(1 for step_replies in replies.values() if any(map(has_solution, step_replies))) / len(training_steps)
            if training_steps else None
        ),
        "jumped_to_solution_count": sum(1 for step_replies in replies.values() if step_replies and has_solution(step_replies[0])),
        "highest_level_max": None,  # no hint levels in the chat
        "help_requests": len(messages),
        "time_to_first_help_s": mean_seconds_to_first_help(first_message, events),
        "unlock_by_attempt_count": None,  # no hint locks in the chat
        "unlock_by_timer_count": None,
        "mean_time_between_hints_s": None,
        "llm_messages": len(messages),
        "llm_mean_latency_ms": round(mean(latencies)) if latencies else None,
        "llm_cost_usd": round(cost, 6),
    }


# --- protection measures (SPEC §4.1) ------------------------------------------------------------------------

INTEGRITY_EVENT_TYPES = ["focus_lost", "focus_back", "screenshot_key", "paste_blocked", "fullscreen_exit"]


def away_ms(event: Event) -> float:
    """The time away sent with a focus_back event; 0 when it is missing or not a positive number."""
    value = event.payload.get("away_ms")
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value) and value > 0 else 0.0


def time_away_s(events: list[Event], steps: list[int]) -> float:
    """Total seconds away from the window on these steps."""
    return round(sum(away_ms(e) for e in events if e.type == "focus_back" and e.step_index in steps) / 1000, 2)


def integrity_metrics(training_steps: list[int], post_steps: list[int], events: list[Event], pre_steps=()) -> dict:
    """Protection counts and phase-specific observed time away from the study window."""

    def count(event_type, steps=None):
        return sum(1 for e in events if e.type == event_type and (steps is None or e.step_index in steps))

    return {
        "focus_lost_count_pre": count("focus_lost", pre_steps),
        "time_away_s_pre": time_away_s(events, pre_steps),
        "focus_lost_count_train": count("focus_lost", training_steps),
        "time_away_s_train": time_away_s(events, training_steps),
        "focus_lost_count_post": count("focus_lost", post_steps),
        "time_away_s_post": time_away_s(events, post_steps),
        "screenshot_key_count": count("screenshot_key"),
        "paste_blocked_count": count("paste_blocked"),
        "fullscreen_exit_count": count("fullscreen_exit"),
    }


def step_indexes(participant: Participant, block_index: int, step_type: str) -> list[int]:
    return [s["index"] for s in participant.plan if s["block_index"] == block_index and s["type"] == step_type]


def away_limit(participant: Participant) -> float:
    settings = (participant.provenance or {}).get("runtime", {})
    return settings.get("integrity_away_limit_s", config.INTEGRITY_AWAY_LIMIT_S) * participant.time_scale


def integrity_summary(participant: Participant, events: list[Event]) -> dict:
    """Experimenter page (SPEC §12): the session's protection counters, which are the blocks.csv columns added up
    over the 3 blocks, and a warning when the participant was away for longer than INTEGRITY_AWAY_LIMIT_S
    (x the session's TIME_SCALE) during one post-test problem."""
    rows = [
        integrity_metrics(
            step_indexes(participant, block_index, "training"),
            step_indexes(participant, block_index, "post_test"),
            [e for e in events if e.block_index == block_index],
            step_indexes(participant, block_index, "pre_test"),
        )
        for block_index in range(1, len(participant.blocks) + 1)
    ]
    post_steps = [s["index"] for s in participant.plan if s["type"] == "post_test"]
    longest = max((time_away_s(events, [step]) for step in post_steps), default=0.0)
    limit = round(away_limit(participant), 2)

    def total(*columns):
        return sum(row[column] for row in rows for column in columns)

    return {
        "focus_lost_count": total("focus_lost_count_pre", "focus_lost_count_train", "focus_lost_count_post"),
        "time_away_s": round(total("time_away_s_pre", "time_away_s_train", "time_away_s_post"), 2),
        "screenshot_key_count": total("screenshot_key_count"),
        "paste_blocked_count": total("paste_blocked_count"),
        "fullscreen_exit_count": total("fullscreen_exit_count"),
        "longest_post_away_s": longest,  # the longest time away during one post-test problem
        "away_limit_s": limit,
        "away_warning": longest > limit,
    }


def integrity_by_participant(db: Session, participants: list[Participant]) -> dict[int, dict]:
    """integrity_summary() for several sessions, with a single query."""
    events = db.exec(
        select(Event).where(
            col(Event.type).in_(INTEGRITY_EVENT_TYPES),
            col(Event.participant_id).in_([p.id for p in participants]),
        )
    ).all()
    return {p.id: integrity_summary(p, [e for e in events if e.participant_id == p.id]) for p in participants}


# --- one row per block -----------------------------------------------------------------------------------


def phase_metrics(plan, attempts, role, problem_ids, skipped):
    step_type, _ = PHASES[role]
    planned = [step for step in plan if step["type"] == step_type]
    shape_ok = (
        [step["problem_id"] for step in planned] == problem_ids
        and len({step["index"] for step in planned}) == len(problem_ids)
    )
    observed = {}
    for step in planned:
        index = step["index"]
        matching = [attempt for attempt in attempts if attempt.step_index == index]
        if len(matching) != 1 or index in skipped or step["problem_id"] not in problem_ids:
            continue
        attempt = matching[0]
        mcq = "question_ids" in step
        count = len(step["question_ids"]) if mcq else 4
        if (count > 0 and attempt.problem_id == step["problem_id"] and attempt.role == role
                and attempt.submit_reason in {"submit", "timeout"}
                and type(attempt.score) is int
                and len(attempt.step_results) == count and all(type(value) is bool for value in attempt.step_results)
                and attempt.score == round(100 * sum(attempt.step_results) / count)
                and len(attempt.answers) == count and all(isinstance(value, str) for value in attempt.answers)
                and (not mcq or all(value in ("", "A", "B", "C", "D") for value in attempt.answers))
                and attempt.started_at_ms is not None and attempt.submitted_at_ms is not None
                and attempt.submitted_at_ms >= attempt.started_at_ms):
            observed[step["problem_id"]] = attempt
    planned_indexes = {step["index"] for step in planned}
    unexpected = any(a.role == role and a.step_index not in planned_indexes for a in attempts)
    complete = bool(problem_ids) and shape_ok and not unexpected and len(observed) == len(problem_ids)
    score = None
    if complete:
        score = 100 * sum(sum(a.step_results) for a in observed.values()) / sum(len(a.step_results) for a in observed.values())
    duration = sum(a.submitted_at_ms - a.started_at_ms for a in observed.values()) / 1000 if complete else None
    return {
        f"{role}_expected": len(problem_ids), f"{role}_submitted": len(observed), f"{role}_complete": complete,
        f"{role}_score": score, f"time_{role}_s": duration,
        f"{role}_timeout_count": sum(a.submit_reason == "timeout" for a in observed.values()),
        f"{role}_review_count": sum(a.needs_review for a in observed.values()),
    }, observed


def step_answers(step_type, plan, responses, skipped):
    steps = [step["index"] for step in plan if step["type"] == step_type]
    matching = [response for response in responses if response.step_type == step_type]
    if len(steps) == len(matching) == 1 and matching[0].step_index == steps[0] and steps[0] not in skipped:
        return matching[0].data
    return {}


def measurement_version(protocol_version: str) -> str:
    return {
        config.MCQ_PROTOCOL: MCQ_MEASUREMENT_VERSION,
        config.INTERACTIVE_PROTOCOL: INTERACTIVE_MEASUREMENT_VERSION,
        config.VISUAL_PROTOCOL: VISUAL_MEASUREMENT_VERSION,
    }.get(protocol_version, MEASUREMENT_VERSION)


def block_rows(participant: Participant, attempts: list, responses: list, events: list) -> list[dict]:
    session = session_fields(participant)
    interactive = session["protocol_version"] in config.INTERACTIVE_PROTOCOLS
    mcq = session["protocol_version"] in config.MCQ_PROTOCOLS
    corrected = mcq or session["protocol_version"] == PAPER_PROTOCOL
    legacy = session["protocol_version"] == LEGACY_PROTOCOL or session["protocol_version"].startswith("legacy-")
    skipped = {e.step_index for e in events if e.type == "admin_override" and e.payload.get("action") == "skip_step"}
    rows = []
    for block_index, (version, subtopic) in enumerate(participant.blocks, start=1):
        plan = [step for step in participant.plan if step["block_index"] == block_index]
        block_attempts = [a for a in attempts if a.block_index == block_index]
        block_responses = [r for r in responses if r.block_index == block_index]
        indexes = {s["index"] for s in plan}
        block_events = [e for e in events if e.block_index == block_index or e.step_index in indexes]
        block_skips = skipped.intersection(indexes)
        types = [s["type"] for s in sorted(plan, key=lambda step: step["index"]) if s["type"] != "version_intro"]
        post_count = types.count("post_test")
        pre_form, post_form = None, None
        sequence_valid = None
        if mcq:
            assignment = mcq_blocks(participant.order_letter, participant.rotation, protocol=session["protocol_version"])
            tutor, domain, pre_form, post_form = assignment[block_index - 1]
            objective_ids = {
                "pre": [f"{domain}_pre_{pre_form}_page{page}" for page in (1, 2)],
                "train": [f"{domain}_train{exercise}" for exercise in (1, 2)],
                "post": [f"{domain}_post_{post_form}_page{page}" for page in (1, 2)],
            }
            introduction = ["reference_intro"] if any(s["type"] == "explanations" for s in participant.plan) else []
            sequence_valid = (len(indexes) == len(plan) and (version, subtopic) == (tutor, domain)
                              and [step["type"] for step in plan] == [
                                  *introduction, "pre_test", "pre_test", "version_intro", "training", "training",
                                  "prediction", "post_test", "post_test", "questionnaire",
                              ])
        elif corrected:
            sequence_valid = (len(indexes) == len(plan) and post_count in (1, 2) and types == [
                "pre_test", "training", "training", "prediction", *["post_test"] * post_count, "questionnaire",
            ])
        phases, observations = {}, {}
        for role, (_, suffixes) in PHASES.items():
            if mcq:
                expected = objective_ids[role]
            else:
                if role == "post" and post_count == 1:
                    suffixes = suffixes[:1]
                expected = [f"{ALL_PROBLEM_PREFIXES[subtopic]}_{suffix}" for suffix in suffixes]
                if not corrected and role == "pre":
                    expected = []
            metrics, observations[role] = phase_metrics(plan, block_attempts, role, expected, skipped)
            phases.update(metrics)

        prediction = step_answers("prediction", plan, block_responses, skipped)
        questionnaire = step_answers("questionnaire", plan, block_responses, skipped)
        predicted_correct = None
        if interactive:
            # The raw count from the 0-8 choice. Percentages are derived, never read from the response.
            post_items = sum(len(step.get("question_ids", ())) for step in plan if step["type"] == "post_test")
            predicted_correct = bounded_integer(prediction.get("predicted_correct"), 0, post_items) if post_items else None
            predicted = 100 * predicted_correct / post_items if predicted_correct is not None else None
        else:
            predicted = bounded_integer(prediction.get("predicted"), 0, 100) if corrected else None
        legacy_predicted = bounded_integer(prediction.get("predicted"), 0, 2) if legacy else None
        control = perceived_control(questionnaire) if corrected else None
        manip_check = bounded_integer(questionnaire.get("manip_check"), 1, 7)
        pre_steps, training_steps, post_steps = [
            step_indexes(participant, block_index, step_type) for step_type, _ in PHASES.values()
        ]
        help_measures = (chat_metrics(training_steps, block_events) if legacy and version == "answer_first"
                         else hint_metrics(training_steps, block_events))
        help_log_valid = valid_corrected_help(version, training_steps, block_events) if corrected else None
        invalid_help = help_log_valid is False
        if not phases["train_complete"] or invalid_help:
            help_measures["full_solution_share"] = None
        if corrected:
            help_measures.update(unlock_by_attempt_count=None, unlock_by_timer_count=None)
        if corrected and version == "answer_first":
            help_measures["mean_time_between_hints_s"] = None

        protections = integrity_metrics(training_steps, post_steps, block_events, pre_steps)
        away_warning = any(time_away_s(block_events, [step]) > away_limit(participant)
                           for step in pre_steps + post_steps)
        reasons = [name for name, present in (
            ("admin_skip", block_skips), ("invalid_step_sequence", sequence_valid is False),
            ("invalid_help_log", invalid_help), ("test_away_warning", away_warning),
            ("focus_lost", any(protections[f"focus_lost_count_{role}"] for role in PHASES)),
            ("screenshot_key", protections["screenshot_key_count"]), ("paste_blocked", protections["paste_blocked_count"]),
            ("fullscreen_exit", protections["fullscreen_exit_count"]),
        ) if present]
        post1_id = None if mcq else f"{ALL_PROBLEM_PREFIXES[subtopic]}_post1"
        post2_id = None if mcq else f"{ALL_PROBLEM_PREFIXES[subtopic]}_post2"
        post1, post2 = [observations["post"].get(problem_id) for problem_id in (post1_id, post2_id)]
        post_solved = None
        if not mcq and phases["post_complete"]:
            post_solved = solved_count([a.score for a in observations["post"].values()], phases["post_expected"])
        phases_complete = all(phases[f"{role}_complete"] for role in PHASES)
        valid_block_path = sequence_valid is True and not block_skips
        block_complete = (valid_block_path and help_log_valid and phases_complete and predicted is not None and control is not None
                          and manip_check is not None)
        gain = difference(phases["post_score"], phases["pre_score"]) if valid_block_path and phases_complete else None
        gap = difference(predicted, phases["post_score"]) if valid_block_path else None
        row = {
            **session, "measurement_version": measurement_version(session["protocol_version"]), "number": participant.number,
            "order_letter": participant.order_letter, "rotation": participant.rotation, "session_status": participant.status,
            "block_index": block_index, "version": version, "subtopic": subtopic,
            "block_complete": block_complete, "sequence_valid": sequence_valid, "help_log_valid": help_log_valid,
            "admin_skip_count": len(block_skips),
            "session_admin_skip_count": len(skipped), **phases, **help_measures,
            "pre_form": pre_form, "post_form": post_form,
            "time_gain_s": difference(phases["time_pre_s"], phases["time_post_s"]) if mcq and valid_block_path else None,
            "post_solved": post_solved, "post1_problem_id": post1_id, "post1_score": post1.score if post1 else None,
            "post2_score": post2.score if post2 else None, "learning_gain": gain,
            "matched_learning_gain": difference(post1.score, phases["pre_score"]) if post1 and gain is not None else None,
            "predicted_correct": predicted_correct, "predicted": predicted, "gap": gap, "absolute_gap": abs(gap) if gap is not None else None,
            "perceived_control": control, **{item: questionnaire.get(item) for item in IMI_ITEMS}, "manip_check": manip_check,
            "legacy_predicted_count": legacy_predicted, "legacy_count_gap": difference(legacy_predicted, post_solved),
            "legacy_perceived_control": legacy_control(questionnaire) if legacy else None,
            **protections, "away_warning": away_warning, "integrity_flag": bool(reasons), "integrity_reasons": "|".join(reasons),
            "needs_review": any(a.needs_review for a in block_attempts),
            "train_extension_count": sum(e.type == "time_extended" and e.step_index in training_steps
                                         for e in block_events),
        }
        rows.append(row)
    condition_set = {"system", "learner"} if mcq else {"answer_first", "system", "learner"}
    domain_sets = (set(study_domains(protocol=session["protocol_version"])),) if mcq else (set(PROBLEM_PREFIX), set(LEGACY_PROBLEM_PREFIX))
    session_complete = (
        participant.status == "completed" and not skipped and len(rows) == len(condition_set)
        and all(row["block_complete"] for row in rows)
        and {row["version"] for row in rows} == condition_set
        and {row["subtopic"] for row in rows} in domain_sets
    )
    for row in rows:
        row["session_complete"] = session_complete
    return [{column: row[column] for column in BLOCK_COLUMNS} for row in rows]


# --- loading from the database ----------------------------------------------------------------------

METRIC_EVENT_TYPES = [
    "help_requested", "hint_locked", "hint_unlocked", "llm_message", "problem_shown", "step_started", "admin_override",
    "time_extended", *INTEGRITY_EVENT_TYPES,
]


def participant_block_rows(db: Session, participant: Participant) -> list[dict]:
    attempts = db.exec(select(Attempt).where(Attempt.participant_id == participant.id)).all()
    responses = db.exec(
        select(StepResponse).where(StepResponse.participant_id == participant.id).order_by(StepResponse.id)
    ).all()
    events = db.exec(
        select(Event).where(Event.participant_id == participant.id, col(Event.type).in_(METRIC_EVENT_TYPES))
    ).all()
    return block_rows(participant, attempts, responses, events)


def all_block_rows(db: Session) -> list[dict]:
    """blocks.csv: every participant whose session has started, ordered by participant number."""
    participants = db.exec(
        select(Participant).where(Participant.status != "created").order_by(Participant.number)
    ).all()
    return [row for participant in participants for row in participant_block_rows(db, participant)]
