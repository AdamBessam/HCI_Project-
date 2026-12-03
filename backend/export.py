"""Exports for the analysis (SPEC §11): participants.csv, blocks.csv, attempts.csv, events.csv, dump.json.

CSV files are UTF-8, comma-separated, one header row. Empty cell = missing value.
Timestamps are milliseconds since 1970 (server clock, except ts_client = browser clock).
"""

import csv
import io
import json

from sqlmodel import Session, select

from backend.db import now_ms
from backend.metrics import BLOCK_COLUMNS, all_block_rows, final_score
from backend.models import Attempt, Event, Participant, StepResponse
from backend.questionnaires import TECHNIQUES

BACKGROUND_FIELDS = ["years_programming", "python_level"] + [f"know_{t}" for t in TECHNIQUES] + ["ai_use"]

PARTICIPANT_COLUMNS = (
    ["participant_code", "number", "order_letter", "rotation"]
    + [f"block{b}_{field}" for b in (1, 2, 3) for field in ("version", "subtopic")]
    + ["time_scale", "status", "created_at_ms", "started_at_ms", "completed_at_ms"]
    + BACKGROUND_FIELDS
    + ["debrief_comment"]
)

ATTEMPT_COLUMNS = (
    ["participant_code", "attempt_id", "step_index", "block_index", "version", "subtopic", "problem_id", "role"]
    + [f"answer_{i}" for i in range(1, 5)]
    + [f"step_{i}_correct" for i in range(1, 5)]
    + ["score", "override_score", "final_score", "full_program_passed", "needs_review", "submit_reason"]
    + ["started_at_ms", "submitted_at_ms", "duration_s"]
)

EVENT_COLUMNS = [
    "event_id", "participant_code", "ts_server", "ts_client", "type", "step_index", "block_index", "problem_id", "payload",
]


def to_csv(columns: list[str], rows: list[dict]) -> str:
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)  # None is written as an empty cell
    return output.getvalue()


def participants_by_id(db: Session) -> dict[int, Participant]:
    return {p.id: p for p in db.exec(select(Participant).order_by(Participant.number)).all()}


def participant_rows(db: Session) -> list[dict]:
    responses = db.exec(select(StepResponse).order_by(StepResponse.id)).all()
    rows = []
    for participant in participants_by_id(db).values():
        answers = {r.step_type: r.data for r in responses if r.participant_id == participant.id}
        row = {
            "participant_code": participant.code,
            "number": participant.number,
            "order_letter": participant.order_letter,
            "rotation": participant.rotation,
            "time_scale": participant.time_scale,
            "status": participant.status,
            "created_at_ms": participant.created_at_ms,
            "started_at_ms": participant.started_at_ms,
            "completed_at_ms": participant.completed_at_ms,
            "debrief_comment": answers.get("debrief", {}).get("comment"),
        }
        for block_index, (version, subtopic) in enumerate(participant.blocks, start=1):
            row[f"block{block_index}_version"] = version
            row[f"block{block_index}_subtopic"] = subtopic
        for field in BACKGROUND_FIELDS:
            row[field] = answers.get("background", {}).get(field)
        rows.append(row)
    return rows


def attempt_rows(db: Session) -> list[dict]:
    participants = participants_by_id(db)
    rows = []
    for attempt in db.exec(select(Attempt).order_by(Attempt.participant_id, Attempt.step_index)).all():
        participant = participants[attempt.participant_id]
        version, subtopic = participant.blocks[attempt.block_index - 1] if attempt.block_index else (None, None)
        row = {
            "participant_code": participant.code,
            "attempt_id": attempt.id,
            "step_index": attempt.step_index,
            "block_index": attempt.block_index,
            "version": version,
            "subtopic": subtopic,
            "problem_id": attempt.problem_id,
            "role": attempt.role,
            "score": attempt.score,
            "override_score": attempt.override_score,
            "final_score": final_score(attempt),
            "full_program_passed": attempt.full_program_passed,
            "needs_review": attempt.needs_review,
            "submit_reason": attempt.submit_reason,
            "started_at_ms": attempt.started_at_ms,
            "submitted_at_ms": attempt.submitted_at_ms,
            "duration_s": (attempt.submitted_at_ms - attempt.started_at_ms) / 1000,
        }
        for i in range(4):
            row[f"answer_{i + 1}"] = attempt.answers[i]
            row[f"step_{i + 1}_correct"] = attempt.step_results[i]
        rows.append(row)
    return rows


def event_rows(db: Session) -> list[dict]:
    participants = participants_by_id(db)
    return [
        {
            "event_id": event.id,
            "participant_code": participants[event.participant_id].code,
            "ts_server": event.ts_server,
            "ts_client": event.ts_client,
            "type": event.type,
            "step_index": event.step_index,
            "block_index": event.block_index,
            "problem_id": event.problem_id,
            "payload": json.dumps(event.payload, ensure_ascii=False),
        }
        for event in db.exec(select(Event).order_by(Event.id)).all()
    ]


def full_dump(db: Session) -> str:
    """Every table, as JSON (plus the computed block metrics)."""
    dump = {
        "exported_at_ms": now_ms(),
        "participants": [p.model_dump() for p in db.exec(select(Participant).order_by(Participant.number)).all()],
        "attempts": [a.model_dump() for a in db.exec(select(Attempt).order_by(Attempt.id)).all()],
        "step_responses": [r.model_dump() for r in db.exec(select(StepResponse).order_by(StepResponse.id)).all()],
        "events": [e.model_dump() for e in db.exec(select(Event).order_by(Event.id)).all()],
        "blocks": all_block_rows(db),
    }
    return json.dumps(dump, ensure_ascii=False, indent=1)


# file name -> (function building the content, media type)
EXPORTS = {
    "participants.csv": (lambda db: to_csv(PARTICIPANT_COLUMNS, participant_rows(db)), "text/csv"),
    "blocks.csv": (lambda db: to_csv(BLOCK_COLUMNS, all_block_rows(db)), "text/csv"),
    "attempts.csv": (lambda db: to_csv(ATTEMPT_COLUMNS, attempt_rows(db)), "text/csv"),
    "events.csv": (lambda db: to_csv(EVENT_COLUMNS, event_rows(db)), "text/csv"),
    "dump.json": (full_dump, "application/json"),
}
