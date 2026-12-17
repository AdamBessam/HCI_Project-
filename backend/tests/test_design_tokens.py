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
    # interactive-mcq-v2 and visual-mcq-v3: tutor colour and topic accents (labels, kickers, link marks)
    *[(colour, background) for colour in ["tutor", "compression", "transmissions", "teal", "amber", "violet", "rose"]
      for background in ["bg", "surface", "surface-muted", f"{colour}-soft"]],
    *[("text", f"{colour}-soft") for colour in ["tutor", "compression", "transmissions", "teal", "amber", "violet", "rose"]],
    ("text-muted", "tutor-soft"),
    # the numbered dot of the current lesson step and the chosen estimate tile: dark text on the colour
    *[("on-accent", colour) for colour in ["compression", "transmissions", "tutor", "teal", "amber", "violet", "rose"]],
    # syntax colours: code blocks, hint code, chat code (on the surface colour) and inline code
    *[(f"syntax-{kind}", background)
      for kind in ["keyword", "function", "definition", "builtin", "string", "number", "comment"]
      for background in ["code-bg", "surface", "surface-muted", "accent-soft"]],
]


def colours() -> dict[str, str]:
    """--color-NAME: #rrggbb -> {NAME: "#rrggbb"}"""
    return dict(re.findall(r"--color-([a-z-]+):\s*(#[0-9a-fA-F]{6})\b", TOKENS.read_text(encoding="utf-8")))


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


def test_participant_layout_uses_shared_palette_and_focus_ring():
    layout = TOKENS.with_name("participant.css").read_text(encoding="utf-8")
    assert re.search(r"--(?:color-[\w-]+|font-[\w-]+|radius-[\w-]+|focus-ring)\s*:", layout) is None
    palette = colours()
    for background in ("bg", "surface", "blank", "code-bg"):
        assert contrast(palette["accent"], palette[background]) >= 3


def _rgb(hex_colour: str) -> tuple[float, float, float]:
    return tuple(int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))


def _blend(fg: tuple[float, float, float], alpha: float, bg: tuple[float, float, float]) -> str:
    mixed = [round(alpha * f + (1 - alpha) * b) for f, b in zip(fg, bg)]
    return f"#{mixed[0]:02x}{mixed[1]:02x}{mixed[2]:02x}"


def test_terrain_contour_contrast_over_muted_relief_and_paper():
    """Independently check D's terrain contour contrast guarantees: >= 3.1:1 thin, >= 4.2:1 index over tinted relief."""
    text = TOKENS.read_text(encoding="utf-8")
    reliefs = dict(re.findall(r"--relief-([0-8]):\s*(#[0-9a-fA-F]{6})\b", text))
    assert len(reliefs) == 9
    paper = re.search(r"--map-paper:\s*(#[0-9a-fA-F]{6})\b", text).group(1)
    paper_rgb = _rgb(paper)

    def rgba_token(name: str) -> tuple[tuple[float, float, float], float]:
        match = re.search(rf"--{name}:\s*rgba\(\s*(\d+),\s*(\d+),\s*(\d+),\s*([0-9.]+)\s*\)", text)
        assert match, f"missing --{name}"
        return (float(match.group(1)), float(match.group(2)), float(match.group(3))), float(match.group(4))

    thin_rgb, thin_a = rgba_token("map-contour-tinted")
    idx_rgb, idx_a = rgba_token("map-contour-index-tinted")
    plain_rgb, plain_a = rgba_token("map-contour")
    plain_idx_rgb, plain_idx_a = rgba_token("map-contour-index")

    # Plain contour lines on --map-paper (situation mode: no relief tint)
    assert contrast(_blend(plain_rgb, plain_a, paper_rgb), paper) >= 3.0
    assert contrast(_blend(plain_idx_rgb, plain_idx_a, paper_rgb), paper) >= 6.0

    # Tinted contour lines over all 9 muted relief stops (explain mode, worst-case sunlit hillshade = 1.0)
    min_thin = min_idx = 99.0
    for stop, colour in reliefs.items():
        muted_rgb = tuple(0.45 * c + 0.55 * p for c, p in zip(_rgb(colour), paper_rgb))
        muted_hex = f"#{round(muted_rgb[0]):02x}{round(muted_rgb[1]):02x}{round(muted_rgb[2]):02x}"
        thin_ratio = contrast(_blend(thin_rgb, thin_a, muted_rgb), muted_hex)
        idx_ratio = contrast(_blend(idx_rgb, idx_a, muted_rgb), muted_hex)
        min_thin = min(min_thin, thin_ratio)
        min_idx = min(min_idx, idx_ratio)
    assert min_thin >= 3.1, f"thin tinted contour minimum contrast {min_thin:.2f}:1 (< 3.1:1)"
    assert min_idx >= 4.2, f"index tinted contour minimum contrast {min_idx:.2f}:1 (< 4.2:1)"
