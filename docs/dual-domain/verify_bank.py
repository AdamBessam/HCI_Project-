"""Check the draft keys against enumerated crosses and exact gear-train arithmetic."""

import json
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
LETTERS = "ABCD"
PAGE_ORDER = (1, 3, 6, 8, 2, 4, 5, 7)


def load(domain, prefix):
    path = ROOT / "content" / "dual-domain" / f"{domain}.json"
    bank = json.loads(path.read_text())
    assert (bank["schemaVersion"], bank["id"]) == (1, domain)
    assert len(bank["reference"]["sections"]) == 4
    assert set(bank["forms"]) == {"X", "Y"}
    for form, items in bank["forms"].items():
        assert [q["id"] for q in items] == [f"{prefix}{form}{n:02}" for n in PAGE_ORDER]
        assert Counter(q["correctOptionId"] for q in items) == Counter(LETTERS * 2)
    for position in range(8):
        x, y = (bank["forms"][form][position] for form in ("X", "Y"))
        assert x["correctOptionId"] != y["correctOptionId"]
    assert [exercise["id"] for exercise in bank["training"]] == [f"{prefix}T1", f"{prefix}T2"]
    for exercise in bank["training"]:
        assert [hint["level"] for hint in exercise["hints"]] == [1, 2, 3, 4]
        assert all(hint["text"].strip() for hint in exercise["hints"])
        assert [q["id"] for q in exercise["questions"]] == [
            exercise["id"] + "-1", exercise["id"] + "-2"
        ]
    items = bank["forms"]["X"] + bank["forms"]["Y"]
    practice = [q for exercise in bank["training"] for q in exercise["questions"]]
    for q in items + practice:
        assert "".join(option["id"] for option in q["options"]) == LETTERS
        assert len({option["text"] for option in q["options"]}) == 4
    assert {key_text(q) for q in items}.isdisjoint(key_text(q) for q in practice)
    return {q["id"]: q for q in items + practice}


def options(q):
    return [option["text"] for option in q["options"]]


def key_text(q):
    return options(q)[LETTERS.index(q["correctOptionId"])]


def check(q, evaluations):
    assert len(evaluations) == 4
    valid = [letter for letter, is_true in zip(LETTERS, evaluations) if is_true]
    assert valid == [q["correctOptionId"]], (q["id"], valid, q["correctOptionId"])


def check_number(q, expected):
    check(q, [Fraction(value) == expected for value in options(q)])


def pairs(genotype):
    return [genotype[n:n + 2] for n in range(0, len(genotype), 2)]


def offspring(first, second):
    # Repeated gametes are separate equally likely draws.
    return [
        "".join("".join(sorted(pair)) for pair in zip(left, right))
        for left, right in product(product(*pairs(first)), product(*pairs(second)))
    ]


def probability(first, second, target, given=lambda _: True):
    eligible = [child for child in offspring(first, second) if given(child)]
    return Fraction(sum(target(child) for child in eligible), len(eligible))


def genotype(expected):
    return lambda child: child == expected


def visible_traits(child):
    return "".join(pair[0] for pair in pairs(child))


def phenotype(expected):
    return lambda child: visible_traits(child) == expected


def verify_genetics():
    items = load("genetics", "G")
    fraction_cases = {
        "GX01": ("Rr", "rr", genotype("rr")),
        "GY01": ("Vv", "VV", genotype("VV")),
        "GX03": ("AaBb", "aaBb", genotype("aaBB")),
        "GY03": ("CcDd", "Ccdd", genotype("CCdd")),
        "GX04": ("PpRr", "Pprr", phenotype("Pr")),
        "GY04": ("FfGg", "ffGg", phenotype("fG")),
        "GX05": ("YyGg", "Yygg", lambda child: sum(map(str.islower, visible_traits(child))) == 1),
        "GY05": ("PpRr", "ppRr", lambda child: sum(map(str.islower, visible_traits(child))) == 1),
        "GX06": ("Tt", "Tt", genotype("Tt"), phenotype("T")),
        "GY06": ("Dd", "Dd", genotype("DD"), phenotype("D")),
        "GX07": ("LlMm", "LlMm", genotype("LlMm"), phenotype("LM")),
        "GY07": ("CcDd", "CcDd", genotype("CCDd"), phenotype("CD")),
        "GT1-1": ("JjKk", "JjKk", genotype("JJkk")),
        "GT1-2": ("JjKk", "JjKk", phenotype("JK")),
        "GT2-1": ("NnQq", "NnQq", lambda child: not phenotype("NQ")(child)),
        "GT2-2": ("NnQq", "NnQq", phenotype("nq"), lambda child: not phenotype("NQ")(child)),
    }
    for key, case in fraction_cases.items():
        check_number(items[key], probability(*case))
    for key, dominant in (("GX02", "S"), ("GY02", "H")):
        evaluations = []
        for candidate in options(items[key]):
            first, second = candidate.split(" and ")
            evaluations.append(
                phenotype(dominant)(first)
                and phenotype(dominant)(second)
                and probability(first, second, phenotype(dominant.lower())) > 0
            )
        check(items[key], evaluations)
    inverse_cases = {
        "GX08": ("AaBb", 0, "a", "ab", Fraction(1, 2)),
        "GY08": ("CcDd", 1, "d", "cd", Fraction(1, 4)),
    }
    for key, (known, locus, recessive, both, marginal) in inverse_cases.items():
        check(items[key], [
            probability(known, other, lambda child: visible_traits(child)[locus] == recessive) == marginal
            and probability(known, other, phenotype(both)) == Fraction(1, 8)
            for other in options(items[key])
        ])
    assert len(fraction_cases) + 2 + len(inverse_cases) == len(items)
    assert probability("EeFf", "EeFF", genotype("eeFF")) == Fraction(1, 8)
    assert probability("EeFf", "EeFF", phenotype("EF")) == Fraction(3, 4)

    def e_or_f(child):
        return not phenotype("EF")(child)

    assert probability("EeFf", "eeFf", e_or_f) == Fraction(5, 8)
    assert probability("EeFf", "eeFf", phenotype("ef")) == Fraction(1, 8)
    assert probability("EeFf", "eeFf", phenotype("ef"), e_or_f) == Fraction(1, 5)
    return len(items)


def output(input_motion, *meshes):
    # CW is positive. Each mesh transfers the same number of teeth in opposite directions.
    motion = Fraction(input_motion)
    for driver, driven in meshes:
        teeth_passed = motion * driver
        motion = -teeth_passed / driven
    return motion


def signed_option(text):
    magnitude, _, direction = text.split()
    assert direction in {"CW", "CCW"}
    return Fraction(magnitude) * (1 if direction == "CW" else -1)


def verify_transmissions():
    items = load("transmissions", "M")
    motion_cases = {
        "MX01": (150, (18, 30)),
        "MY01": (-120, (16, 24)),
        "MX02": (-120, (12, 36), (36, 24)),
        "MY02": (90, (20, 10), (10, 30)),
        "MX03": (10, (16, 40), (30, 20)),
        "MY03": (-20, (18, 24), (12, 36)),
        "MX05": (96, (16, 32), (32, 24), (18, 36)),
        "MY05": (-90, (15, 30), (30, 25), (14, 21)),
        "MT1-1": (140, (24, 32)),
        "MT1-2": (140, (24, 32), (28, 20)),
    }
    for key, case in motion_cases.items():
        expected = output(*case)
        check(items[key], [signed_option(text) == expected for text in options(items[key])])

    comparisons = {
        "They have the same speed.": Fraction(1),
        "The compound output is twice as fast.": Fraction(2),
        "The compound output is four times as fast.": Fraction(4),
        "The idler output is twice as fast.": Fraction(1, 2),
        "The idler output is four times as fast.": Fraction(1, 4),
    }
    comparison_cases = {"MX04": (18, 24, 48, 36), "MY04": (20, 30, 15, 40)}
    for key, (a, b, c, d) in comparison_cases.items():
        ratio = output(1, (a, b), (c, d)) / output(1, (a, b), (b, d))
        check(items[key], [comparisons[text] == ratio for text in options(items[key])])

    driven_cases = {"MX06": (150, 24, 100), "MY06": (80, 30, 120)}
    for key, (speed, a, target) in driven_cases.items():
        check(items[key], [abs(output(speed, (a, int(text)))) == target for text in options(items[key])])

    driver_cases = {
        "MX07": (120, 18, 36, 30, 48),
        "MY07": (90, 24, 36, 42, 30),
        "MT2-2": (-144, 18, 36, 40, 54),
    }
    for key, (speed, a, b, d, target) in driver_cases.items():
        check(items[key], [
            abs(output(speed, (a, b), (int(text), d))) == target for text in options(items[key])
        ])

    # One row per printed option, preserving option order.
    layouts = {
        "MX08": (120, -60, [[(20, 30)], [(20, 40)], [(20, 36), (36, 40)], [(20, 40), (18, 30)]]),
        "MY08": (-150, 100, [[(18, 20), (20, 27)], [(18, 27), (16, 32)], [(18, 30)], [(18, 27)]]),
    }
    for key, (speed, target, candidates) in layouts.items():
        check(items[key], [output(speed, *meshes) == target for meshes in candidates])

    direct = output(-144, (18, 36), (30, 40))
    idler = output(-144, (18, 36), (30, 24), (24, 40))
    assert (direct, idler) == (-54, 54)
    directions = {
        "Both layouts": direct > 0 and idler > 0,
        "Direct mesh only": direct > 0 and idler < 0,
        "One idler only": direct < 0 and idler > 0,
        "Neither layout": direct < 0 and idler < 0,
    }
    check(items["MT2-1"], [directions[text] for text in options(items["MT2-1"])])
    assert len(motion_cases) + len(comparison_cases) + len(driven_cases) + len(driver_cases) + len(layouts) + 1 == len(items)
    assert output(84, (12, 16)) == -63
    assert output(112, (15, 30)) == -56
    assert output(112, (15, 30), (18, 24)) == 42
    assert output(120, (16, 24)) == -80
    assert output(120, (16, 24), (18, 24), (24, 30)) == -48
    return len(items)


def verify_questionnaire():
    items = json.loads((ROOT / "content" / "texts.json").read_text())["questionnaire"]["items"]
    assert [item["id"] for item in items] == [f"imi_pc_{n}" for n in range(1, 8)]
    assert [item["reversed"] for item in items] == [False, True, True, True, True, False, True]
    raw = [6, 2, 2, 3, 1, 5, 2]
    scored = [8 - value if item["reversed"] else value for item, value in zip(items, raw)]
    assert sum(scored) == 41


if __name__ == "__main__":
    print(f"Genetics: {verify_genetics()} items have exactly one correct option.")
    print(f"Transmissions: {verify_transmissions()} items have exactly one correct option.")
    verify_questionnaire()
    print("IMI: seven item IDs, reversal flags and scoring example checked.")
