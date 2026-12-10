"""A participant's session: creating it, moving from step to step, timers, submissions (SPEC §3-§4).

The server is the source of truth. The current step and the time it started are stored in the
Participant row, so a page refresh resumes exactly where the participant was, with the timer
still counting from the original start. Steps only move forward.

All functions take an open database session and leave the commit to the caller (the routes).
"""

import secrets
import threading

from sqlmodel import Session, func, select

from backend import config
from backend.content import NUM_BLANKS, Problem
from backend.counterbalance import assign, blocks_for
from backend.db import now_ms
from backend.models import Attempt, Event, Participant, StepResponse
from backend.plan import build_plan
from backend.questionnaires import check_answers
from backend.scoring import score_answers

GRACE_MS = 5000  # a problem submitted up to 5 s after its deadline still counts as "submit"
MAX_BLANK_LENGTH = 500  # characters per blank answer
HINT_LEVELS = (1, 2, 3, 4)  # small hint, hint, detailed hint, full solution (SPEC §6)
FULL_SOLUTION = 4  # the last level: no lock after it (SPEC §6.1.1)

# Event types the browser is allowed to send. All other events are logged by the server itself.
# The last 6 are the screenshot and copy protection (SPEC §4.1); focus_lost / focus_back replace visibility_changed.
CLIENT_EVENT_TYPES = {
    "problem_shown", "blank_changed",
    "copy_attempt", "paste_blocked", "focus_lost", "focus_back", "screenshot_key", "fullscreen_exit",
}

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


class HintLocked(Exception):
    """`system` mode: the next hint is still locked, the participant must try the last one first (SPEC §6.1.1).

    `lock` is the lock state for the browser (see lock_state), so it can show the right countdown.
    """

    def __init__(self, lock: dict):
        super().__init__("Try this hint first: the next hint is still locked.")
        self.lock = lock


class ChatNotAllowed(Exception):
    """A chat message outside the training steps of an answer_first block."""


# --- helpers ---------------------------------------------------------------------------


def log_event(db: Session, participant: Participant, event_type: str, payload=None, step_index=None, ts_client=None):
    step = participant.plan[step_index] if step_index is not None else {}
    event = Event(
        participant_id=participant.id,
        ts_server=now_ms(),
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


def deadline_ms(participant: Participant) -> int | None:
    """When the current step's timer reaches 0 (None for untimed steps)."""
    step = current_step(participant)
    if step["time_limit_s"] is None or participant.step_started_at_ms is None:
        return None
    return participant.step_started_at_ms + round(step["time_limit_s"] * 1000)


def find_by_token(db: Session, token: str) -> Participant | None:
    return db.exec(select(Participant).where(Participant.token == token)).first()


# --- creating a session ------------------------------------------------------------------


def next_number(db: Session) -> int:
    """The next free participant number (1 for the first participant)."""
    return (db.exec(select(func.max(Participant.number))).one() or 0) + 1


def create_participant(db: Session, number=None, order_letter=None, rotation=None, time_scale=None) -> Participant:
    """Create the next participant (or participant `number`), with an optional order/rotation override."""
    if number is None:
        number = next_number(db)
    default_order, default_rotation, _ = assign(number)
    order_letter = default_order if order_letter is None else order_letter
    rotation = default_rotation if rotation is None else rotation
    time_scale = config.TIME_SCALE if time_scale is None else time_scale
    blocks = blocks_for(order_letter, rotation)

    participant = Participant(
        number=number,
        code=f"P{number:02d}",
        token=secrets.token_urlsafe(9),
        order_letter=order_letter,
        rotation=rotation,
        blocks=blocks,
        plan=build_plan(blocks, time_scale),
        time_scale=time_scale,
        created_at_ms=now_ms(),
    )
    db.add(participant)
    db.flush()  # gives participant.id
    log_event(
        db,
        participant,
        "session_created",
        {"order_letter": order_letter, "rotation": rotation, "blocks": blocks, "time_scale": time_scale},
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


def draft_answers(db: Session, participant: Participant, step_index: int) -> list[str]:
    """Last known value of each blank for this step, rebuilt from the blank_changed events."""
    answers = [""] * NUM_BLANKS
    events = db.exec(
        select(Event)
        .where(Event.participant_id == participant.id, Event.step_index == step_index, Event.type == "blank_changed")
        .order_by(Event.id)
    ).all()
    for event in events:
        index = event.payload.get("index")
        if isinstance(index, int) and 0 <= index < NUM_BLANKS:
            answers[index] = str(event.payload.get("value", ""))[:MAX_BLANK_LENGTH]
    return answers


def submit_problem(db: Session, participant: Participant, problems: dict[str, Problem], answers, reason) -> Attempt:
    """Score and store the current problem, then move to the next step."""
    step = current_step(participant)
    problem = problems[step["problem_id"]]
    now = now_ms()
    deadline = deadline_ms(participant)
    if deadline is not None and now > deadline + GRACE_MS:
        reason = "timeout"  # the browser was too late: the server forces the timeout
    # A system-mode hint lock whose timer ran out before the problem ended is logged now (SPEC §6.1.1).
    check_unlock(db, participant, step["index"], now if deadline is None else min(now, deadline))

    result = score_answers(problem, answers)
    attempt = Attempt(
        participant_id=participant.id,
        step_index=step["index"],
        block_index=step["block_index"],
        problem_id=problem.id,
        role=problem.role,
        answers=list(answers),
        step_results=result.step_results,
        score=result.score,
        full_program_passed=result.full_program_passed,
        needs_review=result.needs_review,
        submit_reason=reason,
        started_at_ms=participant.step_started_at_ms,
        submitted_at_ms=now,
    )
    db.add(attempt)
    log_event(db, participant, "problem_submitted", {"answers": list(answers), "reason": reason}, step["index"])
    advance(db, participant)
    return attempt


def submit_other_step(db: Session, participant: Participant, data: dict) -> None:
    """Check and store the answers of a non-problem step, then move to the next step.

    Raises questionnaires.InvalidAnswers (a ValueError) if answers are missing or out of range.
    """
    step = current_step(participant)
    data = check_answers(step["type"], data)
    db.add(
        StepResponse(
            participant_id=participant.id,
            step_index=step["index"],
            step_type=step["type"],
            block_index=step["block_index"],
            data=data,
            started_at_ms=participant.step_started_at_ms,
            submitted_at_ms=now_ms(),
        )
    )
    event_type = SUBMIT_EVENT_TYPES.get(step["type"])
    if event_type:
        log_event(db, participant, event_type, data, step["index"])
    advance(db, participant)


def submit(db: Session, participant: Participant, problems, step_index: int, answers=None, reason="submit", data=None):
    """Handle a submission from the browser for step `step_index`.

    Raises StepConflict if that step is not the current one (double click, old tab...),
    and ValueError if the answers are incomplete (4 blanks for a problem, see questionnaires.py otherwise).
    """
    ensure_started(db, participant)
    step = current_step(participant)
    if step_index != participant.current_step or step["type"] == "done":
        raise StepConflict("This step is not the current step (it may already have been submitted).")
    if step["problem_id"] is not None:
        if answers is None or len(answers) != NUM_BLANKS:
            raise ValueError(f"A problem step needs exactly {NUM_BLANKS} answers.")
        submit_problem(db, participant, problems, answers, reason)
    else:
        submit_other_step(db, participant, data or {})


def force_timeout_if_late(db: Session, participant: Participant, problems) -> bool:
    """If the browser never submitted a timed problem (closed tab, crash...), submit the last known answers."""
    step = current_step(participant)
    deadline = deadline_ms(participant)
    if step["problem_id"] is None or deadline is None or now_ms() <= deadline + GRACE_MS:
        return False
    submit_problem(db, participant, problems, draft_answers(db, participant, step["index"]), "timeout")
    return True


# --- experimenter actions (admin page) ----------------------------------------------------------


def skip_current_step(db: Session, participant: Participant, step_index: int) -> None:
    """Pilot tool: move to the next step WITHOUT storing any answer for this one (logged as admin_override)."""
    ensure_started(db, participant)
    step = current_step(participant)
    if step_index != participant.current_step or step["type"] == "done":
        raise StepConflict("This step is not the current step (or the session is finished).")
    log_event(db, participant, "admin_override", {"action": "skip_step", "step_type": step["type"]}, step["index"])
    advance(db, participant)


def delete_participant(db: Session, participant: Participant) -> None:
    """Delete a session and all of its stored data (attempts, questionnaire answers, events)."""
    for table in (Attempt, StepResponse, Event):
        for row in db.exec(select(table).where(table.participant_id == participant.id)).all():
            db.delete(row)
    db.delete(participant)


def delete_all_participants(db: Session) -> int:
    """Delete every session and all stored data. Returns the number of deleted sessions."""
    participants = db.exec(select(Participant)).all()
    for participant in participants:
        delete_participant(db, participant)
    return len(participants)


# --- tutor (training steps only) --------------------------------------------------------------


def level_allowed(mode: str, level: int, revealed: list[int]) -> bool:
    """Can `level` be shown now, given the levels already shown on this problem? (SPEC §6.1)

    system:       only the next level, in order 1 -> 2 -> 3 -> 4 (and only once the last hint's lock is
                  open, see "try each hint first" below).
    learner:      any level, any time.
    answer_first: never. Version 1 is the chatbot (§6.2) and never falls back to the stored hints.
    """
    if level not in HINT_LEVELS:
        return False
    if mode == "system":
        return level == len(revealed) + 1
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


def revealed_levels(db: Session, participant: Participant, step_index: int) -> list[int]:
    """Hint levels already shown on this step, rebuilt from the help_requested events (so they survive a refresh)."""
    return sorted({event.payload["level_shown"] for event in step_events(db, participant, step_index, "help_requested")})


def hints_for_levels(problem: Problem, levels: list[int]) -> list[dict]:
    return [{"level": level, "text": problem.hints[str(level)]} for level in levels]


# --- system mode: try each hint before the next one (SPEC §6.1.1) --------------------------------------
#
# After levels 1-3 the "Ask the tutor for help" button is locked. The lock opens (hint_unlocked is logged)
# with an ATTEMPT (blanks different from those when the hint was shown, sent by a Run) or with the TIMER
# (HINT_UNLOCK_SECONDS x TIME_SCALE after the hint). Everything is rebuilt from the events, so a refresh
# restores the lock and its countdown.


def unlock_delay_ms(participant: Participant) -> int:
    """How long the button stays locked without an attempt: HINT_UNLOCK_SECONDS, scaled like every timer."""
    return round(config.HINT_UNLOCK_SECONDS * participant.time_scale * 1000)


def closed_lock(db: Session, participant: Participant, step_index: int) -> Event | None:
    """The help_requested event of the hint whose lock is still closed, or None (no lock, or already open).

    Only `system` training steps have locks: one after each of levels 1-3, none after level 4.
    The lock stays closed until check_unlock logs hint_unlocked for that level.
    """
    step = participant.plan[step_index]
    if step["type"] != "training" or step["version"] != "system":
        return None
    shown = step_events(db, participant, step_index, "help_requested")
    if not shown or shown[-1].payload["level_shown"] == FULL_SOLUTION:
        return None
    level = shown[-1].payload["level_shown"]
    if any(e.payload.get("level") == level for e in step_events(db, participant, step_index, "hint_unlocked")):
        return None
    return shown[-1]


def check_unlock(db: Session, participant: Participant, step_index: int, now: int, answers=None, ran=False) -> None:
    """Open the lock (log hint_unlocked) if its timer ran out by `now`, or if `answers` are an attempt.

    An attempt: blanks different from those when the hint was shown, sent by a Run (`ran`), or sent by any
    request when HINT_UNLOCK_REQUIRES_RUN is false. The timer is checked first: if it had already run out,
    the timer is what unlocked the button.
    """
    shown = closed_lock(db, participant, step_index)
    if shown is None:
        return
    delay = unlock_delay_ms(participant)
    changed = answers is not None and list(answers) != shown.payload.get("answers")
    if now >= shown.ts_server + delay:
        reason, waited_ms = "timer", delay
    elif changed and (ran or not config.HINT_UNLOCK_REQUIRES_RUN):
        reason, waited_ms = "attempt", now - shown.ts_server
    else:
        return
    payload = {"level": shown.payload["level_shown"], "reason": reason, "seconds_since_shown": round(waited_ms / 1000, 2)}
    log_event(db, participant, "hint_unlocked", payload, step_index)


def lock_state(db: Session, participant: Participant, step_index: int) -> dict | None:
    """What the browser needs to show the locked button, or None when the button is not locked."""
    shown = closed_lock(db, participant, step_index)
    if shown is None:
        return None
    delay = unlock_delay_ms(participant)
    remaining = shown.ts_server + delay - now_ms()
    if remaining <= 0:
        return None  # the timer ran out (hint_unlocked is logged at the next request)
    return {
        "level": shown.payload["level_shown"],  # the hint to try first
        "remaining_ms": remaining,  # until the timer opens the lock
        "total_ms": delay,
        "requires_run": config.HINT_UNLOCK_REQUIRES_RUN,
        "answers": shown.payload.get("answers"),  # the blanks when that hint was shown (an attempt changes them)
    }


def note_run(db: Session, participant: Participant, step_index: int, answers: list[str]) -> dict | None:
    """After a Run: open the lock if this Run is an attempt (or the timer ran out). Returns the new lock state.

    A Run with an empty blank does not run anything ("Fill in all 4 blanks"), so it is not an attempt.
    """
    if step_index != participant.current_step:
        return None  # the problem was submitted while the code was running
    ran = all(answer.strip() for answer in answers)
    check_unlock(db, participant, step_index, now_ms(), answers, ran=ran)
    return lock_state(db, participant, step_index)


def request_help(db: Session, participant: Participant, problems, step_index: int, level: int, ts_client=None, answers=None):
    """The participant clicked a tutor button asking for `level`.

    Returns (every hint shown so far on this problem, the lock state after this request).
    `answers` are the participant's current blanks (the last saved draft if not sent): `help_requested`
    stores them, so that a later Run can be recognised as an attempt.
    Raises HintLocked (and logs help_request_blocked) if the system tutor's next hint is still locked.

    Asking again for a level that is already shown changes nothing and is not logged again
    (a retried request or a double click).
    """
    step = current_step(participant)
    if step_index != participant.current_step or step["type"] != "training":
        raise StepConflict("Help is only available on the current training problem.")
    mode = step["version"]
    levels = revealed_levels(db, participant, step_index)
    if level not in levels:
        if not level_allowed(mode, level, levels):
            raise HelpNotAllowed(f"Level {level} cannot be shown now (mode '{mode}', already shown: {levels}).")
        answers = list(answers) if answers is not None else draft_answers(db, participant, step_index)
        check_unlock(db, participant, step_index, now_ms(), answers)
        lock = lock_state(db, participant, step_index)
        if lock is not None:
            waited_s = round((lock["total_ms"] - lock["remaining_ms"]) / 1000, 2)
            payload = {"level": level, "locked_level": lock["level"], "seconds_since_shown": waited_s}
            log_event(db, participant, "help_request_blocked", payload, step_index, ts_client)
            raise HintLocked(lock)
        payload = {"mode": mode, "level_shown": level, "answers": answers}
        log_event(db, participant, "help_requested", payload, step_index, ts_client)
        if mode == "system" and level != FULL_SOLUTION:
            payload = {"level": level, "unlock_after_s": unlock_delay_ms(participant) / 1000}
            log_event(db, participant, "hint_locked", payload, step_index)
        levels = sorted(levels + [level])
    return hints_for_levels(problems[step["problem_id"]], levels), lock_state(db, participant, step_index)


# --- chatbot (answer_first training steps, SPEC §6.2; the streaming itself is in chat.py) ----------------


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
    stored = 0
    for event in events:
        if event["type"] not in CLIENT_EVENT_TYPES:
            continue
        step_index = event.get("step_index")
        if not (isinstance(step_index, int) and 0 <= step_index < len(participant.plan)):
            step_index = None
        log_event(db, participant, event["type"], event.get("payload"), step_index, event.get("ts_client"))
        stored += 1
    return stored


# --- what the browser receives ---------------------------------------------------------------


def public_problem(problem: Problem) -> dict:
    """The parts of a problem the browser may see: never the reference blanks, tests or hints."""
    if problem.example_display is not None:
        example_call, example_result = problem.example_display.call, problem.example_display.result
    else:
        arguments = ", ".join(repr(arg) for arg in problem.example.args)
        example_call, example_result = f"{problem.function_name}({arguments})", repr(problem.example.expected)
    return {
        "id": problem.id,
        "title": problem.title,
        "statement": problem.statement,
        "skeleton": problem.skeleton,
        "example_call": example_call,
        "example_result": example_result,
    }


def build_state(db: Session, participant: Participant, problems) -> dict:
    """Everything the browser needs to render the current step."""
    step = current_step(participant)
    deadline = deadline_ms(participant)
    state = {
        "status": participant.status,
        "participant_code": participant.code,  # for the watermark on problem screens (SPEC §4.1)
        "step": {
            "index": step["index"],
            "type": step["type"],
            "block_index": step["block_index"],
            "version": step["version"],
            "time_limit_s": step["time_limit_s"],
        },
        "total_steps": len(participant.plan),
        "ask_manip_check": config.ASK_MANIP_CHECK,  # questionnaire steps: show the manipulation check question?
        "remaining_ms": None if deadline is None else max(0, deadline - now_ms()),
        "problem": None,
        "draft_answers": None,
        "tutor": None,  # system/learner training steps: mode, hints already shown (never the others), lock
        "chat": None,  # answer_first training steps: this problem's chat so far, and whether the limit is reached
    }
    if step["problem_id"] is not None:
        problem = problems[step["problem_id"]]
        state["problem"] = public_problem(problem)
        state["draft_answers"] = draft_answers(db, participant, step["index"])
        if is_chat_step(step):
            state["chat"] = {
                "messages": chat_history(db, participant, step["index"]),
                "limit_reached": chat_limit_reached(db, participant),
            }
        elif step["type"] == "training":
            levels = revealed_levels(db, participant, step["index"])
            state["tutor"] = {
                "mode": step["version"],
                "revealed": hints_for_levels(problem, levels),
                "lock": lock_state(db, participant, step["index"]),  # system mode only: restored after a refresh
            }
    return state
