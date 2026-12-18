"""Participant API (SPEC §4). The browser only knows its session token.

GET  /api/texts                      all participant-facing texts (content/texts.json)
GET  /api/session/{token}/state      the current step (starts the session on first visit)
POST /api/session/{token}/submit     submit the current step, returns the new state
POST /api/session/{token}/events     a batch of logged events
POST /api/session/{token}/run        run the code on the visible example
POST /api/session/{token}/help       reveal a stored hint on the current training problem
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlmodel import Session

from backend import config, sessions
from backend.content import Problem, get_problems, study_texts
from backend.db import begin_write, get_session
from backend.dual_domain import MAX_QUESTIONS, study_copy, study_problems
from backend.models import Participant
from backend.provenance import session_provenance
from backend.runner import run_example

router = APIRouter(prefix="/api")

Blank = Annotated[str, Field(max_length=sessions.MAX_BLANK_LENGTH)]
FourBlanks = Annotated[list[Blank], Field(min_length=4, max_length=4)]
Answers = Annotated[list[Blank], Field(min_length=1, max_length=MAX_QUESTIONS)]


class SubmitRequest(BaseModel):
    step_index: int
    answers: Answers | None = None  # problem steps only
    reason: Literal["submit", "timeout"] = "submit"  # problem steps only
    data: dict[str, Any] = Field(default_factory=dict)  # other steps (questionnaire answers, ...)


class RunRequest(BaseModel):
    step_index: int
    answers: FourBlanks


class ClientEvent(BaseModel):
    type: str
    ts_client: int | None = None
    step_index: int | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class EventsRequest(BaseModel):
    events: Annotated[list[ClientEvent], Field(max_length=500)]


class HelpRequest(BaseModel):
    step_index: int
    level: int = Field(ge=1, le=4)  # the level the participant asks to see
    answers: Answers | None = None  # current blanks for the event log
    ts_client: int | None = None


def find_participant(db: Session, token: str) -> Participant:
    participant = sessions.find_by_token(db, token)
    if participant is None:
        raise HTTPException(status_code=404, detail="Unknown session.")
    if participant.protocol_version != config.PROTOCOL_VERSION:
        raise HTTPException(status_code=409, detail="This session belongs to an earlier protocol.")
    if participant.provenance is None:
        raise HTTPException(status_code=409, detail="This session has no recorded study build.")
    current = session_provenance(participant.plan, participant.time_scale, participant.is_pilot)
    if current != participant.provenance:
        raise HTTPException(status_code=409, detail="This session belongs to a different study build or configuration.")
    return participant


@router.get("/texts")
def get_texts():
    return study_copy() if config.PROTOCOL_VERSION in config.MCQ_PROTOCOLS else study_texts()


def active_problems():
    if config.PROTOCOL_VERSION in config.MCQ_PROTOCOLS:
        try:
            return study_problems()
        except ValueError as exc:
            raise HTTPException(status_code=503, detail="The study content is unavailable.") from exc
    return get_problems()


@router.get("/session/{token}/state")
def get_state(
    token: str,
    db: Session = Depends(get_session),
    problems: dict[str, Problem] = Depends(active_problems),
):
    with sessions.session_lock(token):
        begin_write(db)
        participant = find_participant(db, token)
        sessions.ensure_started(db, participant)
        try:
            sessions.recover_problem_submission(db, participant, problems)
        except sessions.StepConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        db.commit()
        return sessions.build_state(db, participant, problems)


async def submission_received_at() -> int:
    # Capture receipt before the synchronous handler can wait for a worker or session lock.
    return sessions.now_ms()


@router.post("/session/{token}/submit")
def submit_step(
    token: str,
    body: SubmitRequest,
    received_at_ms: Annotated[int, Depends(submission_received_at)],
    db: Session = Depends(get_session),
    problems: dict[str, Problem] = Depends(active_problems),
):
    with sessions.session_lock(token):
        begin_write(db)
        participant = find_participant(db, token)
        try:
            reason = sessions.submit(db, participant, problems, body.step_index, body.answers, body.data,
                                     received_at_ms=received_at_ms, timer_elapsed=body.reason == "timeout")
        except sessions.StepConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        db.commit()
        return {**sessions.build_state(db, participant, problems), "submit_reason": reason}


@router.post("/session/{token}/events")
def post_events(token: str, body: EventsRequest, db: Session = Depends(get_session)):
    with sessions.session_lock(token):
        begin_write(db)
        participant = find_participant(db, token)
        stored = sessions.store_client_events(db, participant, [event.model_dump() for event in body.events])
        db.commit()
        return {"stored": stored}


@router.post("/session/{token}/run")
def run_code(
    token: str,
    body: RunRequest,
    db: Session = Depends(get_session),
    problems: dict[str, Problem] = Depends(active_problems),
):
    with sessions.session_lock(token):
        participant = find_participant(db, token)
        try:
            step = sessions.require_current_problem(db, participant, body.step_index)
        except sessions.StepConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc))
    problem = problems[step["problem_id"]]
    if problem.is_quiz:
        raise HTTPException(status_code=409, detail="Code execution is unavailable on quizzes.")
    result = run_example(problem, body.answers)
    with sessions.session_lock(token):
        participant = find_participant(db, token)
        sessions.log_event(db, participant, "code_run", {"answers": body.answers, **result}, step["index"])
        db.commit()
    return result


class ExtendRequest(BaseModel):
    step_index: int


@router.post("/session/{token}/extend")
def extend_time(token: str, body: ExtendRequest, db: Session = Depends(get_session),
                problems: dict[str, Problem] = Depends(active_problems)):
    """The optional extra minute on a practice problem (once per problem)."""
    with sessions.session_lock(token):
        begin_write(db)
        participant = find_participant(db, token)
        try:
            sessions.extend_time(db, participant, body.step_index)
        except sessions.StepConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        db.commit()
        return sessions.build_state(db, participant, problems)


@router.post("/session/{token}/help")
def ask_for_help(
    token: str,
    body: HelpRequest,
    db: Session = Depends(get_session),
    problems: dict[str, Problem] = Depends(active_problems),
):
    with sessions.session_lock(token):
        begin_write(db)
        participant = find_participant(db, token)
        try:
            tutor = sessions.request_help(
                db, participant, problems, body.step_index, body.level, ts_client=body.ts_client, answers=body.answers
            )
        except sessions.HintCooldown as exc:
            return JSONResponse(status_code=429, content={"code": "hint_cooldown", **exc.tutor})
        except (sessions.StepConflict, sessions.HelpNotAllowed) as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        db.commit()
        return tutor
