"""Tests of the analysis script (SPEC §11.1), on small hand-made tables and on simulated data."""

import csv
import math

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy")
pytest.importorskip("matplotlib")

from analysis import analyze, simulate  # noqa: E402
from backend.export import PARTICIPANT_COLUMNS  # noqa: E402
from backend.metrics import BLOCK_COLUMNS  # noqa: E402


# --- statistics helpers ---------------------------------------------------------------------------


def test_holm_correction():
    assert analyze.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert analyze.holm([0.5, 0.6]) == pytest.approx([1.0, 1.0])  # capped at 1
    adjusted = analyze.holm([0.02, math.nan])
    assert adjusted[0] == pytest.approx(0.02) and math.isnan(adjusted[1])  # not computable tests are left out


def test_rank_biserial():
    assert analyze.rank_biserial(np.array([1.0, 2.0, 3.0])) == 1.0
    assert analyze.rank_biserial(np.array([-1.0, -2.0])) == -1.0
    assert analyze.rank_biserial(np.array([1.0, -2.0, 3.0, 0.0])) == pytest.approx((1 + 3 - 2) / 6)  # zeros dropped


def test_friedman_kendalls_w():
    same_order = np.array([[1, 2, 3], [10, 20, 30], [0, 5, 9]], dtype=float)
    result = analyze.friedman_test(same_order, "test")
    assert result["effect_size"] == pytest.approx(1.0)  # every participant ranks the versions the same way
    assert result["df"] == 2 and result["n"] == 3


def test_tests_that_cannot_be_computed_say_so():
    constant = np.array([[1, 1, 1], [2, 2, 2]], dtype=float)
    assert "not computable" in analyze.friedman_test(constant, "test")["note"]
    assert "not computable" in analyze.wilcoxon_test(constant, "system", "learner", "test")["note"]
    blocks = [{"version": "system", "full_solution_share": 0.5, "post_score": s} for s in (0, 50, 100)]
    assert "not computable" in analyze.spearman_test(blocks, "system", "test")["note"]


def test_by_participant_keeps_complete_participants_only():
    blocks = [
        {"participant_code": "P1", "version": "answer_first", "post_score": 25.0},
        {"participant_code": "P1", "version": "system", "post_score": 50.0},
        {"participant_code": "P1", "version": "learner", "post_score": 75.0},
        {"participant_code": "P2", "version": "answer_first", "post_score": 25.0},
        {"participant_code": "P2", "version": "system", "post_score": math.nan},  # skipped step
        {"participant_code": "P2", "version": "learner", "post_score": 75.0},
    ]
    assert analyze.by_participant(blocks, "post_score").tolist() == [[25.0, 50.0, 75.0]]


# --- the whole script on simulated data -------------------------------------------------------------


@pytest.fixture
def simulated(tmp_path):
    """24 simulated participants, plus one unfinished session and one pilot that must be excluded."""
    participants, blocks = simulate.simulate(26, seed=3)
    participants[24]["status"] = "in_progress"  # SIM25
    participants[25]["time_scale"] = 0.1  # SIM26
    simulate.write(tmp_path / "data", participants, blocks)
    return tmp_path


def read(path):
    with open(path, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def test_simulated_files_use_the_export_format(simulated):
    assert list(read(simulated / "data" / "blocks.csv")[0]) == BLOCK_COLUMNS
    assert list(read(simulated / "data" / "participants.csv")[0]) == PARTICIPANT_COLUMNS


def test_full_analysis(simulated):
    out = simulated / "output"
    assert analyze.main(["--data", str(simulated / "data"), "--out", str(out)]) == 0

    report = (out / "report.md").read_text(encoding="utf-8")
    assert "Participants analysed: **24**" in report
    assert "1 unfinished session(s) excluded: SIM25" in report
    assert "1 pilot session(s) (time_scale != 1) excluded: SIM26" in report
    for section in ["## RQ1: post-test score", "## RQ1.2", "## RQ2: prediction gap", "## Perceived control",
                    "## Manipulation check"]:
        assert section in report
    assert "Friedman test: χ²(2) = " in report
    assert "Free chatbot use:" in report

    tests = read(out / "tests.csv")
    assert [t["analysis"] for t in tests] == (
        ["RQ1 post_score"] * 4 + ["RQ1.2"] * 3 + ["RQ2 gap"] * 4 + ["Perceived control"] * 4 + ["Manipulation check"]
    )
    rq12 = [t["comparison"] for t in tests if t["analysis"] == "RQ1.2"]
    assert rq12 == [f"full_solution_share vs post_score ({v})" for v in ("answer_first", "system", "learner")]
    control = tests[11]  # Friedman on perceived control
    assert float(control["p"]) < 0.05  # big invented effect
    manipulation = tests[-1]
    assert float(manipulation["p"]) < 0.05 and float(manipulation["effect_size"]) > 0

    post_rows = [d for d in read(out / "descriptives.csv") if d["measure"] == "post_score"]
    assert [int(d["n"]) for d in post_rows] == [24, 24, 24]
    for name in ["fig_post_score.png", "fig_predicted_vs_solved.png", "fig_gap.png", "fig_control.png",
                 "fig_rq12_solution_vs_post.png"]:
        assert (out / name).stat().st_size > 10_000


def test_manipulation_check_is_skipped_when_it_was_not_asked(tmp_path):
    participants, blocks = simulate.simulate(12, seed=4)
    for block in blocks:
        block["manip_check"] = ""  # ASK_MANIP_CHECK=false: the column is empty in the export
    simulate.write(tmp_path / "data", participants, blocks)
    assert analyze.main(["--data", str(tmp_path / "data"), "--out", str(tmp_path / "out")]) == 0
    assert "Manipulation check" not in [t["analysis"] for t in read(tmp_path / "out" / "tests.csv")]
    assert "Not analysed: `manip_check` has no data" in (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
    assert (tmp_path / "out" / "fig_control.png").exists()


def test_pilots_and_unfinished_sessions_can_be_included(simulated):
    out = simulated / "output"
    analyze.main(["--data", str(simulated / "data"), "--out", str(out), "--include-pilots", "--include-incomplete"])
    assert "Participants analysed: **26**" in (out / "report.md").read_text(encoding="utf-8")


def test_missing_exports_are_explained(tmp_path, capsys):
    assert analyze.main(["--data", str(tmp_path), "--out", str(tmp_path / "out")]) == 1
    assert "Export buttons" in capsys.readouterr().out
