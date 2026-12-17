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


V1_DOMAINS = ("genetics", "transmissions")
INTERACTIVE_DOMAINS = ("compression", "transmissions")  # interactive-mcq-v2
VISUAL_DOMAINS = ("image-processing", "topography")  # visual-mcq-v3
DOMAINS = V1_DOMAINS  # dual-domain-mcq-v1 (kept under its original name)
ALL_MCQ_DOMAINS = frozenset(V1_DOMAINS + INTERACTIVE_DOMAINS + VISUAL_DOMAINS)
MCQ_ORDERS = ("A", "B", "C", "D")
FORM_ROTATIONS = tuple(range(4))


def study_domains(interactive=None, *, protocol=None):
    """The two domains of a multiple-choice protocol. None follows the running protocol."""
    from backend import config

    if protocol is not None:
        if protocol == config.VISUAL_PROTOCOL:
            return VISUAL_DOMAINS
        if protocol == config.INTERACTIVE_PROTOCOL:
            return INTERACTIVE_DOMAINS
        return V1_DOMAINS
    if interactive is None:
        if config.PROTOCOL_VERSION == config.VISUAL_PROTOCOL:
            return VISUAL_DOMAINS
        interactive = config.INTERACTIVE
    return INTERACTIVE_DOMAINS if interactive else V1_DOMAINS


def mcq_blocks(order_letter: str, rotation: int, *, interactive=None, protocol=None):
    """(tutor, domain, pre form, post form) for each block.

    Orders A and B start with the first domain, A and C with the system tutor. Rotation bit 0 sets the first
    domain's form direction and bit 1 the second's.
    """
    if order_letter not in MCQ_ORDERS or rotation not in FORM_ROTATIONS:
        raise ValueError("The multiple-choice study uses orders A–D and form rotations 0–3.")
    domain_ids = study_domains(interactive, protocol=protocol)
    order = MCQ_ORDERS.index(order_letter)
    tutors = ("learner", "system") if order & 1 else ("system", "learner")
    domains = domain_ids[::-1] if order & 2 else domain_ids
    forms = {domain: ("Y", "X") if rotation & (1 << index) else ("X", "Y")
             for index, domain in enumerate(domain_ids)}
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


def assign_mcq(number, *, interactive=None):
    if number < 1:
        raise ValueError("Participant number must be positive.")
    order = MCQ_ORDERS[(number - 1) % len(MCQ_ORDERS)]
    rotation = ((number - 1) // len(MCQ_ORDERS)) % len(FORM_ROTATIONS)
    return order, rotation, mcq_blocks(order, rotation, interactive=interactive)
