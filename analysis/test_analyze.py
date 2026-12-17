"""Corrected analysis tests on hand-made data and generated exports."""

import csv
import itertools
from collections import Counter

import numpy as np
import pytest
from scipy import stats

from analysis import allocation, analyze, release, simulate
from backend.counterbalance import ORDERS, assign, blocks_for, rotated_subtopics
from backend.export import PARTICIPANT_COLUMNS
from backend.metrics import BLOCK_COLUMNS


def read(path):
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def test_exact_signed_rank_handles_ties_and_zeros():
    differences = np.array([1., 1., -2., 4., 0.])
    ranks = stats.rankdata(abs(differences[:-1]))
    observed = abs(np.sign(differences[:-1]) @ ranks)
    expected = sum(abs(np.array(sign) @ ranks) >= observed for sign in itertools.product((-1, 1), repeat=4)) / 16
    result = analyze.wilcoxon_test(np.column_stack((differences, np.zeros(5))), "system", "learner", "tied")
    assert result["p"] == pytest.approx(expected)
    assert (result["n"], result["n_tied"], result["n_positive"], result["n_negative"]) == (5, 1, 3, 1)
    assert result["effect_size"] == pytest.approx((1.5 + 1.5 - 3 + 4) / 10)
    assert np.isnan(result["median_ci_low"])
    low, high, confidence = analyze.median_interval(np.arange(6))
    assert (low, high, confidence) == (0, 5, .96875)


def test_small_friedman_matches_brute_force_with_ties():
    table = np.array([[0, 0, 1], [1, 2, 2], [0, 1, 2]])
    expected = stats.friedmanchisquare(*table.T).statistic
    possible = list(itertools.product(*(list(itertools.permutations(row)) for row in table)))
    p = sum(stats.friedmanchisquare(*np.transpose(x)).statistic >= expected - 1e-10 for x in possible) / len(possible)
    result = analyze.friedman_test(table, "tied")
    assert result["p"] == pytest.approx(p)
    assert result["effect_size"] == pytest.approx(expected / 6)
    assert analyze.friedman_test(np.tile([1, 2, 3], (3, 1)), "ranked")["effect_size"] == pytest.approx(1)


def test_low_n_constant_and_structural_nulls_are_explicit():
    for n in (0, 1, 5):
        table = np.zeros((n, 3))
        assert np.isnan(analyze.friedman_test(table, "constant")["p"])
        assert np.isnan(analyze.wilcoxon_test(table[:, :2], "system", "learner", "constant")["p"])
    rows = [{"version": "system", "subtopic": "two_pointers", "full_solution_share": .5,
             "learning_gain": gain, "pre_score": 50., "post_score": 50. + gain} for gain in (0., 25., 50.)]
    results = analyze.exposure_analysis(rows)
    assert results[0]["test"] == "Unavailable" and "structurally" in results[0]["note"]
    assert "constant" in results[1]["note"] and np.isnan(results[1]["p"])
    assert "rank-deficient" in results[3]["note"]


def test_holm_keeps_prespecified_family_size_when_a_test_is_unavailable():
    assert analyze.holm([.01, .04, .03]) == pytest.approx([.03, .06, .06])
    adjusted = analyze.holm([.02, np.nan])
    assert adjusted[0] == pytest.approx(.04) and np.isnan(adjusted[1])


def test_post_test_rank_and_gain_rank_disagree(tmp_path):
    participants, blocks = simulate.simulate(6, seed=7)
    for block in blocks:
        if block["version"] == "system":
            pre, post = 75, 100
        elif block["version"] == "learner":
            pre, post = 0, 75
        else:
            pre, post = 25, 50
        block.update(pre_score=pre, post1_score=post, post2_score=None, post_score=post, learning_gain=post-pre,
                     matched_learning_gain=post-pre, gap=block["predicted"]-post, absolute_gap=abs(block["predicted"]-post))
    simulate.write(tmp_path, participants, blocks)
    selected, _ = analyze.load_data(tmp_path, "synthetic")
    assert np.all(analyze.by_participant(selected, "post_score", analyze.CENTRAL_PAIR)[:, 0] == 100)
    result = analyze.run_tests(selected)[1]
    assert (result["comparison"], result["n"], result["median_difference"], result["effect_size"]) == (
        "system minus learner", 6, -50, -1,
    )
    assert (result["p"], result["median_ci_low"], result["median_ci_high"]) == (.03125, -50, -50)
    assert all(r["system_minus_learner"] == -50 for r in analyze.paired_rows(selected) if r["measure"] == "learning_gain")


def test_missing_answer_first_does_not_remove_a_valid_pair():
    rows = [{"session_key": "x", "version": v, "learning_gain": gain}
            for v, gain in zip(analyze.VERSIONS, (np.nan, 40., 10.))]
    assert analyze.by_participant(rows, "learning_gain").shape == (0, 3)
    assert analyze.by_participant(rows, "learning_gain", analyze.CENTRAL_PAIR).tolist() == [[40., 10.]]


def test_version_and_cohort_exclusions_and_flag_sensitivity(tmp_path):
    participants, blocks = simulate.simulate(11, seed=3)
    for index, records in enumerate(participants):
        attrs = {}
        if index < 8:
            attrs = {"data_origin": "recorded"}
        if index == 6:
            attrs["is_pilot"] = True  # full-duration pilot
        if index == 7:
            attrs["protocol_version"] = "legacy-unversioned"
        records.update(attrs)
        for block in blocks[index * 3:index * 3 + 3]:
            block.update(attrs)
    participants[9]["status"] = "in_progress"
    for block in blocks[27:30]:
        block.update(session_status="in_progress", session_complete=False)
    blocks[0]["needs_review"] = True
    blocks[3]["integrity_flag"] = True
    blocks[30]["learning_gain"] = 999  # corrected protocol label cannot validate an incompatible metric
    simulate.write(tmp_path, participants, blocks)
    manifest = release.load_manifest()
    real, flow = analyze.load_data(tmp_path, manifest=manifest)
    assert len(real) == 18
    assert analyze.run_tests(real)[5]["n"] == 4
    assert [row["disposition"] for row in flow[6:10]] == [
        "other_cohort", "legacy_or_unknown_protocol", "other_cohort", "other_cohort",
    ]
    pilot, _ = analyze.load_data(tmp_path, "pilot", manifest=manifest)
    incomplete, flow = analyze.load_data(tmp_path, "synthetic", "incomplete")
    assert flow[10]["disposition"].startswith("invalid_export")
    assert len(pilot) == len(incomplete) == 3
    assert all(b["session_status"] == "in_progress" for b in incomplete)


def test_incomplete_block_never_imports_a_partial_post_aggregate(tmp_path):
    participants, blocks = simulate.simulate(1)
    block = blocks[0]
    block.update(post_complete=False, post_submitted=0, post1_score=None, post2_score=None, post_score=None, time_post_s=None,
                 learning_gain=None, matched_learning_gain=None, gap=None, absolute_gap=None, block_complete=False)
    for row in blocks:
        row.update(session_complete=False)
    simulate.write(tmp_path, participants, blocks)
    eligible, _ = analyze.load_data(tmp_path, "synthetic", "incomplete")
    assert len(eligible) == 3 and np.isnan(eligible[0]["post_score"])
    block["post_score"] = 0
    simulate.write(tmp_path, participants, blocks)
    eligible, flow = analyze.load_data(tmp_path, "synthetic", "incomplete")
    assert not eligible and "Invalid post phase" in flow[0]["disposition"]


def test_legacy_unversioned_exports_are_rejected(tmp_path, capsys):
    (tmp_path / "participants.csv").write_text("participant_code,status,time_scale\nP1,completed,1.0\n")
    assert analyze.main(["--data", str(tmp_path), "--out", str(tmp_path / "output"), "--cohort", "synthetic"]) == 1
    assert "dump.json" in capsys.readouterr().err


def test_simulated_analysis_keeps_synthetic_data_separate(tmp_path):
    data, out = tmp_path / "data", tmp_path / "out"
    simulate.write(data, *simulate.simulate(18, seed=3))
    assert list(read(data / "blocks.csv")[0]) == BLOCK_COLUMNS
    assert list(read(data / "participants.csv")[0]) == PARTICIPANT_COLUMNS
    args = ["--data", str(data), "--out", str(out)]
    with pytest.raises(SystemExit) as missing_release:
        analyze.main(args)
    assert missing_release.value.code == 2
    assert analyze.main(["--data", str(data), "--out", str(tmp_path / "real"), "--release", str(release.CANDIDATE)]) == 1
    assert analyze.main([*args, "--cohort", "synthetic"]) == 0
    assert "All measurements and effects are invented" in (out / "report.md").read_text()
    assert len(read(out / "participant_blocks.csv")) == 54
    assert len(read(out / "participant_pairs.csv")) == 90
    assert (out / "participant_outcomes.png").stat().st_size > 10_000
    tests = read(out / "tests.csv")
    assert len(tests) == 22 and [row for row in tests if row["analysis"] == "Manipulation check"][0]["n"] == "18"
    assert not any(row["analysis"] == "absolute_gap" for row in tests)


def test_counterbalance_default_and_offline_schedule():
    conditions, topics = analyze.VERSIONS, analyze.TOPICS
    assert set(map(tuple, ORDERS.values())) == set(itertools.permutations(conditions))
    assert len({tuple(rotated_subtopics(i)) for i in range(3)}) == 3
    proposed = allocation.schedule(20261210)
    assert proposed == allocation.schedule(20261210) and proposed != allocation.schedule(20261211)
    assert len({(slot["order_letter"], slot["rotation"]) for slot in proposed}) == 18
    for n in (6, 12, 18):
        default = [assign(number)[2] for number in range(1, n + 1)]
        offline = [blocks_for(slot["order_letter"], slot["rotation"]) for slot in proposed[:n]]
        for assignments in (default, offline):
            assert Counter(pair for blocks in assignments for pair in blocks) == dict.fromkeys(itertools.product(conditions, topics), n // 3)
            assert set(Counter((position, version) for blocks in assignments for position, (version, _) in enumerate(blocks)).values()) == {n // 3}
        topic_period = Counter((period, topic) for blocks in offline for period, (_, topic) in enumerate(blocks))
        assert len(topic_period) == 9 and set(topic_period.values()) == {n // 3}
        default_period = Counter((period, topic) for blocks in default for period, (_, topic) in enumerate(blocks))
        assert len(default_period) == n // 2
    after_dropout = Counter(pair for slot in proposed[:5] for pair in blocks_for(slot["order_letter"], slot["rotation"]))
    assert set(after_dropout.values()) == {1, 2}


def test_primary_gain_option_swaps_primary_and_secondary(tmp_path):
    """Decision R18: --primary-gain post1 makes post-test 1 minus pre-test the central contrast."""
    import subprocess, sys, json as _json
    from pathlib import Path as _Path
    root = _Path(__file__).resolve().parent.parent
    data = tmp_path / "sim"
    subprocess.run([sys.executable, str(root / "analysis/simulate.py"), "--n", "12", "--seed", "5", "--out", str(data)],
                   check=True, capture_output=True)
    tests = {}
    for choice in ("mean_post", "post1"):
        out = tmp_path / choice
        subprocess.run([sys.executable, str(root / "analysis/analyze.py"), "--cohort", "synthetic", "--data", str(data),
                        "--out", str(out), "--primary-gain", choice], check=True, capture_output=True)
        assert _json.loads((out / "run.json").read_text())["primary_learning_gain"] == choice
        rows = list(csv.DictReader(open(out / "tests.csv", encoding="utf-8")))
        tests[choice] = {(r["analysis"], r["comparison"]): r for r in rows}
    central = ("RQ1 learning gain", "system minus learner")
    assert tests["mean_post"][("RQ1 secondary matched post1", "system minus learner")]["p"] == tests["post1"][central]["p"]
    assert tests["post1"][("RQ1 secondary mean of both post-tests", "system minus learner")]["p"] == tests["mean_post"][central]["p"]


def test_mcq_paired_effects_sign_and_holm():
    blocks = []
    gains = [0, 12.5, 25, -12.5, 50]
    for index, total in enumerate([8, 13, 17, 25, 33]):
        for version in ("system", "learner"):
            system = version == "system"
            blocks.append(dict(session_key=index, version=version,
                               learning_gain=gains[index] if system else 0,
                               perceived_control=(total + system) / 7,
                               gap=(index + 2 if system else 0) if index else np.nan,
                               time_gain_s=(index + .001 if system else index)))
    primary, time, gap, choice, sign = analyze.mcq_tests(blocks)
    expected = stats.ttest_1samp(gains, 0)
    assert primary["mean_difference"] == np.mean(gains)
    assert primary["paired_sd"] == pytest.approx(np.std(gains, ddof=1))
    assert primary["p"] == pytest.approx(expected.pvalue)
    assert (primary["ci_low"], primary["ci_high"]) == pytest.approx(expected.confidence_interval())
    assert (sign["n"], sign["positive"], sign["negative"], sign["ties"]) == (4, 3, 1, 1)
    assert sign["p"] == pytest.approx(.625)
    assert gap["n"] == 4
    assert gap["p_holm"] == pytest.approx(min(1, 3 * gap["p"]))
    for constant in (choice, time):
        assert constant["paired_sd"] == 0 and np.isnan(constant["statistic"])
    assert choice["mean_difference"] == pytest.approx(1 / 7)
    assert time["mean_difference"] == pytest.approx(.001)
