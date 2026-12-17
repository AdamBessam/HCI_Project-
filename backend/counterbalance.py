"""Counterbalancing: which tutor version and which subtopic each block gets (SPEC §5)."""

import random
from itertools import product

VERSIONS = ["answer_first", "system", "learner"]
SUBTOPICS = ["loops", "lists", "strings"]  # beginner topics since 16 Dec 2026
LEGACY_SUBTOPICS = ["two_pointers", "sliding_window", "prefix_sums"]  # earlier builds

# Version order for blocks 1, 2, 3.
ORDERS = {
    "A": ["answer_first", "system", "learner"],
    "B": ["answer_first", "learner", "system"],
    "C": ["system", "answer_first", "learner"],
    "D": ["system", "learner", "answer_first"],
    "E": ["learner", "answer_first", "system"],
    "F": ["learner", "system", "answer_first"],
}


def rotated_subtopics(rotation: int, subtopics=SUBTOPICS) -> list[str]:
    """Base subtopic order shifted left by `rotation`.

    rotation 1 -> [lists, strings, loops]
    """
    return subtopics[rotation:] + subtopics[:rotation]


def blocks_for(order_letter: str, rotation: int, subtopics=SUBTOPICS) -> list[tuple[str, str]]:
    """(version, subtopic) for blocks 1, 2, 3.

    Also used when the experimenter overrides the order/rotation on the admin page.
    """
    if order_letter not in ORDERS:
        raise ValueError(f"order_letter must be one of A-F, got {order_letter!r}")
    if rotation not in (0, 1, 2):
        raise ValueError(f"rotation must be 0, 1 or 2, got {rotation!r}")
    return list(zip(ORDERS[order_letter], rotated_subtopics(rotation, subtopics)))


def assign(n: int, subtopics=SUBTOPICS) -> tuple[str, int, list[tuple[str, str]]]:
    """Default assignment for participant number n (1-based).

    Returns (order_letter, rotation, [(version, subtopic) for blocks 1, 2, 3]).
    """
    if n < 1:
        raise ValueError(f"participant number must be >= 1, got {n}")
    order_letter = "ABCDEF"[(n - 1) % 6]
    rotation = ((n - 1) // 6) % 3
    return order_letter, rotation, blocks_for(order_letter, rotation, subtopics)


DOMAINS = ("genetics", "transmissions")
MCQ_ORDERS = ("A", "B", "C", "D")
FORM_ROTATIONS = tuple(range(4))


def mcq_blocks(order_letter: str, rotation: int):
    """(tutor, domain, pre form, post form) for each block."""
    if order_letter not in MCQ_ORDERS or rotation not in FORM_ROTATIONS:
        raise ValueError("The multiple-choice study uses orders A–D and form rotations 0–3.")
    order = MCQ_ORDERS.index(order_letter)
    tutors = ("learner", "system") if order & 1 else ("system", "learner")
    domains = DOMAINS[::-1] if order & 2 else DOMAINS
    forms = {domain: ("Y", "X") if rotation & (1 << index) else ("X", "Y")
             for index, domain in enumerate(DOMAINS)}
    return [(tutor, domain, *forms[domain]) for tutor, domain in zip(tutors, domains)]


def shuffled_cells(seed, cycles):
    rng = random.Random(seed)
    for _ in range(cycles):
        cells = list(product(MCQ_ORDERS, FORM_ROTATIONS))
        rng.shuffle(cells)
        yield from cells


def study_cell(seed, slot):
    from itertools import islice

    if slot < 1:
        raise ValueError("Study slot must be positive.")
    return next(islice(shuffled_cells(seed, (slot + 15) // 16), slot - 1, None))


def assign_mcq(number):
    if number < 1:
        raise ValueError("Participant number must be positive.")
    order = MCQ_ORDERS[(number - 1) % len(MCQ_ORDERS)]
    rotation = ((number - 1) // len(MCQ_ORDERS)) % len(FORM_ROTATIONS)
    return order, rotation, mcq_blocks(order, rotation)
