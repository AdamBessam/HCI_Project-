"""Participant API (SPEC §4). The browser only knows its session token.

GET  /api/texts                      all participant-facing texts (content/texts.json)
GET  /api/session/{token}/state      the current step (starts the session on first visit)
POST /api/session/{token}/submit     submit the current step, returns the new state
POST /api/session/{token}/events     a batch of logged events
POST /api/session/{token}/run        the Run button: run the code on the visible example
POST /api/session/{token}/help       a tutor button: show one hint level (training steps only)
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from backend import sessions
from backend.content import Problem, get_problems, load_texts
from backend.db import get_session
from backend.models import Participant
from backend.runner import run_example

router = APIRouter(prefix="/api")

Blank = Annotated[str, Field(max_length=sessions.MAX_BLANK_LENGTH)]
FourBlanks = Annotated[list[Blank], Field(min_length=4, max_length=4)]


class SubmitRequest(BaseModel):
    step_index: int
    answers: FourBlanks | None = None  # problem steps only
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
    ts_client: int | None = None


def find_participant(db: Session, token: str) -> Participant:
    participant = sessions.find_by_token(db, token)
    if participant is None:
        raise HTTPException(status_code=404, detail="Unknown session.")
    return participant


@router.get("/texts")
def get_texts():
    return load_texts()


@router.get("/session/{token}/state")
def get_state(
    token: str,
    db: Session = Depends(get_session),
    problems: dict[str, Problem] = Depends(get_problems),
):
    with sessions.session_lock:
        participant = find_participant(db, token)
        sessions.ensure_started(db, participant)
        sessions.force_timeout_if_late(db, participant, problems)
        db.commit()
        return sessions.build_state(db, participant, problems)


@router.post("/session/{token}/submit")
def submit_step(
    token: str,
    body: SubmitRequest,
    db: Session = Depends(get_session),
    problems: dict[str, Problem] = Depends(get_problems),
):
    with sessions.session_lock:
        participant = find_participant(db, token)
        try:
            sessions.submit(db, participant, problems, body.step_index, body.answers, body.reason, body.data)
        except sessions.StepConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        db.commit()
        return sessions.build_state(db, participant, problems)


@router.post("/session/{token}/events")
def post_events(token: str, body: EventsRequest, db: Session = Depends(get_session)):
    participant = find_participant(db, token)
    stored = sessions.store_client_events(db, participant, [event.model_dump() for event in body.events])
    db.commit()
    return {"stored": stored}


@router.post("/session/{token}/run")
def run_code(
    token: str,
    body: RunRequest,
    db: Session = Depends(get_session),
    problems: dict[str, Problem] = Depends(get_problems),
):
    participant = find_participant(db, token)
    step = sessions.current_step(participant)
    if body.step_index != participant.current_step or step["problem_id"] is None:
        raise HTTPException(status_code=409, detail="This step is not the current problem.")
    result = run_example(problems[step["problem_id"]], body.answers)
    sessions.log_event(db, participant, "code_run", {"answers": body.answers, **result}, step["index"])
    db.commit()
    return result


@router.post("/session/{token}/help")
def ask_for_help(
    token: str,
    body: HelpRequest,
    db: Session = Depends(get_session),
    problems: dict[str, Problem] = Depends(get_problems),
):
    with sessions.session_lock:
        participant = find_participant(db, token)
        try:
            revealed = sessions.request_help(db, participant, problems, body.step_index, body.level, body.ts_client)
        except (sessions.StepConflict, sessions.HelpNotAllowed) as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        db.commit()
        return {"revealed": revealed}
