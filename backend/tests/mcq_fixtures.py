"""Small synthetic banks with different exercise sizes for protocol rehearsals."""

import json

from backend.counterbalance import DOMAINS


def write_banks(path):
    path.mkdir()
    for domain in DOMAINS:
        def item(key):
            return {"id": key, "prompt": f"Fixture question {key}. Select Alpha.",
                    "options": [{"id": letter, "text": label}
                                for letter, label in zip("BACD", ("Beta", "Alpha", "Gamma", "Delta"))],
                    "correctOptionId": "A"}

        bank = {
            "schemaVersion": 1, "id": domain, "title": f"Fixture {domain}",
            "reference": {"title": f"Fixture {domain} reference", "sections": [
                {"title": "Synthetic example", "body": "Reference text for a technical rehearsal."},
            ]},
            "forms": {form: [item(f"{form}{i}") for i in range(1, 9)] for form in ("X", "Y")},
            "training": [
                {"id": f"train{exercise}", "title": f"Fixture practice {exercise}", "prompt": "Synthetic exercise.",
                 "questions": [item(f"T{exercise}Q{i}") for i in range(1, count + 1)],
                 "hints": [{"level": n, "title": f"Level {n}", "text": f"Fixture hint {n}."} for n in range(1, 5)]}
                for exercise, count in ((1, 2), (2, 5))
            ],
        }
        (path / f"{domain}.json").write_text(json.dumps(bank), encoding="utf-8")
    return path
