"""Prepare blind review packets and resolve two independent sets of step judgments offline."""

import argparse
import csv
import io
import json
import os
import re
import secrets
import sys
import tokenize
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from analysis import release  # noqa: E402
from analysis.release import CONTENT, KNOWN_RUBRIC_VERSIONS, RUBRIC, TEXTS, digest, read_json, rubric_version  # noqa: E402

STEPS = tuple(f"step_{i}" for i in range(1, 5))
RATING_FIELDS = ("review_id", "reviewer", *STEPS, "note")
RESOLUTION_FIELDS = ("review_id", "step", "resolver", "decision", "reason")


def write_json(path, data):
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")


def write_table(path, fields, rows):
    with path.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_table(path, fields):
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if set(reader.fieldnames or []) != set(fields):
            raise ValueError(f"{path.name} requires columns {', '.join(fields)}")
        rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError(f"{path.name} contains a record with the wrong number of cells")
    return rows


def blind_blank(answer, identifiers):
    """Remove comments for reviewers, keeping original strings in the frozen source dump."""
    lines = answer.splitlines(keepends=True)
    needs_privacy_check = False
    try:
        for token in tokenize.generate_tokens(io.StringIO(answer).readline):
            if token.type == tokenize.COMMENT:
                line, column = token.start
                lines[line - 1] = lines[line - 1][:column].rstrip()
    except (tokenize.TokenError, IndentationError):
        needs_privacy_check = True
    scrubbed = "\n".join(line.rstrip("\r\n") for line in lines)
    for identifier in sorted(identifiers, key=len, reverse=True):
        if identifier and identifier in scrubbed:
            needs_privacy_check = True
            scrubbed = scrubbed.replace(identifier, "[redacted]")
    return scrubbed, needs_privacy_check

def readable_packet(path, records):
    with path.open("x", encoding="utf-8") as file:
        file.write("# Blind grading packet\n\nFor each review ID, enter four step judgments in your own rating sheet.\n")
        for row in records:
            file.write(f"\n## {row['review_id']}\n\n{row['statement']}\n\n")
            blanks = "\n".join(f"{i}. {answer}" for i, answer in enumerate(row["answers"], 1))
            excerpt = f"{row['skeleton']}\n{blanks}"
            fence = "`" * max(3, 1 + max((len(run) for run in re.findall(r"`+", excerpt)), default=0))
            file.write(f"{fence}text\n{excerpt}\n{fence}\n")


def prepare(source, out, cohort, content=CONTENT, rubric=RUBRIC, *, texts=TEXTS, manifest=None,
            exclude_other_releases=False):
    if manifest is None:
        if cohort != "synthetic":
            raise ValueError("Select a frozen release with --release for recorded or pilot data")
        manifest = release.load_manifest()
    dump = read_json(source)
    selected, release_flow = release.validate_cohort(dump, manifest, cohort, exclude_other_releases=exclude_other_releases)
    release.validate_materials(manifest, content, texts, rubric)
    tasks = {row["id"]: row for row in read_json(content)}
    participants = {row["session_key"]: row for row in dump["participants"]}
    complete_flags = defaultdict(dict)
    for row in dump.get("blocks", []):
        if "session_complete" in row:
            index, key = row["block_index"], row["session_key"]
            if index in complete_flags[key]:
                raise ValueError("Duplicate block in dump")
            complete_flags[key][index] = row["session_complete"] is True
    roster = {key: {"status": person["status"],
                    "session_complete": (set(complete_flags[key]) == {1, 2, 3} and all(complete_flags[key].values())
                                         if key in complete_flags else None)}
              for key, person in participants.items() if key in selected}
    entries, packets, privacy_checks = {}, [], []
    for attempt in dump["attempts"]:
        key = attempt["session_key"]
        person = participants[key]
        if key not in roster or attempt["role"] not in {"pre", "post"}:
            continue
        index = attempt["step_index"]
        step = person["plan"][index]
        problem_id = attempt["problem_id"]
        role = attempt["role"]
        answers, automatic = attempt["answers"], attempt["step_results"]
        task = tasks[problem_id]
        review_id = secrets.token_hex(16)
        if task.get("kind") == "quiz":  # multiple choice (since 16 Dec 2026): objective, kept out of the blind packet
            entries[review_id] = {"attempt_id": attempt["id"], "session_key": key, "step_index": index,
                                  "block_index": step["block_index"], "version": step["version"], "role": role,
                                  "problem_id": problem_id, **roster[key], "objective": True,
                                  "automatic_steps": automatic, "automatic_score": attempt["score"],
                                  "full_program_passed": attempt["full_program_passed"],
                                  "needs_review": attempt["needs_review"], "scorer_version": attempt["scorer_version"],
                                  "answers_sha256": release.canonical_hash(answers)}
            continue
        identifiers = {key, str(person.get("code") or person.get("participant_code") or ""), person.get("token") or ""}
        blind = [blind_blank(answer, identifiers) for answer in answers]
        if any(check for _, check in blind):
            privacy_checks.append(review_id)
        packets.append({"review_id": review_id, "statement": task["statement"], "skeleton": task["skeleton"],
                        "answers": [answer for answer, _ in blind]})
        entries[review_id] = {"attempt_id": attempt["id"], "session_key": key, "step_index": index,
                              "block_index": step["block_index"], "version": step["version"], "role": role,
                              "problem_id": problem_id, **roster[key],
                              "automatic_steps": automatic, "automatic_score": attempt["score"],
                              "full_program_passed": attempt["full_program_passed"], "needs_review": attempt["needs_review"],
                              "scorer_version": attempt["scorer_version"], "answers_sha256": release.canonical_hash(answers)}
    if not packets:
        raise ValueError(f"No unaided submission in the {cohort} cohort")
    # Random IDs also randomize row order without publishing a mapping seed.
    packets.sort(key=lambda row: row["review_id"])
    out.mkdir(mode=0o700)
    reviewers, custody = out / "reviewers", out / "custody"
    reviewers.mkdir(mode=0o700)
    custody.mkdir(mode=0o700)
    packet = reviewers / "packet.json"
    release_id = release.canonical_hash(manifest)
    write_json(packet, {"release_id": release_id, "rubric_version": rubric_version(rubric),
                        "rubric_sha256": digest(rubric), "records": packets})
    readable_packet(reviewers / "packet.md", packets)
    write_table(reviewers / "rating_template.csv", RATING_FIELDS, [{"review_id": row["review_id"]} for row in packets])
    key = {"release_id": release_id, "rubric_version": rubric_version(rubric), "rubric_sha256": digest(rubric),
           "source_sha256": digest(source), "packet_sha256": digest(packet), "cohort": cohort,
           "release_flow": release_flow, "manual_privacy_check_ids": privacy_checks,
           "roster": roster, "entries": entries}
    write_json(custody / "key.json", key)
    return key


def read_ratings(path, review_ids):
    rows = read_table(path, RATING_FIELDS)
    result = {row["review_id"]: row for row in rows}
    reviewers = {row["reviewer"].strip() for row in rows}
    if set(result) != review_ids or len(rows) != len(result) or len(reviewers) != 1 or "" in reviewers:
        raise ValueError(f"{path.name} must contain one rating per case from one named reviewer")
    for row in rows:
        if any(row[step] not in {"0", "1", "?"} for step in STEPS):
            raise ValueError(f"{path.name} step values must be 0, 1 or ?")
        if any(row[step] == "?" for step in STEPS) and not row["note"].strip():
            raise ValueError(f"{path.name} needs a note for each unresolved case")
    return reviewers.pop(), result


def checked_resolutions(path, disagreements, reviewer_ids):
    resolutions = {}
    for row in read_table(path, RESOLUTION_FIELDS) if path else []:
        key = (row["review_id"], row["step"])
        if (key not in disagreements or key in resolutions or row["resolver"].strip() in (*reviewer_ids, "")
                or row["decision"] not in {"0", "1", "?"} or not row["reason"].strip()):
            raise ValueError("Resolution requires a disputed step, distinct resolver, judgment and reason")
        resolutions[key] = row
    return resolutions


def total_score(values):
    return 25 * sum(int(value) for value in values) if "?" not in values else None


def resolve(key_path, packet, first, second, out, resolution_path=None, *, rubric=RUBRIC):
    key = read_json(key_path)
    if key["packet_sha256"] != digest(packet) or key["rubric_sha256"] != digest(rubric):
        raise ValueError("Review packet or scoring manual differs from the frozen bundle")
    packet_fields = read_json(packet)
    if (key["rubric_version"] not in KNOWN_RUBRIC_VERSIONS or key["rubric_version"] != rubric_version(rubric)
            or any(packet_fields[field] != key[field] for field in ("release_id", "rubric_version", "rubric_sha256"))):
        raise ValueError("Review packet release differs from the frozen bundle")
    review_ids = {case for case, entry in key["entries"].items() if not entry.get("objective")}
    objective = sorted(set(key["entries"]) - review_ids)  # quizzes: the answer key decides, no reviewer
    reviewer_a, a = read_ratings(first, review_ids)
    reviewer_b, b = read_ratings(second, review_ids)
    if reviewer_a == reviewer_b:
        raise ValueError("Two independent reviewers must submit the ratings")
    disputes = {(review_id, step) for review_id in review_ids for step in STEPS
                if a[review_id][step] != b[review_id][step] or a[review_id][step] == "?"}
    resolutions = checked_resolutions(resolution_path, disputes, (reviewer_a, reviewer_b))
    results = {}
    for review_id in sorted(review_ids):
        judgment = [resolutions.get((review_id, step), {}).get("decision", "?") if (review_id, step) in disputes
                    else a[review_id][step] for step in STEPS]
        results[review_id] = {**key["entries"][review_id], "reviewer_a": a[review_id], "reviewer_b": b[review_id],
                              "resolutions": {step: resolutions[review_id, step] for step in STEPS
                                              if (review_id, step) in resolutions},
                              "adjudicated_steps": judgment, "adjudicated_score": total_score(judgment)}
    for review_id in objective:
        entry = key["entries"][review_id]
        judgment = ["1" if passed else "0" for passed in entry["automatic_steps"]]
        results[review_id] = {**entry, "reviewer_a": None, "reviewer_b": None, "resolutions": {},
                              "adjudicated_steps": judgment, "adjudicated_score": total_score(judgment)}
    joint_steps = [(a[r][step], b[r][step]) for r in review_ids for step in STEPS]
    summary = {"cases": len(review_ids), "objective_cases": len(objective), "joint_binary_steps": sum("?" not in pair for pair in joint_steps),
               "binary_agreements": sum(x == y and x != "?" for x, y in joint_steps), "disputed_steps": len(disputes),
               "unresolved_cases": sum(row["adjudicated_score"] is None for row in results.values()),
               "unresolved_steps": sum(row["adjudicated_steps"].count("?") for row in results.values())}
    out.mkdir(mode=0o700)
    dispute_rows = [{"review_id": case, "step": step, "first": a[case][step], "second": b[case][step],
                     "first_note": a[case]["note"], "second_note": b[case]["note"]} for case, step in sorted(disputes)]
    write_table(out / "blind_disputes.csv", ("review_id", "step", "first", "second", "first_note", "second_note"), dispute_rows)
    write_table(out / "resolution_template.csv", RESOLUTION_FIELDS, [{"review_id": r, "step": s} for r, s in sorted(disputes)])
    write_json(out / "results_PRIVATE.json", {"cohort": key["cohort"], "source_sha256": key["source_sha256"],
               "release_id": key["release_id"], "rubric_version": key["rubric_version"],
               "key_sha256": digest(key_path), "packet_sha256": digest(packet), "rubric_sha256": key["rubric_sha256"],
               "rating_a_sha256": digest(first), "rating_b_sha256": digest(second),
               "resolution_sha256": digest(resolution_path) if resolution_path else None, "summary": summary,
               "roster": key["roster"], "results": results})
    return summary


def reviewed_attempts(path, source, manifest, cohort, attempts, selected):
    """Rejoin frozen review judgments to unaided attempts from exactly the same raw export."""
    bundle = read_json(path)
    if (bundle["source_sha256"] != digest(source) or bundle["release_id"] != release.canonical_hash(manifest)
            or bundle["cohort"] != cohort or bundle["rubric_sha256"] != manifest["rubric"]["sha256"]
            or bundle["rubric_version"] != manifest["rubric"]["version"]):
        raise ValueError("Adjudication bundle differs from the selected source, cohort, release or rubric")
    source_attempts = {a["id"]: a for a in attempts if a["role"] in ("pre", "post") and a["session_key"] in selected}
    result = {}
    for review_id, record in bundle["results"].items():
        attempt_id = record["attempt_id"]
        attempt = source_attempts.get(attempt_id)
        if (attempt is None or attempt_id in result
                or any(record[key] != attempt[key] for key in ("session_key", "step_index", "block_index", "role", "problem_id", "scorer_version"))
                or record["automatic_score"] != attempt["score"] or record["automatic_steps"] != attempt["step_results"]
                or record["answers_sha256"] != release.canonical_hash(attempt["answers"])):
            raise ValueError(f"Invalid or duplicate adjudication for attempt {attempt_id}")
        a, b = record["reviewer_a"], record["reviewer_b"]
        if (a["review_id"] != review_id or b["review_id"] != review_id or not a["reviewer"].strip()
                or not b["reviewer"].strip() or a["reviewer"].strip() == b["reviewer"].strip()):
            raise ValueError(f"Missing independent judgments for attempt {attempt_id}")
        resolved = record["resolutions"]
        disputed = {step for step in STEPS if a[step] != b[step] or a[step] == "?"}
        if any(value not in {"0", "1", "?"} for review in (a, b) for value in (review[step] for step in STEPS)):
            raise ValueError(f"Invalid reviewer step for attempt {attempt_id}")
        if any(step not in disputed or row["review_id"] != review_id or row["step"] != step
               or row["resolver"].strip() in ("", a["reviewer"].strip(), b["reviewer"].strip())
               or row["decision"] not in {"0", "1", "?"} or not row["reason"].strip() for step, row in resolved.items()):
            raise ValueError(f"Invalid adjudicator resolution for attempt {attempt_id}")
        steps = [resolved.get(step, {}).get("decision", "?") if step in disputed else a[step] for step in STEPS]
        score = total_score(steps)
        if record["adjudicated_steps"] != steps or record["adjudicated_score"] != score:
            raise ValueError(f"Adjudicated steps or score disagree with the review record for attempt {attempt_id}")
        result[attempt_id] = score
    return result


def main(argv=None):
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("--dump", type=Path, required=True)
    prep.add_argument("--cohort", choices=("real", "pilot", "synthetic"), required=True)
    prep.add_argument("--content", type=Path, default=CONTENT)
    prep.add_argument("--texts", type=Path, default=TEXTS)
    prep.add_argument("--rubric", type=Path, default=RUBRIC)
    prep.add_argument("--release", type=Path)
    prep.add_argument("--exclude-other-releases", action="store_true")
    merge = commands.add_parser("resolve")
    for name in ("key", "packet", "first", "second"):
        merge.add_argument(f"--{name}", type=Path, required=True)
    merge.add_argument("--resolutions", type=Path)
    merge.add_argument("--rubric", type=Path, default=RUBRIC)
    for command in (prep, merge):
        command.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            if args.exclude_other_releases and args.release is None:
                parser.error("--release is required for explicit release selection")
            manifest = release.load_manifest(args.release) if args.release else None
            key = prepare(args.dump, args.out, args.cohort, args.content, args.rubric, texts=args.texts,
                          manifest=manifest, exclude_other_releases=args.exclude_other_releases)
            print(f"Prepared {len(key['entries'])} {args.cohort} cases. Inspect the blind packet before sharing.")
        else:
            print(json.dumps(resolve(args.key, args.packet, args.first, args.second, args.out, args.resolutions,
                                     rubric=args.rubric)))
    except release.ReleaseError as error:
        args.out.mkdir(mode=0o700)
        write_json(args.out / "release_flow.json", error.flow)
        parser.exit(1, f"Adjudication stopped. {error}\n")
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.exit(1, f"Adjudication stopped. {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
