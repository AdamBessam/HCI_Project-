"""Desk checks for the two review samples. Run with python3 verify.py."""

import json
import xml.etree.ElementTree as ET
from fractions import Fraction
from itertools import groupby
from pathlib import Path


def entries(lines):
    return sum(len(list(groupby(line))) for line in lines)


def message(row):
    return " · ".join(f"{len(list(group))} {['white', 'black'][int(c)]}"
                      for c, group in groupby(row))


def decode(scene):
    if scene["kind"] == "pixels":
        return scene["rows"]
    return ["".join(str(int(c == "black")) * n for n, c in line)
            for line in scene["lines"]]


def pixel_answer(item, scene):
    rows = decode(scene)
    row = rows[0]
    if item == "PT1" or item == "PT2":
        fixed = row[:2] + "0" + row[3:]
        return message(fixed) if item == "PT1" else str(entries([fixed, rows[1]]))
    if item.endswith("01"):
        return message(row)
    if item.endswith("02"):
        column, = [i for i, cells in enumerate(zip(*rows), 1) if all(c == "1" for c in cells)]
        return str(column)
    if item.endswith("03"):
        changed = row[:3] + str(1 - int(row[3])) + row[4:]
        return str(entries([changed]))
    return f"{entries(rows)} across, {entries(zip(*rows))} down"


def trace(scene):
    teeth = scene["teeth"]
    turns = [scene.get("turns", 1) * (1 if scene["direction"] == "clockwise" else -1)]
    for left, right, link in zip(teeth[:-1], teeth[1:], scene["links"], strict=True):
        assert link in ("touch", "axle")
        turns.append(turns[-1] if link == "axle" else -turns[-1] * Fraction(left, right))
    return turns


def direction(n):
    return "clockwise" if n > 0 else "counterclockwise"


def gear_answer(item, scene):
    turns = trace(scene)
    if item in ("MT1", "MT2"):
        n = turns[2 if item == "MT1" else 3]
        return f"{abs(n)} turns {direction(n)}"
    if item.endswith("01"):
        return f"{direction(turns[1]).capitalize()} then {direction(turns[2])}"
    if item.endswith("02"):
        return str(abs(turns[1]))
    if item.endswith("03"):
        errors = (turns[2] < 0, abs(turns[2]) != abs(turns[0]))
        return {
            (False, False): "Nothing", (True, True): "Both",
            (True, False): "Direction only", (False, True): "Speed only",
        }[errors]
    return str(abs(turns[1]) * scene["teeth"][1] / 2)


def fingerprints(scene):
    if scene["kind"] == "gears":
        # Ignore input direction and turn count when screening for repeated layouts.
        for order in (1, -1):
            yield tuple(scene["teeth"][::order]), tuple(scene["links"][::order])
        return
    rows = tuple(decode(scene))
    for _ in range(4):
        for grid in (rows, rows[::-1]):
            yield grid
            yield tuple(row.translate(str.maketrans("01", "10")) for row in grid)
        rows = tuple("".join(col) for col in zip(*rows[::-1]))


def check_figure(scene):
    name = "wheels-" + "-".join(map(str, scene["teeth"])) + ".svg"
    root = ET.parse(Path(__file__).parent / "figures" / name)
    circles = root.findall(".//{*}circle")
    labels = [node.text for node in root.findall(".//{*}text")]
    heading = "Wheel 1 turns " + scene["direction"]
    if "turns" in scene:
        n = scene["turns"]
        heading += f" ({n} turn)" if n == 1 else f" ({n} turns)"
    expected = [heading]
    for i, (circle, teeth) in enumerate(zip(circles, scene["teeth"], strict=True)):
        assert int(circle.get("r")) == 2 * teeth
        if i:
            gap = int(circle.get("cx")) - int(circles[i - 1].get("cx")) - 2 * (teeth + scene["teeth"][i - 1])
            rod = scene["links"][i - 1] == "axle"
            assert gap == (140 if rod else 0), (name, gap)
            if rod:
                expected.append("Same rod")
        expected.extend([str(i + 1), f"{teeth} teeth"])
    assert labels == expected, name


def check(bank, solve):
    forms = bank["forms"]
    practice, = bank["training"]
    hints = practice["hints"]
    assert [h["level"] for h in hints] == [1, 2, 3, 4]
    assert len(practice["questions"]) == 2
    assert len(forms["X"]) == len(forms["Y"]) == 4
    if bank["id"] == "transmissions":
        for step in bank["lesson"] + [hints[2], practice] + forms["X"] + forms["Y"]:
            check_figure(step["visual"])
        assert [trace(step["visual"]) for step in bank["lesson"]] == [
            [1, -1], [2, -1], [2, -2, 1], [-1, -1]
        ]
        assert trace(hints[2]["visual"]) == [1, -2, -2, 2]
    else:
        stripes = bank["lesson"][3]["visual"]["rows"]
        assert (entries(stripes), entries(zip(*stripes))) == (6, 3)
        assert message(bank["lesson"][0]["visual"]["rows"][0]) == "3 black · 2 white · 1 black"
        assert entries(["1111", hints[2]["visual"]["rows"][1]]) == 3
    seen = set()
    for step in bank["lesson"] + [hints[2]]:
        seen.update(fingerprints(step["visual"]))
    # Also screen the manipulated lesson and example end states.
    if bank["id"] == "compression":
        seen.update(fingerprints(dict(kind="pixels", rows=["110001"])))
        seen.update(fingerprints(dict(kind="pixels", rows=["1111", "1000"])))
    else:
        seen.update(fingerprints(dict(kind="gears", teeth=[18, 36, 36], links=["touch", "touch"])))
    for scene in [practice["visual"]] + [x["visual"] for f in forms.values() for x in f]:
        if scene["kind"] == "gears":
            assert len(scene["links"]) + 1 == len(scene["teeth"])
            assert set(scene) <= {"kind", "teeth", "links", "direction", "turns"}
        else:
            assert set(scene) in ({"kind", "rows", "scan"}, {"kind", "lines"})
            assert len({len(r) for r in decode(scene)}) == 1
        layouts = set(fingerprints(scene))
        assert not layouts & seen, scene
        seen.update(layouts)
    counts = {}
    for q in forms["X"] + forms["Y"] + practice["questions"]:
        key = q["id"]
        assert key not in counts
        options = q["options"]
        assert [o["id"] for o in options] == list("ABCD")
        assert len({o["text"] for o in options}) == 4
        expected = solve(key, q.get("visual", practice["visual"]))
        assert [o["id"] for o in options if o["text"] == expected] == [q["correctOptionId"]], key
        counts[key] = len(q["prompt"].split()) + sum(len(o["text"].split()) for o in options)
    for x, y in zip(forms["X"], forms["Y"]):
        assert x["id"].replace("X", "Y") == y["id"]
        assert counts[x["id"]] == counts[y["id"]]
    print(bank["id"], "verified", counts)


if __name__ == "__main__":
    for name, solver in (("compression", pixel_answer), ("transmissions", gear_answer)):
        check(json.loads(Path(__file__).with_name(name + ".json").read_text()), solver)
