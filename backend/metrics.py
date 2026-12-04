"""Derived metrics: one row per participant x block (blocks.csv, SPEC §11).

`block_rows()` is a pure function of a participant's attempts, responses and events, so it can be
tested on a hand-made session without a database. `participant_block_rows()` and `all_block_rows()`
load the data from the database.

Rules worth knowing when reading the CSV:
- Scores use the experimenter's override_score when there is one.
- A missing value (step skipped, session not finished) is left empty, never replaced by 0.
- post_solved counts the post-test problems with a final score of 100. It is empty unless both
  post-test problems were submitted, and gap = predicted - post_solved (both 0-2).
- perceived_control reverses the items whose `reversed` flag is true in content/texts.json.
- needs_review is true only for attempts that need review AND have no override yet.
- time_to_first_help_s starts at problem_shown (browser clock) when the browser sent it, otherwise at
  step_started (server clock); both ends use the browser clock when they both have it.

Help measures, which depend on the version:
- system / learner (hint buttons, help_requested events): full_solution_share = share of the 2 training
  problems where level 4 was shown; jumped_to_solution_count = problems where the first click showed
  level 4; highest_level_max = highest level shown (0 = no help); help_requests = clicks.
  unlock_by_attempt_count / unlock_by_timer_count = hint_unlocked events by reason (SPEC §6.1.1; only the
  system tutor has locks, so they are 0 for learner); mean_time_between_hints_s = mean of every gap between
  two consecutive hints on the same training problem (empty if no problem had 2 hints).
  The llm_* columns are empty.
- answer_first (the chatbot, llm_message events): full_solution_share = share of the 2 training problems
  where a reply had contains_solution = true; jumped_to_solution_count = problems where the FIRST reply
  (the first message that did not fail) had it; highest_level_max is empty (not applicable);
  help_requests = participant messages (all of them, failed or cancelled ones too);
  time_to_first_help_s = time to the first message; the unlock and time-between-hints columns are empty.
  llm_messages = the same count; llm_mean_latency_ms = mean over complete replies (not failed, not
  cancelled); llm_cost_usd = estimated from the token counts and the configured prices (failed and
  cancelled calls report no tokens, so they cost 0 here).
  contains_solution is computed a few seconds after each reply; an export taken during those seconds
  counts that reply as "no solution".

Protection measures (SPEC §4.1), the same in every version:
- focus_lost_count_train / _post = focus_lost events on the block's training / post-test problems.
- time_away_s_train / _post = the time away sent with focus_back (browser clock, from losing the window to getting
  it back). The browser logs focus_back on the step where the window was lost, so a time away that goes on after
  the problem ended (e.g. the timer submitted it) still counts for that problem. A window lost and never got back
  (page closed) is counted in focus_lost_count but adds no time.
- screenshot_key_count, paste_blocked_count, fullscreen_exit_count = those events in the block (the browser sends
  them on problem screens only, so in practice: the training and post-test problems).
"""

from sqlmodel import Session, col, select

from backend import config, llm
from backend.models import Attempt, Event, Participant, StepResponse
from backend.questionnaires import control_items

FULL_SOLUTION = 4
SOLVED_SCORE = 100

BLOCK_COLUMNS = [
    "participant_code", "number", "order_letter", "rotation", "block_index", "version", "subtopic",
    "train_score", "post_score", "post_solved",
    "full_solution_share", "jumped_to_solution_count", "highest_level_max", "help_requests", "time_to_first_help_s",
    "unlock_by_attempt_count", "unlock_by_timer_count", "mean_time_between_hints_s",
    "predicted", "gap", "perceived_control", "manip_check",
    "llm_messages", "llm_mean_latency_ms", "llm_cost_usd",
    "time_train_s", "time_post_s",
    "focus_lost_count_train", "time_away_s_train", "focus_lost_count_post", "time_away_s_post",
    "screenshot_key_count", "paste_blocked_count", "fullscreen_exit_count",
    "needs_review",
]


def final_score(attempt: Attempt) -> int:
    """The score used in the analysis: the experimenter's override if set, otherwise the automatic score."""
    return attempt.score if attempt.override_score is None else attempt.override_score


def mean(values: list) -> float | None:
    return sum(values) / len(values) if values else None


def difference(a, b):
    return None if a is None or b is None else a - b


def seconds_between(start: Event, end: Event) -> float:
    """Browser clock when both events have it, otherwise server clock."""
    if start.ts_client is not None and end.ts_client is not None:
        return (end.ts_client - start.ts_client) / 1000
    return (end.ts_server - start.ts_server) / 1000


def perceived_control(answers: dict | None, items: list[dict]) -> float | None:
    """Mean of the perceived-control items answered, each reversed (8 - x) when its `reversed` flag is true."""
    if not answers:
        return None
    values = []
    for item in items:
        if item["id"] in answers:
            value = answers[item["id"]]
            values.append(8 - value if item["reversed"] else value)
    return round(mean(values), 3) if values else None


def solved_count(post_scores: list[int], post_problems: int) -> int | None:
    """Number of post-test problems solved completely; None unless every post-test problem was submitted."""
    if len(post_scores) != post_problems:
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
            delays.append(seconds_between(start, help_event))
    return round(mean(delays), 2) if delays else None


NO_LLM = {"llm_messages": None, "llm_mean_latency_ms": None, "llm_cost_usd": None}


def hint_metrics(training_steps: list[int], events: list[Event]) -> dict:
    """system / learner: tutor use on the training problems of one block (`events`: that block's events)."""
    helps = sorted((e for e in events if e.type == "help_requested"), key=lambda e: e.id)
    levels_by_step = {step: [e.payload["level_shown"] for e in helps if e.step_index == step] for step in training_steps}
    first_help = {}
    gaps = []  # seconds between two consecutive hints on the same problem
    for step in training_steps:
        step_helps = [e for e in helps if e.step_index == step]
        if step_helps:
            first_help[step] = step_helps[0]
        gaps += [seconds_between(before, after) for before, after in zip(step_helps, step_helps[1:])]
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


def sent_at(message: Event) -> Event:
    """When a chat message was SENT. llm_message is logged when the reply ends, so its server time minus the
    latency is the sending time; the browser time (ts_client) is already the sending time."""
    return Event(ts_server=message.ts_server - (message.payload.get("latency_ms") or 0), ts_client=message.ts_client)


def chat_metrics(training_steps: list[int], events: list[Event]) -> dict:
    """answer_first: the same help measures, from the chat, plus the llm_* columns (`events`: that block's events)."""
    messages = sorted((e for e in events if e.type == "llm_message"), key=lambda e: e.id)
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
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else 0.0


def time_away_s(events: list[Event], steps: list[int]) -> float:
    """Total seconds away from the window on these steps."""
    return round(sum(away_ms(e) for e in events if e.type == "focus_back" and e.step_index in steps) / 1000, 2)


def integrity_metrics(training_steps: list[int], post_steps: list[int], events: list[Event]) -> dict:
    """The 7 protection columns of one block (`events`: that block's events)."""

    def count(event_type, steps=None):
        return sum(1 for e in events if e.type == event_type and (steps is None or e.step_index in steps))

    return {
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


def integrity_summary(participant: Participant, events: list[Event]) -> dict:
    """Experimenter page (SPEC §12): the session's protection counters, which are the blocks.csv columns added up
    over the 3 blocks, and a warning when the participant was away for longer than INTEGRITY_AWAY_LIMIT_S
    (x the session's TIME_SCALE) during one post-test problem."""
    rows = [
        integrity_metrics(
            step_indexes(participant, block_index, "training"),
            step_indexes(participant, block_index, "post_test"),
            [e for e in events if e.block_index == block_index],
        )
        for block_index in range(1, len(participant.blocks) + 1)
    ]
    post_steps = [s["index"] for s in participant.plan if s["type"] == "post_test"]
    longest = max((time_away_s(events, [step]) for step in post_steps), default=0.0)
    limit = round(config.INTEGRITY_AWAY_LIMIT_S * participant.time_scale, 2)

    def total(*columns):
        return sum(row[column] for row in rows for column in columns)

    return {
        "focus_lost_count": total("focus_lost_count_train", "focus_lost_count_post"),
        "time_away_s": round(total("time_away_s_train", "time_away_s_post"), 2),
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


def block_rows(participant: Participant, attempts: list, responses: list, events: list) -> list[dict]:
    """The 3 rows (one per block) of blocks.csv for one participant."""
    items = control_items()
    rows = []
    for block_index, (version, subtopic) in enumerate(participant.blocks, start=1):
        block_attempts = [a for a in attempts if a.block_index == block_index]

        def scores(role):
            return [final_score(a) for a in block_attempts if a.role == role]

        def total_seconds(role):
            durations = [(a.submitted_at_ms - a.started_at_ms) / 1000 for a in block_attempts if a.role == role]
            return round(sum(durations), 2) if durations else None

        def answers_of(step_type):
            matching = [r for r in responses if r.block_index == block_index and r.step_type == step_type]
            return matching[-1].data if matching else None

        training_steps = step_indexes(participant, block_index, "training")
        post_steps = step_indexes(participant, block_index, "post_test")
        post_solved = solved_count(scores("post"), len(post_steps))
        prediction = answers_of("prediction")
        predicted = prediction["predicted"] if prediction else None
        questionnaire = answers_of("questionnaire")
        block_events = [e for e in events if e.block_index == block_index]
        if version == "answer_first":
            help_measures = chat_metrics(training_steps, block_events)
        else:
            help_measures = hint_metrics(training_steps, block_events)

        row = {
            "participant_code": participant.code,
            "number": participant.number,
            "order_letter": participant.order_letter,
            "rotation": participant.rotation,
            "block_index": block_index,
            "version": version,
            "subtopic": subtopic,
            "train_score": mean(scores("train")),
            "post_score": mean(scores("post")),
            "post_solved": post_solved,
            **help_measures,
            "predicted": predicted,
            "gap": difference(predicted, post_solved),
            "perceived_control": perceived_control(questionnaire, items),
            "manip_check": questionnaire.get("manip_check") if questionnaire else None,
            "time_train_s": total_seconds("train"),
            "time_post_s": total_seconds("post"),
            **integrity_metrics(training_steps, post_steps, block_events),
            "needs_review": any(a.needs_review and a.override_score is None for a in block_attempts),
        }
        rows.append({column: row[column] for column in BLOCK_COLUMNS})
    return rows


# --- loading from the database ----------------------------------------------------------------------

METRIC_EVENT_TYPES = [
    "help_requested", "hint_unlocked", "llm_message", "problem_shown", "step_started", *INTEGRITY_EVENT_TYPES,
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
