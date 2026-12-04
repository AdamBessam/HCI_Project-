"""Participant API (SPEC §4). The browser only knows its session token.

GET  /api/texts                      all participant-facing texts (content/texts.json)
GET  /api/session/{token}/state      the current step (starts the session on first visit)
POST /api/session/{token}/submit     submit the current step, returns the new state
POST /api/session/{token}/events     a batch of logged events
POST /api/session/{token}/run        the Run button: run the code on the visible example (+ the hint lock state)
POST /api/session/{token}/help       a tutor button: show one hint level (system/learner training steps);
                                     409 {"code": "HINT_LOCKED", "lock": ...} while the system tutor is locked
POST /api/session/{token}/chat       a chat message to the version 1 chatbot; the reply is streamed (chat.py)
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlmodel import Session
from starlette.concurrency import run_in_threadpool

from backend import chat, sessions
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
    answers: FourBlanks | None = None  # the current blanks: a later Run that changes them is an attempt (SPEC §6.1.1)
    ts_client: int | None = None


class ChatRequest(BaseModel):
    step_index: int
    message: Annotated[str, Field(min_length=1, max_length=chat.MAX_MESSAGE_LENGTH)]
    answers: FourBlanks  # the participant's current blanks: the chatbot sees them (SPEC §6.2.1)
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
    with sessions.session_lock(token):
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
    with sessions.session_lock(token):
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
    result = run_example(problems[step["problem_id"]], body.answers)  # outside the lock: it can take 2 s
    with sessions.session_lock(token):
        db.refresh(participant)
        sessions.log_event(db, participant, "code_run", {"answers": body.answers, **result}, step["index"])
        hint_lock = sessions.note_run(db, participant, step["index"], body.answers)  # a Run can be an attempt
        db.commit()
    return {**result, "hint_lock": hint_lock}


@router.post("/session/{token}/help")
def ask_for_help(
    token: str,
    body: HelpRequest,
    db: Session = Depends(get_session),
    problems: dict[str, Problem] = Depends(get_problems),
):
    with sessions.session_lock(token):
        participant = find_participant(db, token)
        try:
            revealed, lock = sessions.request_help(
                db, participant, problems, body.step_index, body.level, ts_client=body.ts_client, answers=body.answers
            )
        except sessions.HintLocked as exc:
            db.commit()  # keep the help_request_blocked event
            raise HTTPException(status_code=409, detail={"code": "HINT_LOCKED", "message": str(exc), "lock": exc.lock})
        except (sessions.StepConflict, sessions.HelpNotAllowed) as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        db.commit()
        return {"revealed": revealed, "lock": lock}


@router.post("/session/{token}/chat")
async def send_chat_message(
    token: str,
    body: ChatRequest,
    db: Session = Depends(get_session),
    problems: dict[str, Problem] = Depends(get_problems),
):
    """Server-sent events (see chat.py). The session lock is held only for the checks, never during the reply."""

    def prepare() -> chat.ChatTurn:
        with sessions.session_lock(token):
            participant = find_participant(db, token)
            return chat.prepare_turn(db, participant, problems, body.step_index, body.message, body.answers, body.ts_client)

    try:
        turn = await run_in_threadpool(prepare)
    except chat.ChatLimitReached:
        return StreamingResponse(chat.limit_stream(), media_type="text/event-stream")
    except (sessions.StepConflict, sessions.ChatNotAllowed) as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(chat.stream_turn(turn), media_type="text/event-stream", headers=headers)
