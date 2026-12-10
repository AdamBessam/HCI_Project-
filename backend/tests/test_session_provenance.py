import json
from hashlib import sha256
from uuid import UUID

from backend import config
from backend.content import get_problems, load_texts
from backend.models import Participant
from backend.tests.api_helpers import new_participant, query, state, url


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def test_session_uses_creation_snapshot_for_export_and_recovery(client, engine, monkeypatch):
    participant = new_participant(engine, is_pilot=True)
    assert UUID(participant.session_key).version == 4
    provenance = participant.provenance
    assert provenance["schema_version"] == "session-provenance-v1"
    assert provenance["plan_sha256"] == digest(participant.plan)
    assert provenance["build"]["scoring_sha256"] == sha256((config.ROOT / "backend/scoring.py").read_bytes()).hexdigest()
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
