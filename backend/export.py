"""Versioned participant, block, attempt, event and response exports for research.

CSV files are UTF-8, comma-separated, one header row. Empty cell = missing value.
Timestamps are milliseconds since 1970 (server clock, except ts_client = browser clock).
"""

import csv
import io
import json
from hashlib import sha256

from sqlmodel import Session, select

from backend import config
from backend.db import now_ms
from backend.metrics import (BLOCK_COLUMNS, INTERACTIVE_MEASUREMENT_VERSION, MCQ_MEASUREMENT_VERSION, MEASUREMENT_VERSION,
                             SESSION_COLUMNS, VISUAL_MEASUREMENT_VERSION, all_block_rows, session_fields)
from backend.models import Attempt, Event, Participant, StepResponse
from backend.provenance import SCORING_MODULES
from backend.questionnaires import TECHNIQUES

EXPORT_SCHEMA_VERSION = "research-export-v1"
GRADING_COLUMNS = ["scorer_version", "grading_context", "review_reasons", "score_provisional"]
BACKGROUND_FIELDS = (
    ["years_programming", "python_level"]
    + [f"know_{t}" for t in TECHNIQUES]
    + ["ai_use", "know_genetics", "know_transmissions", "know_image-processing", "know_topography", "prior_exposure"]
)

PARTICIPANT_COLUMNS = (
    [*SESSION_COLUMNS, "number", "order_letter", "rotation"]
    + [f"block{b}_{field}" for b in (1, 2, 3) for field in ("version", "subtopic")]
    + ["time_scale", "status", "created_at_ms", "started_at_ms", "completed_at_ms"]
    + BACKGROUND_FIELDS
    + [f"block{b}_{phase}_form" for b in (1, 2) for phase in ("pre", "post")]
    + ["debrief_comment", "provenance_status", "session_provenance"]
)

ATTEMPT_COLUMNS = (
    [*SESSION_COLUMNS, "attempt_id", "step_index", "block_index", "version", "subtopic", "problem_id", "role"]
    + [f"answer_{i}" for i in range(1, 5)]
    + [f"step_{i}_correct" for i in range(1, 5)]
    + ["score", "full_program_passed", "needs_review", "submit_reason"]
    + ["started_at_ms", "submitted_at_ms", "duration_s"]
    + GRADING_COLUMNS + ["form", "page", "question_ids", "answers", "step_results"]
)

EVENT_COLUMNS = [
    *SESSION_COLUMNS, "event_id", "ts_server", "ts_client", "type", "step_index", "block_index", "problem_id", "payload",
]


RESPONSE_COLUMNS = [
    *SESSION_COLUMNS, "response_id", "step_index", "step_type", "block_index", "started_at_ms", "submitted_at_ms", "data",
]
# answers.csv: the same answers as responses.csv, one row per question instead of one JSON cell per screen
QUIZ_ITEM_COLUMNS = [*SESSION_COLUMNS, "attempt_id", "step_index", "block_index", "problem_id", "role",
                     "form", "page", "question_id", "option_id", "correct"]
ANSWER_COLUMNS = [*SESSION_COLUMNS, "response_id", "step_index", "step_type", "block_index", "question", "answer"]


def to_csv(columns: list[str], rows: list[dict]) -> str:
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)  # None is written as an empty cell
    return output.getvalue()


def participants_by_id(db: Session) -> dict[int, Participant]:
    return {p.id: p for p in db.exec(select(Participant).order_by(Participant.number)).all()}


def provenance_status(participant: Participant) -> str:
    return participant.provenance["schema_version"] if participant.provenance else "legacy-unversioned"


def participant_rows(db: Session) -> list[dict]:
    responses = db.exec(select(StepResponse).order_by(StepResponse.id)).all()
    rows = []
    for participant in participants_by_id(db).values():
        answers = {r.step_type: r.data for r in responses if r.participant_id == participant.id}
        row = {
            **session_fields(participant),
            "number": participant.number,
            "order_letter": participant.order_letter,
            "rotation": participant.rotation,
            "time_scale": participant.time_scale,
            "status": participant.status,
            "created_at_ms": participant.created_at_ms,
            "started_at_ms": participant.started_at_ms,
            "completed_at_ms": participant.completed_at_ms,
            "debrief_comment": answers.get("debrief", {}).get("comment"),
            "provenance_status": provenance_status(participant),
            "session_provenance": json.dumps(participant.provenance, ensure_ascii=False) if participant.provenance else None,
        }
        for block_index, (version, subtopic) in enumerate(participant.blocks, start=1):
            row[f"block{block_index}_version"] = version
            row[f"block{block_index}_subtopic"] = subtopic
        for step in participant.plan:
            if "form" in step:
                row[f"block{step['block_index']}_{step['type'].split('_')[0]}_form"] = step["form"]
        for field in BACKGROUND_FIELDS:
            row[field] = answers.get("background", {}).get(field)
        rows.append(row)
    return rows


def attempt_grades(db: Session, participant_id: int | None = None) -> dict[int, dict]:
    """Joined from immutable grading events. Historical attempts can have no event."""
    statement = select(Event).where(Event.type == "attempt_graded").order_by(Event.id)
    if participant_id is not None:
        statement = statement.where(Event.participant_id == participant_id)
    return {
        event.payload["attempt_id"]: {key: event.payload.get(key) for key in GRADING_COLUMNS}
        for event in db.exec(statement).all()
    }


def attempt_rows(db: Session) -> list[dict]:
    participants = participants_by_id(db)
    grades = attempt_grades(db)
    rows = []
    for attempt in db.exec(select(Attempt).order_by(Attempt.participant_id, Attempt.step_index)).all():
        participant = participants[attempt.participant_id]
        version, subtopic = (participant.blocks[attempt.block_index - 1]
                             if attempt.block_index and 1 <= attempt.block_index <= len(participant.blocks) else (None, None))
        row = {
            **session_fields(participant),
            "attempt_id": attempt.id,
            "step_index": attempt.step_index,
            "block_index": attempt.block_index,
            "version": version,
            "subtopic": subtopic,
            "problem_id": attempt.problem_id,
            "role": attempt.role,
            "score": attempt.score,
            "full_program_passed": attempt.full_program_passed,
            "needs_review": attempt.needs_review,
            "submit_reason": attempt.submit_reason,
            "started_at_ms": attempt.started_at_ms,
            "submitted_at_ms": attempt.submitted_at_ms,
            "duration_s": (attempt.submitted_at_ms - attempt.started_at_ms) / 1000,
        }
        step = participant.plan[attempt.step_index]
        if "question_ids" in step:
            row.update(form=step.get("form"), page=step.get("page"),
                       question_ids=json.dumps(step["question_ids"]), answers=json.dumps(attempt.answers),
                       step_results=json.dumps(attempt.step_results))
        for i in range(4):
            row[f"answer_{i + 1}"] = attempt.answers[i] if i < len(attempt.answers) else None
            row[f"step_{i + 1}_correct"] = attempt.step_results[i] if i < len(attempt.step_results) else None
        grade = grades.get(attempt.id)
        if grade:
            row.update(grade, review_reasons=json.dumps(grade["review_reasons"], ensure_ascii=False))
        rows.append(row)
    return rows


def quiz_item_rows(db: Session) -> list[dict]:
    participants = participants_by_id(db)
    rows = []
    for attempt in db.exec(select(Attempt).order_by(Attempt.id)).all():
        participant = participants[attempt.participant_id]
        step = participant.plan[attempt.step_index]
        for question_id, selected, correct in zip(step.get("question_ids", []), attempt.answers, attempt.step_results):
            rows.append({
                **session_fields(participant), "attempt_id": attempt.id, "step_index": attempt.step_index,
                "block_index": attempt.block_index, "problem_id": attempt.problem_id, "role": attempt.role,
                "form": step.get("form"), "page": step.get("page"),
                "question_id": question_id, "option_id": selected, "correct": correct,
            })
    return rows


def event_rows(db: Session) -> list[dict]:
    participants = participants_by_id(db)
    return [
        {
            "event_id": event.id,
            **session_fields(participants[event.participant_id]),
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


def response_rows(db: Session) -> list[dict]:
    participants = participants_by_id(db)
    return [
        {
            **session_fields(participants[response.participant_id]),
            "response_id": response.id,
            "step_index": response.step_index,
            "step_type": response.step_type,
            "block_index": response.block_index,
            "started_at_ms": response.started_at_ms,
            "submitted_at_ms": response.submitted_at_ms,
            "data": json.dumps(response.data, ensure_ascii=False),
        }
        for response in db.exec(select(StepResponse).order_by(StepResponse.id)).all()
    ]


def flatten_answers(data, prefix: str = "") -> list[tuple[str, object]]:
    """{"a": 1, "b": {"c": [2, 3]}} -> [("a", 1), ("b.c.1", 2), ("b.c.2", 3)]; an empty dict or list gives no row."""
    if isinstance(data, dict):
        items = data.items()
    elif isinstance(data, list):
        items = ((str(i), value) for i, value in enumerate(data, start=1))
    else:
        return [(prefix, data)]
    rows = []
    for key, value in items:
        rows.extend(flatten_answers(value, f"{prefix}.{key}" if prefix else str(key)))
    return rows


def answer_rows(db: Session) -> list[dict]:
    participants = participants_by_id(db)
    return [
        {
            **session_fields(participants[response.participant_id]),
            "response_id": response.id,
            "step_index": response.step_index,
            "step_type": response.step_type,
            "block_index": response.block_index,
            "question": question,
            "answer": answer,
        }
        for response in db.exec(select(StepResponse).order_by(StepResponse.id)).all()
        for question, answer in flatten_answers(response.data or {})
    ]


def export_manifest() -> dict:
    files = [config.CONTENT_DIR / name for name in ("problems.json", "texts.json", "llm_prompts.json", "dual-domain-texts.json",
                                                    "interactive-texts.json", "visual-texts.json")]
    files += [config.ROOT / "backend" / name for name in ("metrics.py", "plan.py", "questionnaires.py", "counterbalance.py", "runner.py", "harness.py",
                  *(f"{module}.py" for module in SCORING_MODULES))]
    return {
        "exported_at_ms": now_ms(),
        "export_schema_version": EXPORT_SCHEMA_VERSION,
        "measurement_version": MEASUREMENT_VERSION,
        "snapshot_scope": "These file hashes and settings describe the exporter. Use each participant's stored provenance for the study build.",
        "sha256": {str(path.relative_to(config.ROOT)): sha256(path.read_bytes()).hexdigest()
                   for path in files if path.exists()},
        "export_settings": {name: getattr(config, name) for name in (
            "PROTOCOL_VERSION", "TIME_SCALE", "ASK_MANIP_CHECK", "HINT_UNLOCK_SECONDS", "HINT_UNLOCK_REQUIRES_RUN",
            "INTEGRITY_AWAY_LIMIT_S", "CODE_RUNNER", "CODE_RUNNER_IMAGE",
        ) if hasattr(config, name)},
    }


def full_dump(db: Session) -> str:
    """Export plans and raw records with research join keys. The token grants access to the participant URL."""
    participants = participants_by_id(db)
    grades = attempt_grades(db)

    def raw_rows(model):
        return [{**record.model_dump(exclude={"participant_id"}), **session_fields(participants[record.participant_id])}
                for record in db.exec(select(model).order_by(model.id)).all()]

    dump = {
        **export_manifest(),
        "participants": [
            {**p.model_dump(exclude={"token", "id"}), **session_fields(p), "provenance_status": provenance_status(p)}
            for p in participants.values()
        ],
        "attempts": [{**row, **grades.get(row["id"], {})} for row in raw_rows(Attempt)],
        "step_responses": raw_rows(StepResponse),
        "events": raw_rows(Event),
        "blocks": all_block_rows(db),
    }
    if any(p.protocol_version in config.MCQ_PROTOCOLS for p in participants.values()):
        dump["export_schema_version"] = "research-export-v2"
        dump["measurement_versions"] = {config.PAPER_PROTOCOL: MEASUREMENT_VERSION,
                                        config.MCQ_PROTOCOL: MCQ_MEASUREMENT_VERSION,
                                        config.INTERACTIVE_PROTOCOL: INTERACTIVE_MEASUREMENT_VERSION,
                                        config.VISUAL_PROTOCOL: VISUAL_MEASUREMENT_VERSION}
        dump["quiz_items"] = quiz_item_rows(db)
        for protocol, version in ((config.MCQ_PROTOCOL, MCQ_MEASUREMENT_VERSION),
                                  (config.INTERACTIVE_PROTOCOL, INTERACTIVE_MEASUREMENT_VERSION),
                                  (config.VISUAL_PROTOCOL, VISUAL_MEASUREMENT_VERSION)):
            if all(p.protocol_version == protocol for p in participants.values()):
                dump["measurement_version"] = version
    return json.dumps(dump, ensure_ascii=False, indent=1)


# file name -> (function building the content, media type)
EXPORTS = {
    "participants.csv": (lambda db: to_csv(PARTICIPANT_COLUMNS, participant_rows(db)), "text/csv"),
    "blocks.csv": (lambda db: to_csv(BLOCK_COLUMNS, all_block_rows(db)), "text/csv"),
    "attempts.csv": (lambda db: to_csv(ATTEMPT_COLUMNS, attempt_rows(db)), "text/csv"),
    "quiz_items.csv": (lambda db: to_csv(QUIZ_ITEM_COLUMNS, quiz_item_rows(db)), "text/csv"),
    "events.csv": (lambda db: to_csv(EVENT_COLUMNS, event_rows(db)), "text/csv"),
    "responses.csv": (lambda db: to_csv(RESPONSE_COLUMNS, response_rows(db)), "text/csv"),
    "answers.csv": (lambda db: to_csv(ANSWER_COLUMNS, answer_rows(db)), "text/csv"),
    "dump.json": (full_dump, "application/json"),
}
