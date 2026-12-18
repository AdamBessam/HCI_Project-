"""A participant's session: creating it, moving from step to step, timers, submissions (SPEC §3-§4).

The server is the source of truth. The current step and the time it started are stored in the
Participant row, so a page refresh resumes exactly where the participant was, with the timer
still counting from the original start. Steps only move forward.

An accepted problem submission is committed before scoring and kept for retries.
"""

import logging
import secrets
import threading
from uuid import uuid4

from sqlmodel import Session, func, select

from backend import config
from backend.content import NUM_BLANKS, Problem
from backend.counterbalance import assign, assign_mcq, blocks_for, mcq_blocks, study_cell
from backend.db import begin_write, now_ms
from backend.dual_domain import study_banks, study_problems
from backend.metrics import valid_corrected_help
from backend.models import Attempt, Event, Participant, ParticipantNumber, StepResponse, StudyAllocation
from backend.plan import build_mcq_plan, build_plan
from backend.provenance import session_provenance
from backend.questionnaires import check_answers
from backend.runner import RunnerUnavailable
from backend.scoring import MCQ_SCORER_VERSION, SCORER_VERSION, score_answers

MAX_BLANK_LENGTH = 500  # characters per blank answer
HINT_LEVELS = (1, 2, 3, 4)  # small hint, hint, detailed hint, full solution (SPEC §6)
FULL_SOLUTION = 4
logger = logging.getLogger(__name__)

# Event types the browser is allowed to send. All other events are logged by the server itself.
# The last 6 are the screenshot and copy protection (SPEC §4.1); focus_lost / focus_back replace visibility_changed.
CLIENT_EVENT_TYPES = {
    "problem_shown", "blank_changed", "reference_opened", "reference_closed", "hint_revisited",
    "copy_attempt", "paste_blocked", "focus_lost", "focus_back", "screenshot_key", "fullscreen_exit",
    "lesson_replay",  # interactive-mcq-v2 / visual-mcq-v3: an explicit Replay of a lesson scene
    "question_viewed",  # visual-mcq-v3: diagnostic navigation between questions inside a timed assessment group
    "magnifier_used",  # visual-mcq-v3: coarse open/close viewing-aid telemetry (no pointer-move stream)
}
LESSON_REPLAY_CONTEXTS = ("lesson", "reference")
QUESTION_VIEW_TRIGGERS = ("initial", "reload", "next", "prev", "jump", "review", "keyboard")
MAGNIFIER_TRIGGERS = ("hover", "pin", "keyboard")

# Event logged when each non-problem step is submitted.
SUBMIT_EVENT_TYPES = {
    "consent": "consent_given",
    "background": "background_submitted",
    "prediction": "prediction_submitted",
    "questionnaire": "questionnaire_submitted",
    "break": "break_ended",
    "debrief": "debrief_submitted",
}

# One lock per session: requests of the same participant run one at a time (this also blocks double
# submissions), while different participants never wait for each other (several run at once, SPEC §3.1).
_session_locks: dict[str, threading.Lock] = {}
_session_locks_guard = threading.Lock()

# Creating a session picks the next free participant number: one creation at a time.
creation_lock = threading.Lock()


def session_lock(token: str) -> threading.Lock:
    """The lock of the session with this token (use it as `with session_lock(token): ...`)."""
    with _session_locks_guard:
        return _session_locks.setdefault(token, threading.Lock())


class StepConflict(Exception):
    """The request is about a step that is not the participant's current step."""


class HelpNotAllowed(Exception):
    """The requested hint level cannot be shown in this block's tutor mode (e.g. skipping a level in `system`)."""


class HintCooldown(Exception):
    def __init__(self, tutor: dict):
        self.tutor = tutor


class ChatNotAllowed(Exception):
    """A chat message outside the training steps of an answer_first block."""


# --- helpers ---------------------------------------------------------------------------


def log_event(db: Session, participant: Participant, event_type: str, payload=None, step_index=None, ts_client=None,
              *, received_at_ms=None):
    step = participant.plan[step_index] if step_index is not None else {}
    event = Event(
        participant_id=participant.id,
        ts_server=now_ms() if received_at_ms is None else received_at_ms,
        ts_client=ts_client,
        type=event_type,
        step_index=step_index,
        block_index=step.get("block_index"),
        problem_id=step.get("problem_id"),
        payload=payload or {},
    )
    db.add(event)
    return event


def current_step(participant: Participant) -> dict:
    return participant.plan[participant.current_step]


# Optional extra time on a practice problem (pilot amendment of 16 Dec 2026): once per practice problem, never on a
# test, so test conditions stay the same for everyone. Logged as a "time_extended" event that moves the deadline.
EXTENSION_S = 60  # before TIME_SCALE
EXTENDABLE_STEPS = {"training"}


def extension_ms(db: Session | None, participant: Participant) -> int:
    """Extra time granted on the current step (0 when none, or when no database session is given)."""
    if db is None or participant.id is None or participant.protocol_version in config.MCQ_PROTOCOLS:
        return 0
    events = db.exec(select(Event).where(Event.participant_id == participant.id,
                                         Event.step_index == participant.current_step,
                                         Event.type == "time_extended")).all()
    return sum(int(event.payload["extra_ms"]) for event in events)


def deadline_ms(participant: Participant, db: Session | None = None) -> int | None:
    """When the current step's timer reaches 0 (None for untimed steps), including a granted extension."""
    step = current_step(participant)
    if step["time_limit_s"] is None or participant.step_started_at_ms is None:
        return None
    return participant.step_started_at_ms + round(step["time_limit_s"] * 1000) + extension_ms(db, participant)


def extend_time(db: Session, participant: Participant, step_index: int) -> int:
    """Grant the one optional extra minute on the current practice problem; returns the new deadline."""
    step = current_step(participant)
    now = now_ms()
    if (participant.protocol_version in config.MCQ_PROTOCOLS
            or step_index != participant.current_step or step["type"] not in EXTENDABLE_STEPS
            or pending_submission(db, participant) is not None):
        raise StepConflict("Extra time is only available on the current practice problem.")
    deadline = deadline_ms(participant, db)
    if deadline is None or now >= deadline:
        raise StepConflict("This problem's time limit has elapsed.")
    if extension_ms(db, participant):
        raise StepConflict("The extra minute has already been used on this problem.")
    extra = round(EXTENSION_S * participant.time_scale * 1000)
    log_event(db, participant, "time_extended", {"extra_ms": extra, "remaining_ms_before": deadline - now}, step_index)
    return deadline + extra


def find_by_token(db: Session, token: str) -> Participant | None:
    return db.exec(select(Participant).where(Participant.token == token)).first()


# --- creating a session ------------------------------------------------------------------


def next_number(db: Session) -> int:
    """Preview the next number, including numbers retired through withdrawal or deletion."""
    sequence = db.get(ParticipantNumber, 1)
    last_assigned = db.exec(select(func.max(Participant.number))).one() or 0
    return max(sequence.last_number if sequence else 0, last_assigned) + 1


def remember_number(db: Session, number: int) -> None:
    sequence = db.get(ParticipantNumber, 1)
    if sequence is None:
        db.add(ParticipantNumber(last_number=number))
    elif sequence.last_number < number:
        sequence.last_number = number


def create_participant(
    db: Session, number=None, order_letter=None, rotation=None, time_scale=None, *, is_pilot=False
) -> Participant:
    """Create the next session. An explicit number can advance the numbering."""
    next_available = next_number(db)
    if number is None:
        number = next_available
    elif number < next_available:
        raise ValueError(f"Participant numbers cannot be reused. Next available number is {next_available}.")
    mcq = config.PROTOCOL_VERSION in config.MCQ_PROTOCOLS
    time_scale = config.TIME_SCALE if time_scale is None else time_scale
    is_pilot = is_pilot or time_scale != 1.0 or (mcq and config.SYNTHETIC_CONTENT)
    allocation = {}
    if mcq and not is_pilot:
        if order_letter is not None or rotation is not None:
            raise ValueError("Only pilots can override the shuffled study assignment.")
        sequence = db.get(StudyAllocation, config.PROTOCOL_VERSION)  # one shuffled sequence per protocol
        if sequence is None:
            seed = config.ALLOCATION_SEED if config.ALLOCATION_SEED is not None else secrets.randbits(62)
            sequence = StudyAllocation(protocol=config.PROTOCOL_VERSION, seed=seed)
            db.add(sequence)
        elif config.ALLOCATION_SEED is not None and sequence.seed != config.ALLOCATION_SEED:
            raise ValueError("ALLOCATION_SEED differs from the seed recorded for this study.")
        sequence.last_slot += 1
        default_order, default_rotation = study_cell(sequence.seed, sequence.last_slot)
        allocation = {"seed": sequence.seed, "slot": sequence.last_slot,
                      "planned_order": default_order, "planned_rotation": default_rotation}
    else:
        default_order, default_rotation, _ = (assign_mcq if mcq else assign)(number)
    order_letter = default_order if order_letter is None else order_letter
    rotation = default_rotation if rotation is None else rotation
    if mcq:
        assignment = mcq_blocks(order_letter, rotation)
        blocks = [(tutor, domain) for tutor, domain, _, _ in assignment]
        plan = build_mcq_plan(assignment, study_problems(), time_scale,
                              include_break=(config.PROTOCOL_VERSION == config.VISUAL_PROTOCOL))
    else:
        blocks = blocks_for(order_letter, rotation)
        plan = build_plan(blocks, time_scale)
    provenance = session_provenance(plan, time_scale, is_pilot)
    remember_number(db, number)

    participant = Participant(
        number=number,
        code=f"P{number:02d}",
        token=secrets.token_urlsafe(9),
        order_letter=order_letter,
        rotation=rotation,
        blocks=blocks,
        plan=plan,
        session_key=str(uuid4()),
        provenance=provenance,
        time_scale=time_scale,
        protocol_version=config.PROTOCOL_VERSION,
        is_pilot=is_pilot,
        created_at_ms=now_ms(),
    )
    db.add(participant)
    db.flush()  # gives participant.id
    log_event(
        db,
        participant,
        "session_created",
        {
            "order_letter": order_letter, "rotation": rotation, "blocks": blocks, "time_scale": time_scale,
            "protocol_version": participant.protocol_version, "is_pilot": participant.is_pilot, **allocation,
        },
    )
    return participant


# --- moving between steps -------------------------------------------------------------------


def start_current_step(db: Session, participant: Participant) -> None:
    now = now_ms()
    participant.step_started_at_ms = now
    step = current_step(participant)
    log_event(db, participant, "step_started", {"type": step["type"]}, step_index=step["index"])
    if step["type"] == "break":
        log_event(db, participant, "break_started", step_index=step["index"])
    if step["type"] == "done":
        participant.status = "completed"
        participant.completed_at_ms = now
        log_event(db, participant, "session_completed", step_index=step["index"])


def ensure_started(db: Session, participant: Participant) -> None:
    """The first time the participant opens their URL, the session (and its first step) starts."""
    if participant.status == "created":
        participant.status = "in_progress"
        participant.started_at_ms = now_ms()
        start_current_step(db, participant)


def advance(db: Session, participant: Participant) -> None:
    participant.current_step += 1
    start_current_step(db, participant)


# --- submissions ----------------------------------------------------------------------------


def answer_count(step):
    return len(step["question_ids"]) if "question_ids" in step else NUM_BLANKS


def validate_choices(problem, answers):
    if problem.is_quiz and any(q.option_ids for q in problem.questions):
        if any(answer and answer not in q.allowed_answers for q, answer in zip(problem.questions, answers)):
            raise ValueError("Select one of the listed options for each answered question.")


def draft_answers(db: Session, participant: Participant, step_index: int) -> list[str]:
    """Last known value of each blank for this step, rebuilt from the blank_changed events."""
    count = answer_count(participant.plan[step_index])
    answers = [""] * count
    events = step_events(db, participant, step_index, "blank_changed")
    for event in events:
        index = event.payload.get("index")
        if isinstance(index, int) and 0 <= index < count:
            answers[index] = str(event.payload.get("value", ""))[:MAX_BLANK_LENGTH]
    return answers


def pending_submission(db: Session, participant: Participant) -> Event | None:
    return db.exec(
        select(Event).where(
            Event.participant_id == participant.id, Event.step_index == participant.current_step,
            Event.type == "problem_submission_pending",
        )
    ).first()


def submitted_attempt(db: Session, participant: Participant, step_index: int) -> Attempt | None:
    return db.exec(select(Attempt).where(
        Attempt.participant_id == participant.id, Attempt.step_index == step_index,
    )).first()


def submit_problem(db: Session, participant: Participant, problem: Problem, pending: Event | None,
                   answers: list[str] | None, received_at_ms: int) -> Attempt:
    """Commit acceptance, grade outside the write transaction, then finalize once."""
    step = current_step(participant)
    participant_id = participant.id
    if pending is None:
        deadline = deadline_ms(participant, db)
        timed_out = deadline is not None and received_at_ms >= deadline
        if timed_out:
            answers = draft_answers(db, participant, step["index"])
        reason = "timeout" if timed_out else "submit"
        submitted_at = deadline if timed_out else received_at_ms
        payload = {"answers": answers, "reason": reason, "submitted_at_ms": submitted_at}
        log_event(db, participant, "problem_submission_pending", payload, step["index"],
                  received_at_ms=received_at_ms)
    else:
        payload = pending.payload
    db.commit()

    try:
        result = score_answers(problem, list(payload["answers"]))
    except RunnerUnavailable:
        raise
    except Exception as exc:
        logger.error("Unexpected grading failure at step %s (%s)", step["index"], type(exc).__name__)
        raise RunnerUnavailable("The submitted answers were saved. Grading is temporarily unavailable.") from exc

    begin_write(db)
    participant = db.get(Participant, participant_id)
    if participant is None:
        raise StepConflict("The session is no longer available.")
    if participant.current_step != step["index"]:
        # Another worker may have finished the same accepted submission while this one was grading.
        attempt = submitted_attempt(db, participant, step["index"])
        if attempt is None:
            raise StepConflict("The submitted step is no longer current.")
        return attempt

    attempt = Attempt(
        participant_id=participant_id,
        step_index=step["index"],
        block_index=step["block_index"],
        problem_id=problem.id,
        role=problem.role,
        answers=list(payload["answers"]),
        step_results=result.step_results,
        score=result.score,
        full_program_passed=result.full_program_passed,
        needs_review=result.needs_review,
        submit_reason=payload["reason"],
        started_at_ms=participant.step_started_at_ms,
        submitted_at_ms=payload["submitted_at_ms"],
    )
    db.add(attempt)
    db.flush()
    log_event(db, participant, "attempt_graded", {
        "attempt_id": attempt.id,
        "scorer_version": MCQ_SCORER_VERSION if "question_ids" in step else SCORER_VERSION,
        "grading_context": result.context,
        "review_reasons": list(result.review_reasons),
        "score_provisional": result.needs_review,
    }, step["index"])
    log_event(db, participant, "problem_submitted",
              {"answers": attempt.answers, "reason": attempt.submit_reason}, step["index"])
    advance(db, participant)
    return attempt


def hint_branches(db: Session, participant: Participant) -> dict[int, str]:
    """interactive-mcq-v2: per part, whether any hint was revealed in either exercise. A help log that fails the
    block's validity rule gives "unknown", so the explanations screen skips that part's reason."""
    help_events = db.exec(select(Event).where(Event.participant_id == participant.id,
                                              Event.type.in_(("help_requested", "hint_locked", "hint_unlocked", "llm_message")))
                          ).all()
    branches = {}
    for block_index, (version, _) in enumerate(participant.blocks, start=1):
        training = [step["index"] for step in participant.plan
                    if step["block_index"] == block_index and step["type"] == "training"]
        events = [event for event in help_events if event.step_index in training or event.block_index == block_index]
        if not valid_corrected_help(version, training, events):
            branches[block_index] = "unknown"
        else:
            opened = any(event.type == "help_requested" for event in events)
            branches[block_index] = "opened" if opened else "not_opened"
    return branches


def answer_context(db: Session, participant: Participant, step: dict) -> dict:
    """What the interactive-mcq-v2 checks need to know about the session (never taken from the browser)."""
    if step["type"] == "reference_intro":
        return {"animated_steps": study_banks()[step["subtopic"]].animated_steps()}
    if step["type"] == "prediction":
        return {"post_items": sum(len(s["question_ids"]) for s in participant.plan
                                  if s["block_index"] == step["block_index"] and s["type"] == "post_test")}
    if step["type"] == "explanations":
        return {"branches": hint_branches(db, participant)}
    return {}


def submit_other_step(db: Session, participant: Participant, data: dict) -> None:
    """Check and store the answers of a non-problem step, then move to the next step.

    Raises questionnaires.InvalidAnswers (a ValueError) if answers are missing or out of range.
    """
    step = current_step(participant)
    interactive = participant.protocol_version in config.INTERACTIVE_PROTOCOLS
    data = check_answers(step["type"], data, mcq=participant.protocol_version in config.MCQ_PROTOCOLS,
                         interactive=interactive, context=answer_context(db, participant, step) if interactive else None,
                         protocol=participant.protocol_version)
    submitted_at = now_ms()
    started_at = participant.step_started_at_ms
    db.add(
        StepResponse(
            participant_id=participant.id,
            step_index=step["index"],
            step_type=step["type"],
            block_index=step["block_index"],
            data=data,
            started_at_ms=started_at,
            submitted_at_ms=submitted_at,
        )
    )
    event_type = SUBMIT_EVENT_TYPES.get(step["type"])
    if event_type:
        event_payload = data
        if step["type"] == "break":
            deadline = deadline_ms(participant, db)
            duration_s = round(max(0, submitted_at - started_at) / 1000, 3) if started_at is not None else None
            event_payload = {
                "duration_s": duration_s,
                "suggested_s": step["time_limit_s"],
                "exceeded_suggested": deadline is not None and submitted_at >= deadline,
            }
        log_event(db, participant, event_type, event_payload, step["index"])
    advance(db, participant)


def submit(db: Session, participant: Participant, problems, step_index: int, answers=None, data=None, *,
           received_at_ms: int, timer_elapsed=False):
    """Handle a submission from the browser for step `step_index`.

    A retry of a graded problem returns its original submission reason without grading again.
    Other out-of-order steps raise StepConflict. Incomplete answers raise ValueError.
    """
    ensure_started(db, participant)
    step = current_step(participant)
    if step_index < participant.current_step:
        attempt = submitted_attempt(db, participant, step_index)
        if attempt is not None:
            return attempt.submit_reason
    if step_index != participant.current_step or step["type"] == "done":
        raise StepConflict("This step is not the current step (it may already have been submitted).")
    if step["problem_id"] is not None:
        pending = pending_submission(db, participant)
        deadline = deadline_ms(participant, db)
        on_time = deadline is None or received_at_ms < deadline
        problem = problems[step["problem_id"]]
        if pending is None and on_time:
            if timer_elapsed and deadline is not None:
                raise StepConflict("The server timer has not elapsed yet.")
            count = answer_count(step)
            if answers is None or len(answers) != count:
                raise ValueError(f"This step needs exactly {count} answers.")
            validate_choices(problem, answers)
        return submit_problem(db, participant, problem, pending, answers,
                              received_at_ms).submit_reason
    else:
        submit_other_step(db, participant, data or {})


def recover_problem_submission(db: Session, participant: Participant, problems) -> bool:
    """Recover a submission interrupted by scoring, or submit the saved draft after expiry."""
    step = current_step(participant)
    deadline = deadline_ms(participant, db)
    now = now_ms()
    if step["problem_id"] is None:
        return False
    pending = pending_submission(db, participant)
    if (deadline is None or now < deadline) and pending is None:
        return False
    submit_problem(db, participant, problems[step["problem_id"]], pending, None, now)
    return True


# --- experimenter actions (admin page) ----------------------------------------------------------


def skip_current_step(db: Session, participant: Participant, step_index: int) -> None:
    """Pilot tool: move to the next step WITHOUT storing any answer for this one (logged as admin_override)."""
    ensure_started(db, participant)
    step = current_step(participant)
    if step_index != participant.current_step or step["type"] == "done":
        raise StepConflict("This step is not the current step (or the session is finished).")
    if pending_submission(db, participant) is not None:
        raise StepConflict("The submitted problem must finish grading before the session can advance.")
    log_event(db, participant, "admin_override", {"action": "skip_step", "step_type": step["type"]}, step["index"])
    advance(db, participant)


def delete_participant(db: Session, participant: Participant) -> None:
    """Delete a session and all of its stored data (attempts, questionnaire answers, events)."""
    remember_number(db, participant.number)
    for table in (Attempt, StepResponse, Event):
        for row in db.exec(select(table).where(table.participant_id == participant.id)).all():
            db.delete(row)
    db.delete(participant)


# --- tutor (training steps only) --------------------------------------------------------------


def level_allowed(mode: str, level: int, revealed: list[int]) -> bool:
    """Check which level a participant may reveal next."""
    if level not in HINT_LEVELS:
        return False
    if mode == "system":
        return level == len(revealed) + 1
    if mode == "answer_first":
        return level == FULL_SOLUTION
    return mode == "learner"


def step_events(db: Session, participant: Participant, step_index: int, event_type: str) -> list[Event]:
    """This step's events of one type, oldest first."""
    return list(
        db.exec(
            select(Event)
            .where(Event.participant_id == participant.id, Event.step_index == step_index, Event.type == event_type)
            .order_by(Event.id)
        ).all()
    )


def tutor_state(participant: Participant, mode: str, problem: Problem, reveals: list[Event], checked_at: int) -> dict:
    levels = sorted({event.payload["level_shown"] for event in reveals})
    policy = participant.provenance["runtime"]["hint_cooldown"]
    available_at = None
    if reveals and policy and mode in policy["conditions"] and len(levels) < len(HINT_LEVELS):
        available_at = reveals[-1].ts_server + policy["effective_interval_ms"]
    media = problem.hint_media or {}
    return {
        "mode": mode,
        "revealed": [{"level": level, "text": problem.hints[str(level)], **media.get(str(level), {})}
                     for level in levels],
        "cooldown": {
            "available_at_ms": available_at,
            "remaining_ms": max(0, available_at - checked_at) if available_at is not None else 0,
        },
    }


def require_current_problem(db: Session, participant: Participant, step_index: int, *, checked_at=None) -> dict:
    step = current_step(participant)
    deadline = deadline_ms(participant, db)
    if step_index != participant.current_step or step["problem_id"] is None:
        raise StepConflict("This step is not the current problem.")
    if checked_at is None:
        checked_at = now_ms()
    if deadline is not None and checked_at >= deadline:
        raise StepConflict("This problem's time limit has elapsed.")
    if pending_submission(db, participant) is not None:
        raise StepConflict("This problem is waiting to be scored.")
    return step


def request_help(db: Session, participant: Participant, problems, step_index: int, level: int, ts_client=None, answers=None):
    """Check and reveal inside the caller's write transaction."""
    checked_at = now_ms()
    step = require_current_problem(db, participant, step_index, checked_at=checked_at)
    if step["type"] != "training":
        raise HelpNotAllowed("Help is only available during training.")
    mode = step["version"]
    problem = problems[step["problem_id"]]
    reveals = step_events(db, participant, step_index, "help_requested")
    tutor = tutor_state(participant, mode, problem, reveals, checked_at)
    levels = [hint["level"] for hint in tutor["revealed"]]
    if level in levels:
        return tutor
    if not level_allowed(mode, level, levels):
        raise HelpNotAllowed(f"Level {level} cannot be shown now (mode '{mode}', already shown: {levels}).")
    if tutor["cooldown"]["remaining_ms"] > 0:
        raise HintCooldown(tutor)
    answers = list(answers) if answers is not None else draft_answers(db, participant, step_index)
    if "question_ids" in step:
        if len(answers) != answer_count(step):
            raise ValueError("The hint request must include one answer slot per question.")
        validate_choices(problem, answers)
    elif len(answers) != NUM_BLANKS:
        raise ValueError("The hint request must include four answer slots.")
    payload = {"mode": mode, "level_shown": level, "answers": answers}
    reveals.append(log_event(db, participant, "help_requested", payload, step_index, ts_client, received_at_ms=checked_at))
    return tutor_state(participant, mode, problem, reveals, checked_at)


# --- historical chatbot (chat.py) ---------------------------------------------------------------


def is_chat_step(step: dict) -> bool:
    return step["type"] == "training" and step["version"] == "answer_first"


def chat_events(db: Session, participant: Participant, step_index: int | None = None) -> list[Event]:
    """The participant's llm_message events (one per exchange), oldest first; only this step's if given."""
    statement = select(Event).where(Event.participant_id == participant.id, Event.type == "llm_message")
    if step_index is not None:
        statement = statement.where(Event.step_index == step_index)
    return list(db.exec(statement.order_by(Event.id)).all())


def chat_messages_sent(db: Session, participant: Participant) -> int:
    """Messages that count towards LLM_MAX_MESSAGES_PER_STUDENT: all of them except failed calls."""
    return sum(1 for event in chat_events(db, participant) if not event.payload.get("error"))


def chat_history(db: Session, participant: Participant, step_index: int) -> list[dict]:
    """This problem's completed exchanges, as chat messages (the history resets for each problem)."""
    messages = []
    for event in chat_events(db, participant, step_index):
        if event.payload.get("error") or event.payload.get("cancelled"):
            continue
        messages.append({"role": "user", "text": event.payload["participant_text"]})
        messages.append({"role": "assistant", "text": event.payload["assistant_text"]})
    return messages


def chat_limit_reached(db: Session, participant: Participant) -> bool:
    return chat_messages_sent(db, participant) >= config.LLM_MAX_MESSAGES_PER_STUDENT


def store_client_events(db: Session, participant: Participant, events: list[dict]) -> int:
    """Store a batch of events sent by the browser. Unknown event types are ignored."""
    received_at = now_ms()
    deadline = deadline_ms(participant, db)
    step = current_step(participant)
    draft_open = deadline is not None and received_at < deadline and pending_submission(db, participant) is None
    stored = 0
    for event in events:
        if event["type"] not in CLIENT_EVENT_TYPES:
            continue
        step_index = event.get("step_index")
        if not (isinstance(step_index, int) and 0 <= step_index < len(participant.plan)):
            step_index = None
        payload = event.get("payload") or {}
        if event["type"] == "lesson_replay":
            lesson = []
            allowed_contexts = ("lesson",) if participant.protocol_version == config.VISUAL_PROTOCOL else LESSON_REPLAY_CONTEXTS
            if participant.protocol_version in config.INTERACTIVE_PROTOCOLS and step_index is not None:
                observed = participant.plan[step_index]
                if observed["block_index"] and step_index <= participant.current_step:
                    lesson = [entry.id for entry in study_banks()[observed["subtopic"]].lesson if entry.play]
            if payload.get("step") not in lesson or payload.get("context") not in allowed_contexts:
                continue
            payload = {"step": payload["step"], "context": payload["context"]}
        if event["type"] in {"reference_opened", "reference_closed", "hint_revisited"}:
            if participant.protocol_version not in config.MCQ_PROTOCOLS or step_index is None:
                continue
            observed = participant.plan[step_index]
            if not observed["block_index"] or step_index > participant.current_step:
                continue
            if event["type"] == "hint_revisited":
                level = payload.get("level")
                reveals = step_events(db, participant, step_index, "help_requested")
                if type(level) is not int or not any(e.payload["level_shown"] == level for e in reveals):
                    continue
                payload = {"level": level}
            else:
                payload = {}
        if event["type"] == "question_viewed":
            if participant.protocol_version != config.VISUAL_PROTOCOL or step_index is None:
                continue
            observed = participant.plan[step_index]
            qids = observed.get("question_ids") or []
            idx = payload.get("index")
            from_idx = payload.get("from_index")
            trigger = payload.get("trigger")
            visit = payload.get("visit")
            answered = payload.get("answered")
            if (observed.get("type") not in ("pre_test", "post_test")
                    or step_index > participant.current_step
                    or type(idx) is not int or not 0 <= idx < len(qids)
                    or payload.get("question_id") != qids[idx]
                    or (from_idx is not None and (type(from_idx) is not int or not 0 <= from_idx < len(qids)))
                    or trigger not in QUESTION_VIEW_TRIGGERS
                    or type(visit) is not int or visit < 1 or visit > 1000
                    or type(answered) is not bool):
                continue
            payload = {
                "index": idx,
                "question_id": qids[idx],
                "from_index": from_idx,
                "trigger": trigger,
                "visit": visit,
                "answered": answered,
            }
        if event["type"] == "magnifier_used":
            if participant.protocol_version != config.VISUAL_PROTOCOL or step_index is None:
                continue
            observed = participant.plan[step_index]
            trigger = payload.get("trigger")
            q_index = payload.get("question_index")
            qids = observed.get("question_ids") or []
            if (not observed.get("block_index")
                    or step_index > participant.current_step
                    or trigger not in MAGNIFIER_TRIGGERS
                    or (q_index is not None and (type(q_index) is not int or not 0 <= q_index < len(qids)))):
                continue
            payload = {
                "trigger": trigger,
                "question_index": q_index,
            }
        if event["type"] == "blank_changed":
            # Use server receipt time. Client timestamps are only for analysis.
            if (step_index != participant.current_step or not draft_open
                    or type(payload.get("index")) is not int or not 0 <= payload["index"] < answer_count(step)
                    or not isinstance(payload.get("value"), str) or len(payload["value"]) > MAX_BLANK_LENGTH):
                continue
            if "question_ids" in step and payload["value"] not in ("", "A", "B", "C", "D"):
                continue
        log_event(db, participant, event["type"], payload, step_index, event.get("ts_client"),
                  received_at_ms=received_at)
        stored += 1
    return stored


# --- what the browser receives ---------------------------------------------------------------


def public_problem(problem: Problem) -> dict:
    """The parts of a problem the browser may see: never the reference blanks, tests, hints or quiz answers."""
    if problem.is_quiz:
        return {
            "id": problem.id, "kind": "quiz", "title": problem.title, "statement": problem.statement,
            "questions": [{"prompt": q.prompt, "options": q.options,
                           **({"id": q.id, "option_ids": q.option_ids} if q.id else {}),
                           **({"visual": q.visual} if q.visual else {}),
                           **({"option_visuals": q.option_visuals} if q.option_visuals else {})} for q in problem.questions],
            "skeleton": "", "example_call": "", "example_result": "", "example_note": None,
            **({"visual": problem.visual} if problem.visual else {}),
        }
    if problem.example_display is not None:
        example_call, example_result = problem.example_display.call, problem.example_display.result
    else:
        arguments = ", ".join(repr(arg) for arg in problem.example.args)
        example_call, example_result = f"{problem.function_name}({arguments})", repr(problem.example.expected)
    return {
        "id": problem.id,
        "kind": "code",
        "title": problem.title,
        "statement": problem.statement,
        "skeleton": problem.skeleton,
        "example_call": example_call,
        "example_result": example_result,
        "example_note": problem.example_note,
    }


def build_state(db: Session, participant: Participant, problems) -> dict:
    """Everything the browser needs to render the current step."""
    step = current_step(participant)
    deadline = deadline_ms(participant, db)
    checked_at = now_ms()
    mcq = participant.protocol_version in config.MCQ_PROTOCOLS
    interactive = participant.protocol_version in config.INTERACTIVE_PROTOCOLS
    visual = participant.protocol_version == config.VISUAL_PROTOCOL
    state = {
        "status": participant.status,
        "session_key": participant.session_key,
        "participant_code": participant.code,  # for the watermark on problem screens (SPEC §4.1)
        "step": {
            "index": step["index"],
            "type": step["type"],
            "block_index": step["block_index"],
            "version": step["version"],
            "time_limit_s": step["time_limit_s"],
        },
        "total_steps": len(participant.plan),
        "ask_manip_check": True,
        "protocol_version": participant.protocol_version,
        "is_pilot": participant.is_pilot,
        "remaining_ms": None if deadline is None else max(0, deadline - checked_at),
        "extension": None,
        "problem": None,
        "draft_answers": None,
        "tutor": None,
    }
    if mcq:
        state["block_count"] = len(participant.blocks)
        if step["type"] == "explanations":
            state["domain_titles"] = [study_banks()[domain].title for _, domain in participant.blocks]
            if interactive:
                branches = hint_branches(db, participant)
                # After both blocks: the condition of each part orders the preference labels as experienced.
                state["hint_use"] = [{"part": part, "domain": domain, "title": study_banks()[domain].title,
                                      "tutor": tutor, "opened": {"opened": True, "not_opened": False}.get(branches[part])}
                                     for part, (tutor, domain) in enumerate(participant.blocks, start=1)]
        state["step"].update({key: step[key] for key in ("page",) if key in step})
        if step["block_index"] is not None:
            bank = study_banks()[step["subtopic"]]
            state["domain_title"] = bank.title
            state["domain"] = bank.id
            state["reference"] = bank.reference.model_dump()
            if interactive:
                # visual-mcq-v3 keeps the reference drawer rules-only during checks and practice.
                if not visual or step["type"] == "reference_intro":
                    state["lesson"] = bank.public_lesson()
                if step["type"] == "prediction":
                    state["post_items"] = answer_context(db, participant, step)["post_items"]
    if step["problem_id"] is not None:
        problem = problems[step["problem_id"]]
        state["problem"] = public_problem(problem)
        state["draft_answers"] = draft_answers(db, participant, step["index"])
        if not mcq and step["type"] in EXTENDABLE_STEPS:
            used = extension_ms(db, participant) > 0
            state["extension"] = {"used": used, "available": not used and deadline is not None and checked_at < deadline,
                                  "seconds": round(EXTENSION_S * participant.time_scale)}
        if step["type"] == "training":
            reveals = step_events(db, participant, step["index"], "help_requested")
            state["tutor"] = tutor_state(participant, step["version"], problem, reveals, checked_at)
    return state
