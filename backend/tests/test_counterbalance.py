from collections import Counter
from itertools import permutations

import pytest

from backend.counterbalance import ORDERS, SUBTOPICS, VERSIONS, assign, blocks_for, rotated_subtopics


def test_first_participant():
    assert assign(1) == (
        "A",
        0,
        [("answer_first", "two_pointers"), ("system", "sliding_window"), ("learner", "prefix_sums")],
    )


def test_order_and_rotation_formulas():
    assert "".join(assign(n)[0] for n in range(1, 13)) == "ABCDEFABCDEF"
    assert [assign(n)[1] for n in (1, 6, 7, 12, 13, 18, 19, 25)] == [0, 0, 1, 1, 2, 2, 0, 1]


def test_rotation_shifts_left():
    assert rotated_subtopics(0) == ["two_pointers", "sliding_window", "prefix_sums"]
    assert rotated_subtopics(1) == ["sliding_window", "prefix_sums", "two_pointers"]
    assert rotated_subtopics(2) == ["prefix_sums", "two_pointers", "sliding_window"]


def test_orders_are_the_six_permutations():
    assert sorted(tuple(order) for order in ORDERS.values()) == sorted(permutations(VERSIONS))


def test_n1_to_6_each_version_twice_in_each_position():
    for position in range(3):
        counts = Counter(assign(n)[2][position][0] for n in range(1, 7))
        assert dict(counts) == {version: 2 for version in VERSIONS}


def test_n1_to_6_each_version_paired_with_each_subtopic_twice():
    pairs = Counter(pair for n in range(1, 7) for pair in assign(n)[2])
    assert dict(pairs) == {(version, subtopic): 2 for version in VERSIONS for subtopic in SUBTOPICS}


def test_n1_to_18_each_subtopic_six_times_in_each_position():
    for position in range(3):
        counts = Counter(assign(n)[2][position][1] for n in range(1, 19))
        assert dict(counts) == {subtopic: 6 for subtopic in SUBTOPICS}


def test_each_participant_gets_every_version_and_subtopic_once():
    for n in range(1, 37):
        blocks = assign(n)[2]
        assert sorted(version for version, _ in blocks) == sorted(VERSIONS)
        assert sorted(subtopic for _, subtopic in blocks) == sorted(SUBTOPICS)


def test_override_uses_the_same_rule():
    order_letter, rotation, blocks = assign(11)
    assert blocks_for(order_letter, rotation) == blocks
    assert blocks_for("D", 2) == [
        ("system", "prefix_sums"),
        ("learner", "two_pointers"),
        ("answer_first", "sliding_window"),
    ]


@pytest.mark.parametrize("n", [0, -1])
def test_invalid_participant_number(n):
    with pytest.raises(ValueError):
        assign(n)


@pytest.mark.parametrize("order_letter, rotation", [("G", 0), ("a", 0), ("A", 3), ("A", -1)])
def test_invalid_override(order_letter, rotation):
    with pytest.raises(ValueError):
        blocks_for(order_letter, rotation)
