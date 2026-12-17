# Pilot log (R06) — no names, codes only

Record each pilot here, and each change it caused. This is the evidence for the report's "take feedback into
account" and "user-centred design" criteria.

## Pilots P01–P02 (build before 13 Dec 2026)

- Timers 120 s (pre, post, tutorial) and 180 s (practice); 30 s hint interval in system and learner.
- Outcome (from the commit history): timeouts on 8/16 (P01) and 15/16 (P02) problems; difficulty reading the
  problems in time; request for a pause between parts.
- Changes caused (commits `fde18bd`, `4c50b50`, 13 Dec): structured task statements with a worked example note;
  pause before Part 2; timers 180 s / 240 s; learner without interval.
- To complete by the team: per-problem timeouts and scores (from the pilot exports), participant comments.

## Pilot of the amended build (date: [ ])

| Code | Order / rotation | Duration | Timeouts | Comments | Gate output |
|---|---|---|---|---|---|
| | | | | | |

Run `python analysis/pilot_gates.py --dump <pilot dump.json>` and paste its table here.

**Changes decided after this pilot:** (each with its commit)
