"""Prepare blind review packets and resolve two independent sets of step judgments offline."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import secrets
import sys
import tokenize
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUBRIC = Path(__file__).with_name("SCORING_MANUAL.md")
CONTENT = ROOT / "content/problems.json"
PROTOCOL = "paper-aligned-v1"
RUBRIC_VERSION = "semantic-rubric-draft-v1"
STEPS = tuple(f"step_{i}" for i in range(1, 5))
RATING_FIELDS = ("review_id", "reviewer", *STEPS, "note")
RESOLUTION_FIELDS = ("review_id", "step", "resolver", "decision", "reason")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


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


def cohort_matches(session, cohort):
    return session.get("protocol_version") == PROTOCOL and (
        (cohort == "synthetic" and session.get("data_origin") == "synthetic")
        or (session.get("data_origin") == "recorded" and session.get("is_pilot") is (cohort == "pilot")
            and cohort in {"real", "pilot"})
    )


def prepare(source, out, cohort, content=CONTENT, rubric=RUBRIC):
    dump = read_json(source)
    content_hash = digest(content)
    recorded_hash = dump.get("sha256", {}).get("content/problems.json")
    if recorded_hash and recorded_hash != content_hash:
        raise ValueError("The task file differs from the content fingerprint in the frozen dump")
    tasks = {row["id"]: row for row in read_json(content)}
    participants = {row["session_key"]: row for row in dump["participants"]}
    if len(participants) != len(dump["participants"]):
        raise ValueError("Duplicate session key in dump")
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
              for key, person in participants.items() if cohort_matches(person, cohort)}
    entries, packets, seen, privacy_checks = {}, [], set(), []
    for attempt in dump["attempts"]:
        key = attempt["session_key"]
        person = participants[key]
        if key not in roster or attempt["role"] not in {"pre", "post"}:
            continue
        if attempt.get("protocol_version") != PROTOCOL:
            raise ValueError("Unaided attempt protocol conflicts with the session")
        index = attempt["step_index"]
        planned = [step for step in person["plan"] if step["index"] == index]
        problem_id = attempt["problem_id"]
        role = attempt["role"]
        if (len(planned) != 1 or planned[0]["problem_id"] != problem_id or
                planned[0]["type"] != {"pre": "pre_test", "post": "post_test"}[role] or
                planned[0]["block_index"] != attempt["block_index"] or (key, index) in seen):
            raise ValueError("Unaided attempt is duplicated or conflicts with the stored plan")
        step = planned[0]
        seen.add((key, index))
        answers, automatic = attempt["answers"], attempt["step_results"]
        if (len(answers) != 4 or any(not isinstance(value, str) for value in answers) or
                len(automatic) != 4 or any(type(value) is not bool for value in automatic) or attempt["score"] != 25 * sum(automatic)):
            raise ValueError("Unaided attempt has invalid blanks or automatic step scores")
        task = tasks[problem_id]
        review_id = secrets.token_hex(16)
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
                              "full_program_passed": attempt["full_program_passed"], "needs_review": attempt["needs_review"]}
    if not packets:
        raise ValueError(f"No unaided submission in the {cohort} cohort")
    # Random IDs also randomize row order without publishing a mapping seed.
    packets.sort(key=lambda row: row["review_id"])
    out.mkdir(mode=0o700)
    reviewers, custody = out / "reviewers", out / "custody"
    reviewers.mkdir(mode=0o700)
    custody.mkdir(mode=0o700)
    packet = reviewers / "packet.json"
    write_json(packet, {"rubric_version": RUBRIC_VERSION, "rubric_sha256": digest(rubric), "records": packets})
    readable_packet(reviewers / "packet.md", packets)
    write_table(reviewers / "rating_template.csv", RATING_FIELDS, [{"review_id": row["review_id"]} for row in packets])
    key = {"rubric_version": RUBRIC_VERSION, "rubric_sha256": digest(rubric), "content_sha256": content_hash,
           "source_sha256": digest(source), "packet_sha256": digest(packet), "cohort": cohort,
           "source_content_hash_verified": bool(recorded_hash), "manual_privacy_check_ids": privacy_checks,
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


def resolve(key_path, packet, first, second, out, resolution_path=None):
    key = read_json(key_path)
    if key["packet_sha256"] != digest(packet) or key["rubric_sha256"] != digest(RUBRIC):
        raise ValueError("Review packet or scoring manual differs from the frozen bundle")
    review_ids = set(key["entries"])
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
    joint_steps = [(a[r][step], b[r][step]) for r in review_ids for step in STEPS]
    summary = {"cases": len(review_ids), "joint_binary_steps": sum("?" not in pair for pair in joint_steps),
               "binary_agreements": sum(x == y and x != "?" for x, y in joint_steps), "disputed_steps": len(disputes),
               "unresolved_cases": sum(row["adjudicated_score"] is None for row in results.values()),
               "unresolved_steps": sum(row["adjudicated_steps"].count("?") for row in results.values())}
    out.mkdir(mode=0o700)
    dispute_rows = [{"review_id": case, "step": step, "first": a[case][step], "second": b[case][step],
                     "first_note": a[case]["note"], "second_note": b[case]["note"]} for case, step in sorted(disputes)]
    write_table(out / "blind_disputes.csv", ("review_id", "step", "first", "second", "first_note", "second_note"), dispute_rows)
    write_table(out / "resolution_template.csv", RESOLUTION_FIELDS, [{"review_id": r, "step": s} for r, s in sorted(disputes)])
    write_json(out / "results_PRIVATE.json", {"cohort": key["cohort"], "source_sha256": key["source_sha256"],
               "key_sha256": digest(key_path), "packet_sha256": digest(packet), "rubric_sha256": key["rubric_sha256"],
               "rating_a_sha256": digest(first), "rating_b_sha256": digest(second),
               "resolution_sha256": digest(resolution_path) if resolution_path else None, "summary": summary,
               "roster": key["roster"], "results": results})
    return summary


def sensitivity(results_path, out):
    from analysis import analyze

    bundle = read_json(results_path)
    sessions = defaultdict(list)
    for record in bundle["results"].values():
        sessions[record["session_key"]].append(record)
    dispositions, blocks = Counter(), []
    for key in bundle["roster"]:
        records = sessions[key]
        if not records:
            dispositions["no submitted unaided attempts"] += 1
            continue
        if any(record["status"] != "completed" or record["session_complete"] is False for record in records):
            dispositions["incomplete sessions"] += 1
            continue
        if any(record["session_complete"] is None for record in records):
            dispositions["missing protocol completeness"] += 1
            continue
        if any(record["adjudicated_score"] is None for record in records):
            dispositions["sessions with unresolved judgments"] += 1
            continue
        conditions = defaultdict(list)
        for record in records:
            conditions[record["version"]].append(record)
        if set(conditions) != set(analyze.VERSIONS) or any(
            Counter(row["problem_id"].rsplit("_", 1)[-1] for row in group) != {"pre": 1, "post1": 1, "post2": 1}
            for group in conditions.values()
        ):
            dispositions["sessions with incomplete unaided phases"] += 1
            continue
        dispositions["paired sessions"] += 1
        for version, group in conditions.items():
            pre = next(row for row in group if row["role"] == "pre")
            post = [row for row in group if row["role"] == "post"]
            post1 = next(row for row in post if row["problem_id"].endswith("post1"))
            row = {"session_key": key, "version": version}
            for source, field in (("automatic", "automatic_score"), ("adjudicated", "adjudicated_score")):
                row[f"{source}_gain"] = sum(probe[field] for probe in post) / 2 - pre[field]
                row[f"{source}_matched_gain"] = post1[field] - pre[field]
            blocks.append(row)
    out.mkdir(mode=0o700)
    analyses = []
    for source in ("automatic", "adjudicated"):
        analysis_name = f"{bundle['cohort']} {source} learning gain sensitivity"
        analyses.extend(analyze.omnibus_and_pairs(blocks, f"{source}_gain", analysis_name, central=True))
        pair = analyze.CENTRAL_PAIR
        matched = analyze.by_participant(blocks, f"{source}_matched_gain", pair)
        analyses.append(analyze.wilcoxon_test(matched, *pair, f"{analysis_name}, matched post1 secondary"))
    analyze.write_csv(out / "tests.csv", analyses)
    columns = ("session_key", "version", "automatic_gain", "adjudicated_gain", "automatic_matched_gain", "adjudicated_matched_gain")
    analyze.write_csv(out / "paired_blocks_PRIVATE.csv", blocks, columns)
    write_json(out / "summary.json", {"cohort": bundle["cohort"], "source_sha256": bundle["source_sha256"],
                                   "analysis_scope": "Shared complete-case sample. Both scoring methods are descriptive sensitivities.",
                                   "sessions": dispositions})
    return dispositions


def main(argv=None):
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("--dump", type=Path, required=True)
    prep.add_argument("--cohort", choices=("real", "pilot", "synthetic"), required=True)
    prep.add_argument("--content", type=Path, default=CONTENT)
    merge = commands.add_parser("resolve")
    for name in ("key", "packet", "first", "second"):
        merge.add_argument(f"--{name}", type=Path, required=True)
    merge.add_argument("--resolutions", type=Path)
    analyse = commands.add_parser("sensitivity")
    analyse.add_argument("--results", type=Path, required=True)
    for command in (prep, merge, analyse):
        command.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            key = prepare(args.dump, args.out, args.cohort, args.content)
            print(f"Prepared {len(key['entries'])} {args.cohort} cases. Inspect the blind packet before sharing.")
        elif args.command == "resolve":
            print(json.dumps(resolve(args.key, args.packet, args.first, args.second, args.out, args.resolutions)))
        else:
            print(json.dumps(sensitivity(args.results, args.out)))
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.exit(1, f"Adjudication stopped. {error}\n")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    sys.exit(main())
