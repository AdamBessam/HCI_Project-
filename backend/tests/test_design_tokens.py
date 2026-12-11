"""The design tokens (frontend/src/tokens.css, SPEC §3.2): every text colour has a contrast of at least 4.5:1
(WCAG AA) on the backgrounds it is used on. If this test fails after you changed a colour, darken the text colour
(or lighten the background) until it passes."""

import re

import pytest

from backend.config import ROOT

TOKENS = ROOT / "frontend" / "src" / "tokens.css"
AA = 4.5

# (text colour, background colour): every pair used in styles.css
PAIRS = [
    *[("text", background) for background in [
        "bg", "surface", "surface-muted", "accent-soft", "warning-soft", "danger-soft", "blank", "code-bg",
        "disabled-bg",
    ]],
    *[("text-muted", background) for background in [
        "bg", "surface", "surface-muted", "code-bg", "accent-soft", "blank",  # blank: the "…" placeholder
    ]],
    ("on-accent", "accent"), ("on-accent", "accent-hover"),
    ("accent", "surface"), ("accent", "bg"), ("accent", "accent-soft"),
    ("warning", "surface"), ("warning", "warning-soft"),
    ("danger", "surface"), ("danger", "danger-soft"),
    ("disabled-text", "disabled-bg"),
    # syntax colours: code blocks, hint code, chat code (on the surface colour) and inline code
    *[(f"syntax-{kind}", background)
      for kind in ["keyword", "function", "definition", "builtin", "string", "number", "comment"]
      for background in ["code-bg", "surface", "surface-muted", "accent-soft"]],
]


def colours(path=TOKENS) -> dict[str, str]:
    """--color-NAME: #rrggbb -> {NAME: "#rrggbb"}"""
    return dict(re.findall(r"--color-([a-z-]+):\s*(#[0-9a-fA-F]{6})\b", path.read_text(encoding="utf-8")))


def luminance(hex_colour: str) -> float:
    """Relative luminance (WCAG 2.x)."""
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a: str, b: str) -> float:
    high, low = sorted([luminance(a), luminance(b)], reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_contrast_formula():
    assert contrast("#000000", "#ffffff") == pytest.approx(21)
    assert contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


@pytest.mark.parametrize(("text", "background"), PAIRS)
def test_text_colours_meet_wcag_aa(text, background):
    palette = colours()
    ratio = contrast(palette[text], palette[background])
    assert ratio >= AA, f"--color-{text} on --color-{background}: {ratio:.2f}:1 (needs {AA}:1)"

def test_participant_palette_preserves_text_and_input_contrast():
    palette = colours() | colours(TOKENS.with_name("participant.css"))
    for text, background in PAIRS:
        ratio = contrast(palette[text], palette[background])
        assert ratio >= AA, f"participant {text} on {background}: {ratio:.2f}:1"
    for edge, background in (("blank-border", "blank"), ("border-strong", "surface"), ("accent", "bg")):
        assert contrast(palette[edge], palette[background]) >= 3
