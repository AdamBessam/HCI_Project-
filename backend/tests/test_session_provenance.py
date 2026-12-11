import json
from hashlib import sha256
from uuid import UUID

from sqlmodel import Session, select

from backend import config
from backend.content import get_problems, load_texts
from backend.models import Attempt, Event, Participant
from backend.scoring import SCORER_VERSION
from backend.tests.api_helpers import go_to_step, new_participant, query, state, submit, url


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def test_session_uses_creation_snapshot_for_export_and_recovery(client, engine, monkeypatch):
    participant = new_participant(engine, is_pilot=True)
    assert UUID(participant.session_key).version == 4
    provenance = participant.provenance
    assert provenance["schema_version"] == "session-provenance-v2"
    assert provenance["runtime"]["hint_cooldown"] == {
        "policy": "elapsed-since-revelation-v1", "base_interval_ms": 30_000, "effective_interval_ms": 30_000,
        "conditions": ["system", "learner"],
    }
    assert provenance["plan_sha256"] == digest(participant.plan)
    assert provenance["build"]["scoring_implementation"] == SCORER_VERSION == "semantic-context-v3"
    for module in ("scoring", "semantic_grading", "grading_profiles", "grading_oracles"):
        assert provenance["build"][f"{module}_sha256"] == sha256(
            (config.ROOT / "backend" / f"{module}.py").read_bytes()
        ).hexdigest()
    problems = get_problems()
    texts = load_texts()
    assert provenance["content"] == {
        "problems_sha256": digest({
            key: p.model_dump(mode="json", exclude={"hints", "tests"}) for key, p in problems.items()
        }),
        "hints_sha256": digest({key: p.hints for key, p in problems.items()}),
        "hidden_tests_sha256": digest({key: [test.model_dump() for test in p.tests] for key, p in problems.items()}),
        "questionnaire_sha256": digest({key: texts[key] for key in ("prediction", "questionnaire")}),
        "participant_texts_sha256": digest(texts),
    }
    assert provenance["runtime"]["effective_time_limits_s"]["pre_test"] == 120
    assert provenance["is_pilot"] is True
    assert state(client, participant.token)["session_key"] == participant.session_key
    monkeypatch.setattr(config, "INTEGRITY_AWAY_LIMIT_S", 99)
    assert client.get(url(participant.token, "state")).status_code == 409
    assert client.get("/api/admin/export/dump.json").status_code == 401
    assert client.post("/api/admin/login", json={"pin": config.ADMIN_PIN}).status_code == 200
    dump = client.get("/api/admin/export/dump.json")
    assert dump.headers["cache-control"] == "no-store"
    assert dump.json()["export_settings"]["INTEGRITY_AWAY_LIMIT_S"] == 99
    assert dump.json()["participants"][0]["provenance"] == provenance == query(engine, Participant)[0].provenance
    assert participant.token not in dump.text


def test_archived_scoring_snapshot_and_scores_survive_a_new_release(client, engine):
    participant = new_participant(engine, is_pilot=True)
    token = participant.token
    current = go_to_step(client, token, "tutorial")
    assert submit(client, token, current["step"]["index"], answers=[""] * 4).status_code == 200
    # A fixture for a session created by the earlier release already has its own known metadata.
    with Session(engine) as db:
        participant = db.get(Participant, participant.id)
        provenance = dict(participant.provenance)
        provenance["build"] = {"scoring_implementation": "blank-substitution-v1", "scoring_sha256": "archived-fixture"}
        participant.provenance = provenance
        db.delete(db.exec(select(Event).where(Event.type == "attempt_graded")).one())
        db.commit()

    assert client.get(url(token, "state")).status_code == 409
    assert client.post("/api/admin/login", json={"pin": config.ADMIN_PIN}).status_code == 200
    dump = client.get("/api/admin/export/dump.json").json()
    assert dump["participants"][0]["provenance"]["build"] == provenance["build"]
    assert "scorer_version" not in dump["attempts"][0]
    assert dump["attempts"][0]["score"] == query(engine, Attempt)[0].score == 0
