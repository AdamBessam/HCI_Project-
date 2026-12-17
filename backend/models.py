"""Database tables.

All timestamps are server time in milliseconds (see db.now_ms).

Careful with JSON columns (plan, answers, payload...): SQLAlchemy does not notice in-place changes.
Assign a new value (`participant.plan = new_plan`) instead of mutating (`participant.plan.append(...)`).
"""

from typing import Any

from sqlmodel import JSON, Column, Field, SQLModel


class Participant(SQLModel, table=True):
    """One participant = one session. We never store names, only the code (P01, P02...)."""

    id: int | None = Field(default=None, primary_key=True)
    number: int = Field(unique=True, index=True)  # 1, 2, 3, ...
    code: str = Field(unique=True)  # "P01"
    token: str = Field(unique=True, index=True)  # secret part of the participant URL: /s/<token>
    order_letter: str  # "A".."F" (counterbalance.ORDERS)
    rotation: int  # 0, 1 or 2
    blocks: list[Any] = Field(sa_column=Column(JSON, nullable=False))  # [[version, subtopic], x3]
    plan: list[Any] = Field(sa_column=Column(JSON, nullable=False))  # list of steps, see plan.py
    session_key: str | None = Field(default=None, unique=True, index=True)
    provenance: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON(none_as_null=True)))
    protocol_version: str | None = None  # NULL for records without protocol metadata
    is_pilot: bool | None = None  # NULL when historical pilot status is unknown
    time_scale: float = 1.0  # TIME_SCALE used to build the plan
    status: str = "created"  # created | in_progress | completed
    current_step: int = 0  # index into plan
    step_started_at_ms: int | None = None  # when the current step started (timers count from here)
    created_at_ms: int
    started_at_ms: int | None = None
    completed_at_ms: int | None = None


class StudyAllocation(SQLModel, table=True):
    """The study sequence survives withdrawals and excludes pilots."""
    protocol: str = Field(primary_key=True)
    seed: int
    last_slot: int = 0


class ParticipantNumber(SQLModel, table=True):
    """High-water mark for display numbers. Contains no session keys or answers."""

    id: int = Field(default=1, primary_key=True)
    last_number: int

class Attempt(SQLModel, table=True):
    """One submitted problem (tutorial, pre-test, training or post-test)."""

    id: int | None = Field(default=None, primary_key=True)
    participant_id: int = Field(foreign_key="participant.id", index=True)
    step_index: int
    block_index: int | None = None  # 1..3, None for the tutorial
    problem_id: str
    role: str  # tutorial | pre | train | post
    answers: list[Any] = Field(sa_column=Column(JSON, nullable=False))  # 4 raw strings, as typed
    step_results: list[Any] = Field(sa_column=Column(JSON, nullable=False))  # 4 booleans
    score: int  # 0, 25, 50, 75 or 100
    full_program_passed: bool  # the participant's own complete program passes all tests
    needs_review: bool  # automatic grading evidence requires human review
    submit_reason: str  # submit | timeout
    started_at_ms: int
    submitted_at_ms: int


class StepResponse(SQLModel, table=True):
    """Answers given on a non-problem step (background, prediction, questionnaire, debrief, ...)."""

    id: int | None = Field(default=None, primary_key=True)
    participant_id: int = Field(foreign_key="participant.id", index=True)
    step_index: int
    step_type: str
    block_index: int | None = None
    data: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    started_at_ms: int
    submitted_at_ms: int


class Event(SQLModel, table=True):
    """Action log (SPEC §10)."""

    id: int | None = Field(default=None, primary_key=True)
    participant_id: int = Field(foreign_key="participant.id", index=True)
    ts_server: int
    ts_client: int | None = None
    type: str = Field(index=True)
    step_index: int | None = None  # index into the participant's plan
    block_index: int | None = None
    problem_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
