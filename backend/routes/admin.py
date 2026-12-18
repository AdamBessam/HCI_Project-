"""Experimenter API (SPEC §12). Only from this laptop (localhost) unless ALLOW_REMOTE_ADMIN=true.
Everything except /login needs the admin cookie.

POST   /api/admin/login                      {pin} -> sets the admin cookie (until the browser is closed)
POST   /api/admin/logout
GET    /api/admin/me                         {time_scale} (401 if not logged in)
GET    /api/admin/next-session               next participant number + assignment (?order_letter=&rotation=)
POST   /api/admin/sessions                   create the next session {order_letter?, rotation?}
GET    /api/admin/sessions                   all sessions with status, current step, LLM use and protection counters
GET    /api/admin/sessions/{code}            one session: attempts, answers, block metrics
POST   /api/admin/sessions/{code}/skip       {step_index} skip the current step (pilot tool)
DELETE /api/admin/sessions/{code}            delete one pilot session and its data
POST   /api/admin/sessions/{code}/withdraw   withdraw one identified session after confirming the PIN
GET    /api/admin/export/{file}              participants.csv, blocks.csv, attempts.csv, events.csv, responses.csv,
                                             answers.csv, dump.json
"""

import hashlib
import secrets
from typing import Literal

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel
from sqlmodel import Session, col, select

from backend import chat, config, network, sessions
from backend.counterbalance import FORM_ROTATIONS, MCQ_ORDERS, ORDERS, assign, assign_mcq, blocks_for, mcq_blocks
from backend.db import begin_write, get_session
from backend.export import EXPORTS, attempt_grades
from backend.metrics import integrity_by_participant, participant_block_rows
from backend.models import Attempt, Participant, StepResponse

COOKIE_NAME = "hci_admin"

OrderLetter = Literal["A", "B", "C", "D", "E", "F"]
Rotation = Literal[0, 1, 2, 3]


def admin_cookie_value() -> str:
    """Derived from the PIN, so it survives a server restart and stops working when the PIN changes."""
    return hashlib.sha256(f"hci-tutor-admin:{config.ADMIN_PIN}".encode()).hexdigest()


REMOTE_ADMIN_REFUSED = (
    "The experimenter page only works on the server laptop (http://localhost). "
    "Set ALLOW_REMOTE_ADMIN=true in .env to allow other computers."
)


def require_local(request: Request) -> None:
    """Participants share the network: the admin API answers only on this laptop (SPEC §3.1)."""
    if not config.ALLOW_REMOTE_ADMIN and not network.is_local(request):
        raise HTTPException(status_code=403, detail=REMOTE_ADMIN_REFUSED)


def require_admin(hci_admin: str | None = Cookie(default=None)) -> None:
    if hci_admin is None or not secrets.compare_digest(hci_admin, admin_cookie_value()):
        raise HTTPException(status_code=401, detail="Experimenter login required.")


public = APIRouter(prefix="/api/admin", dependencies=[Depends(require_local)])
router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_local), Depends(require_admin)])


class LoginRequest(BaseModel):
    pin: str


class NewSessionRequest(BaseModel):
    order_letter: OrderLetter | None = None  # None = default assignment for the participant number
    rotation: Rotation | None = None
    is_pilot: bool = False


class SkipRequest(BaseModel):
    step_index: int


class WithdrawalRequest(BaseModel):
    session_key: str
    pin: str


# --- helpers -----------------------------------------------------------------------------------------


def find_by_code(db: Session, code: str) -> Participant:
    participant = db.exec(select(Participant).where(Participant.code == code)).first()
    if participant is None:
        raise HTTPException(status_code=404, detail=f"No session {code}.")
    return participant


NO_LLM_USE = {"llm_messages": 0, "llm_errors": 0, "llm_cost_usd": 0.0}


def session_summary(
    participant: Participant, needs_review_count: int = 0, llm_use: dict | None = None, integrity: dict | None = None
) -> dict:
    step = participant.plan[participant.current_step]
    return {
        "code": participant.code,
        "number": participant.number,
        "session_key": participant.session_key,
        "url": f"/s/{participant.token}",
        "order_letter": participant.order_letter,
        "rotation": participant.rotation,
        "blocks": participant.blocks,
        **({"forms": assessment_forms(participant.plan)} if participant.protocol_version in config.MCQ_PROTOCOLS else {}),
        "time_scale": participant.time_scale,
        "protocol_version": participant.protocol_version,
        "is_pilot": participant.is_pilot,
        "status": participant.status,
        "current_step": participant.current_step,
        "total_steps": len(participant.plan),
        "step_type": step["type"],
        "block_index": step["block_index"],
        "created_at_ms": participant.created_at_ms,
        "started_at_ms": participant.started_at_ms,
        "completed_at_ms": participant.completed_at_ms,
        "needs_review_count": needs_review_count,
        **(llm_use or NO_LLM_USE),  # chat messages, failed LLM calls (the session is flagged), estimated cost
        "integrity": integrity,  # protection counters and the post-test warning (SPEC §4.1); list and detail only
    }


def attempt_info(attempt: Attempt) -> dict:
    return {
        **attempt.model_dump(),
        "duration_s": (attempt.submitted_at_ms - attempt.started_at_ms) / 1000,
    }


# --- login ---------------------------------------------------------------------------------------------


@public.post("/login")
def login(body: LoginRequest, response: Response):
    if not secrets.compare_digest(body.pin.encode(), config.ADMIN_PIN.encode()):
        raise HTTPException(status_code=401, detail="Wrong PIN.")
    # No max_age: the cookie is deleted when the browser is closed.
    response.set_cookie(COOKIE_NAME, admin_cookie_value(), httponly=True, samesite="strict")
    return {"ok": True}


@public.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@router.get("/me")
def me():
    return {"time_scale": config.TIME_SCALE}


# --- sessions ------------------------------------------------------------------------------------------


def assessment_forms(plan):
    return [{"pre": step["form"], "post": next(
        post["form"] for post in plan if post["type"] == "post_test" and post["block_index"] == step["block_index"]
    )} for step in plan if step["type"] == "pre_test" and step["page"] == 1]


@router.get("/next-session")
def next_session(
    order_letter: OrderLetter | None = None,
    rotation: int | None = Query(default=None, ge=0, le=3),  # query values are text, so no Literal here
    db: Session = Depends(get_session),
):
    """Preview of the next session, with the chosen override (or the default assignment)."""
    number = sessions.next_number(db)
    mcq = config.PROTOCOL_VERSION in config.MCQ_PROTOCOLS
    default_order, default_rotation, _ = (assign_mcq if mcq else assign)(number)
    order_letter = order_letter or default_order
    rotation = default_rotation if rotation is None else rotation
    try:
        if mcq:
            assignment = mcq_blocks(order_letter, rotation)
            blocks = [(tutor, domain) for tutor, domain, _, _ in assignment]
            forms = [{"pre": pre, "post": post} for _, _, pre, post in assignment]
        else:
            blocks = blocks_for(order_letter, rotation)
            forms = None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "number": number,
        "code": f"P{number:02d}",
        "default_order_letter": default_order,
        "default_rotation": default_rotation,
        "order_letter": order_letter,
        "rotation": rotation,
        "blocks": blocks,
        "forms": forms,
        "order_choices": list(MCQ_ORDERS if mcq else ORDERS),
        "rotation_choices": list(FORM_ROTATIONS if mcq else range(3)),
        "synthetic": mcq and config.SYNTHETIC_CONTENT,
    }


@router.post("/sessions")
def create_session(body: NewSessionRequest, request: Request, db: Session = Depends(get_session)):
    with sessions.creation_lock:
        begin_write(db)
        number = sessions.next_number(db)
        assignment = assign_mcq if config.PROTOCOL_VERSION in config.MCQ_PROTOCOLS else assign
        default_order, default_rotation, _ = assignment(number)
        try:
            participant = sessions.create_participant(db, number, body.order_letter, body.rotation, is_pilot=body.is_pilot)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        scheduled = participant.protocol_version in config.MCQ_PROTOCOLS and not participant.is_pilot
        if not scheduled and (participant.order_letter, participant.rotation) != (default_order, default_rotation):
            payload = {
                "action": "set_assignment",
                "default_order_letter": default_order,
                "default_rotation": default_rotation,
                "order_letter": participant.order_letter,
                "rotation": participant.rotation,
            }
            sessions.log_event(db, participant, "admin_override", payload)
        db.commit()
        db.refresh(participant)
        # The URL participants type on their own laptop: this laptop's address on the local network.
        return {**session_summary(participant), "participant_url": network.participant_url(request, participant.token)}


@router.get("/sessions")
def list_sessions(db: Session = Depends(get_session)):
    to_review = db.exec(select(Attempt).where(col(Attempt.needs_review).is_(True))).all()
    llm_use = chat.llm_usage(db)
    participants = db.exec(select(Participant).order_by(Participant.number)).all()
    integrity = integrity_by_participant(db, participants)
    return [
        session_summary(p, sum(1 for a in to_review if a.participant_id == p.id), llm_use.get(p.id), integrity[p.id])
        for p in participants
    ]


@router.get("/sessions/{code}")
def session_detail(code: str, request: Request, db: Session = Depends(get_session)):
    participant = find_by_code(db, code)
    attempts = db.exec(select(Attempt).where(Attempt.participant_id == participant.id).order_by(Attempt.step_index)).all()
    responses = db.exec(
        select(StepResponse).where(StepResponse.participant_id == participant.id).order_by(StepResponse.step_index)
    ).all()
    to_review = sum(1 for a in attempts if a.needs_review)
    grades = attempt_grades(db, participant.id)
    return {
        **session_summary(
            participant, to_review, chat.llm_usage(db).get(participant.id),
            integrity_by_participant(db, [participant])[participant.id],
        ),
        "participant_url": network.participant_url(request, participant.token),
        "attempts": [{**attempt_info(a), **grades.get(a.id, {})} for a in attempts],
        "responses": [
            {"step_index": r.step_index, "step_type": r.step_type, "block_index": r.block_index, "data": r.data}
            for r in responses
        ],
        "block_metrics": participant_block_rows(db, participant),
        "provenance": participant.provenance,
    }


@router.post("/sessions/{code}/skip")
def skip_step(code: str, body: SkipRequest, db: Session = Depends(get_session)):
    participant = find_by_code(db, code)
    with sessions.session_lock(participant.token):
        begin_write(db)
        db.expire_all()
        participant = find_by_code(db, code)
        if participant.is_pilot is not True:
            raise HTTPException(status_code=403, detail="Only pilot sessions can skip steps.")
        try:
            sessions.skip_current_step(db, participant, body.step_index)
        except sessions.StepConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        db.commit()
        db.refresh(participant)
        return session_summary(participant)


@router.delete("/sessions/{code}")
def delete_session(code: str, db: Session = Depends(get_session)):
    with sessions.creation_lock:
        participant = find_by_code(db, code)
        with sessions.session_lock(participant.token):
            begin_write(db)
            db.expire_all()
            participant = find_by_code(db, code)
            if participant.is_pilot is not True:
                raise HTTPException(status_code=403, detail="Use the withdrawal process for a study session.")
            sessions.delete_participant(db, participant)
            db.commit()
    return {"deleted": code}


@router.post("/sessions/{code}/withdraw")
def withdraw_session(code: str, body: WithdrawalRequest, request: Request, db: Session = Depends(get_session)):
    if not network.is_local(request):
        raise HTTPException(status_code=403, detail="Withdrawal is only available on the server laptop.")
    if not secrets.compare_digest(body.pin.encode(), config.ADMIN_PIN.encode()):
        raise HTTPException(status_code=403, detail="The confirmation PIN is incorrect.")
    with sessions.creation_lock:
        participant = find_by_code(db, code)
        with sessions.session_lock(participant.token):
            begin_write(db)
            db.expire_all()
            participant = find_by_code(db, code)
            if participant.session_key is None or body.session_key != participant.session_key:
                raise HTTPException(status_code=409, detail="The session identifier does not match.")
            sessions.delete_participant(db, participant)
            db.commit()
    return {"deleted": code}


# --- exports -------------------------------------------------------------------------------------------


@router.get("/export/{file_name}")
def export_file(file_name: str, request: Request, db: Session = Depends(get_session)):
    if not network.is_local(request):
        raise HTTPException(status_code=403, detail="Research exports are only available on the server laptop.")
    if file_name not in EXPORTS:
        raise HTTPException(status_code=404, detail=f"Unknown export. Choose one of: {', '.join(EXPORTS)}.")
    build, media_type = EXPORTS[file_name]
    headers = {"Content-Disposition": f'attachment; filename="{file_name}"', "Cache-Control": "no-store"}
    return Response(content=build(db), media_type=media_type, headers=headers)
