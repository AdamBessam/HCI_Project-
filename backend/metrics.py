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
- time_to_first_help_s uses the browser clock (problem_shown -> help_requested) when both events
  have it; otherwise the server clock, from step_started.

v2 step A: there is no pre-test any more, so pre_score, gain and time_pre_s are always empty.
Step C removes them and adds the chatbot columns (SPEC §11).
"""

from sqlmodel import Session, col, select

from backend.models import Attempt, Event, Participant, StepResponse
from backend.questionnaires import control_items

FULL_SOLUTION = 4
SOLVED_SCORE = 100

BLOCK_COLUMNS = [
    "participant_code", "number", "order_letter", "rotation", "block_index", "version", "subtopic",
    "pre_score", "train_score", "post_score", "post_solved", "gain",
    "full_solution_share", "jumped_to_solution_count", "highest_level_max", "help_requests", "time_to_first_help_s",
    "predicted", "gap", "perceived_control", "manip_check",
    "time_pre_s", "time_train_s", "time_post_s", "needs_review",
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


def help_metrics(training_steps: list[int], events: list[Event]) -> dict:
    """Tutor use on the training problems of one block (`events`: that block's events)."""
    helps = sorted((e for e in events if e.type == "help_requested"), key=lambda e: e.id)
    levels_by_step = {step: [e.payload["level_shown"] for e in helps if e.step_index == step] for step in training_steps}

    delays = []
    for step in training_steps:
        step_helps = [e for e in helps if e.step_index == step]
        if not step_helps:
            continue
        shown = [e for e in events if e.step_index == step and e.type == "problem_shown"]
        started = [e for e in events if e.step_index == step and e.type == "step_started"]
        if shown:
            start = min(shown, key=lambda e: e.ts_client if e.ts_client is not None else e.ts_server)
        elif started:
            start = started[0]
        else:
            continue
        delays.append(seconds_between(start, step_helps[0]))

    all_levels = [level for levels in levels_by_step.values() for level in levels]
    reached_solution = [FULL_SOLUTION in levels for levels in levels_by_step.values()]
    return {
        "full_solution_share": sum(reached_solution) / len(training_steps) if training_steps else None,
        "jumped_to_solution_count": sum(1 for levels in levels_by_step.values() if levels and levels[0] == FULL_SOLUTION),
        "highest_level_max": max(all_levels, default=0),
        "help_requests": len(helps),
        "time_to_first_help_s": round(mean(delays), 2) if delays else None,
    }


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

        def step_indexes(step_type):
            return [s["index"] for s in participant.plan if s["block_index"] == block_index and s["type"] == step_type]

        pre_scores = scores("pre")
        pre_score = pre_scores[0] if pre_scores else None
        post_score = mean(scores("post"))
        post_solved = solved_count(scores("post"), len(step_indexes("post_test")))
        prediction = answers_of("prediction")
        predicted = prediction["predicted"] if prediction else None
        questionnaire = answers_of("questionnaire")
        training_steps = step_indexes("training")
        block_events = [e for e in events if e.block_index == block_index]

        rows.append(
            {
                "participant_code": participant.code,
                "number": participant.number,
                "order_letter": participant.order_letter,
                "rotation": participant.rotation,
                "block_index": block_index,
                "version": version,
                "subtopic": subtopic,
                "pre_score": pre_score,
                "train_score": mean(scores("train")),
                "post_score": post_score,
                "post_solved": post_solved,
                "gain": difference(post_score, pre_score),
                **help_metrics(training_steps, block_events),
                "predicted": predicted,
                "gap": difference(predicted, post_solved),
                "perceived_control": perceived_control(questionnaire, items),
                "manip_check": questionnaire.get("manip_check") if questionnaire else None,
                "time_pre_s": total_seconds("pre"),
                "time_train_s": total_seconds("train"),
                "time_post_s": total_seconds("post"),
                "needs_review": any(a.needs_review and a.override_score is None for a in block_attempts),
            }
        )
    return rows


# --- loading from the database ----------------------------------------------------------------------

METRIC_EVENT_TYPES = ["help_requested", "problem_shown", "step_started"]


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
