"""Tests for the review tools: pilot gates (R02), model sensitivity (R15), step errors (R16)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from analysis import model_sensitivity, pilot_gates, step_errors

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def simulated(tmp_path_factory):
    out = tmp_path_factory.mktemp("sim")
    subprocess.run([sys.executable, str(ROOT / "analysis/simulate.py"), "--n", "12", "--seed", "8", "--out", str(out)],
                   check=True, capture_output=True)
    return json.loads((out / "dump.json").read_text(encoding="utf-8"))


def test_pilot_gates_report_every_gate(simulated):
    rows = pilot_gates.gates(simulated)
    assert [name for name, _, _ in rows] == ["1. Timeouts", "2. Floor/ceiling", "3. Duration", "4. Manipulation check"]
    assert all(result in {"PASS", "REVIEW", "N/A"} for _, result, _ in rows)


def test_pilot_gates_flag_a_problem_that_mostly_times_out(simulated):
    dump = json.loads(json.dumps(simulated))
    for attempt in dump["attempts"]:
        attempt["submit_reason"] = "timeout" if attempt["problem_id"] == "sw_pre" else "submit"
    gate = dict((name, (result, detail)) for name, result, detail in pilot_gates.gates(dump))["1. Timeouts"]
    assert gate[0] == "REVIEW" and "sw_pre" in gate[1]


def test_model_recovers_an_injected_gain_difference(simulated):
    dump = json.loads(json.dumps(simulated))
    version = {(b["session_key"], int(b["block_index"])): b["version"] for b in dump["blocks"]}
    for attempt in dump["attempts"]:  # +20 pp on every system post-test: the gain difference rises by 20 pp
        if attempt["role"] == "post" and version[(attempt["session_key"], int(attempt["block_index"]))] == "system":
            attempt["score"] = attempt["score"] + 20
    before = model_sensitivity.estimate(simulated, resamples=50)["system_minus_learner_gain_pp"]
    after = model_sensitivity.estimate(dump, resamples=50)["system_minus_learner_gain_pp"]
    assert after - before == pytest.approx(20, abs=0.01)


def test_step_errors_prefer_resolved_adjudication(simulated):
    attempt = next(a for a in simulated["attempts"] if a["role"] == "pre")
    bundle = {"results": {"r1": {"attempt_id": attempt["id"], "adjudicated_steps": ["1", "1", "1", "1"]},
                          "r2": {"attempt_id": -1, "adjudicated_steps": ["1", "?", "0", "1"]}}}
    judged = step_errors.adjudicated_steps_from(bundle)
    assert judged == {attempt["id"]: [1, 1, 1, 1]}  # the unresolved record keeps its automatic result
    rows = step_errors.table(simulated, judged)
    assert sum(row["n"] for row in rows) == sum(a["role"] in ("pre", "post") for a in simulated["attempts"])
    assert any("adjudicated" in row["source"] for row in rows)
