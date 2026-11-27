"""Visual tests: FreeType rasters of the built fonts.

1. Hinting sanity: hinted glyphs at text sizes must look like the unhinted
   glyphs (no lost or exploded glyphs). FreeType runs the FontLab bytecode.
2. Compiler parity in pixels: the FontLab VF and the fontc reference must
   render the same unhinted text.
3. Regression snapshots: proofs must match the approved baseline images in
   tests/visual/baseline. Set LATOVAR_UPDATE_BASELINE=1 to approve new ones.
"""

import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageChops

import known_issues
from proof import SAMPLES, Renderer, paste, samples, waterfall

pytestmark = [pytest.mark.font, pytest.mark.visual]

BASELINE = Path(__file__).parent / "visual" / "baseline"
DIFF_DIR = Path(__file__).parent / "visual" / "diff"
PPEMS = (9, 11, 13, 16, 20)
TEXT_WEIGHTS = (400, 500, 700, 900)  # full hinting check
LIGHT_WEIGHTS = (100, 200, 300)  # see known_issues.HINTING
VISIBLE = 255 * 1.5  # an unhinted glyph with more ink than 1.5 full pixels must stay visible
LOST_SHARE = 0.03  # share of unhinted ink with no hinted ink near it
SNAPSHOT_TOLERANCE = 0.001  # share of pixels that may change
# Thresholds of the hinting check (8-bit coverage values):
FAINT, DARK, SOLID = 8, 160, 128  # "any ink", "dark unhinted ink", "solid hinted pixel"


def dilate(mask, radius=1):
    out = mask.copy()
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            out |= np.roll(np.roll(mask, dy, 0), dx, 1)
    return out


def on_canvas(renderer, gid):
    """Glyph bitmap on a fixed canvas, so hinted and unhinted pixels line up."""
    pixels, left, top = renderer.glyph(gid)
    size = renderer.ppem * 8
    canvas = np.zeros((size, size), dtype=np.uint8)
    paste(canvas, pixels, size // 2 + left, size // 2 - top)
    return canvas


def lost_share(hinted, plain) -> float:
    """Share of the unhinted ink that has no hinted ink within one pixel."""
    total = float(plain.sum())
    return float((plain * ~dilate(hinted > FAINT)).sum()) / total if total else 0.0


def hinting_problem(hinted, plain, thin=False):
    """Return a problem text, or None when the hinted bitmap stays on the outline.

    Hinting may move ink by about one pixel and may darken faint hairlines.
    It must not put solid ink far from the outline, lose parts, or remove a
    visible glyph. For light weights, the lost-ink rules are off (known issue).
    """
    if thin and hinted.sum() == 0 and plain.sum() > VISIBLE:
        return "glyph vanished"
    spurious = int(((hinted > SOLID) & ~dilate(plain > FAINT)).sum())
    if spurious > 1:
        return f"spurious={spurious} px"
    if thin:
        return None
    lost = int(((plain > DARK) & ~dilate(hinted > FAINT * 6)).sum())
    share = lost_share(hinted, plain)
    if lost > 1 or share > LOST_SHARE:
        return f"lost={lost} px, lost share={share:.0%}"
    return None


def hinting_failures(style, font, wght, ppem, thin=False):
    hinted = Renderer(style.ttf, wght, ppem, hinted=True)
    plain = Renderer(style.ttf, wght, ppem, hinted=False)
    skip = known_issues.glyphs(known_issues.PLACEHOLDER, style.key)
    gids = sorted({font.getGlyphID(n) for n in font.getBestCmap().values() if n not in skip})
    return [
        (font.getGlyphName(g), p)
        for g in gids
        if (p := hinting_problem(on_canvas(hinted, g), on_canvas(plain, g), thin))
    ]


@pytest.mark.parametrize("ppem", PPEMS)
@pytest.mark.parametrize("wght", TEXT_WEIGHTS)
def test_hinting_keeps_glyph_shapes(style, font, wght, ppem):
    bad = hinting_failures(style, font, wght, ppem)
    assert not bad, f"{len(bad)} glyphs: {bad[:10]}"


@pytest.mark.parametrize("ppem", PPEMS)
@pytest.mark.parametrize("wght", LIGHT_WEIGHTS)
def test_light_hinting_puts_no_ink_off_the_outline(style, font, wght, ppem):
    bad = hinting_failures(style, font, wght, ppem, thin=True)
    assert not bad, f"{len(bad)} glyphs: {bad[:10]}"


def test_hinting_is_active(style, font):
    """FreeType must run the bytecode: most hinted bitmaps differ from unhinted ones."""
    hinted, plain = Renderer(style.ttf, 400, 13, True), Renderer(style.ttf, 400, 13, False)
    gids = sorted({font.getGlyphID(n) for n in font.getBestCmap().values()})
    changed = sum(1 for g in gids if (on_canvas(hinted, g) != on_canvas(plain, g)).any())
    assert changed > 0.8 * len(gids)


def test_hinting_check_finds_a_wrong_glyph(style, font):
    """Negative control: glyph A compared with glyph O must fail the check."""
    renderer = Renderer(style.ttf, 400, 13, True)
    a, o = (on_canvas(renderer, font.getGlyphID(n)) for n in ("A", "O"))
    assert hinting_problem(a, o)
    assert lost_share(np.zeros_like(o), o) == 1.0


def pixel_change(a: Image.Image, b: Image.Image) -> float:
    if a.size != b.size:
        return 1.0
    diff = np.asarray(ImageChops.difference(a, b))
    return float((diff > 32).mean())


def render_limit(style) -> float:
    """The full version has new F2Dot14 avar values and deltas (instancer rounding)."""
    return 0.0005 if style.lite else 0.01  # advance shifts of 1-2 units add up on a line


@pytest.mark.parametrize("wght", (100, 400, 700, 900, 450))
def test_render_matches_reference(style, reference, wght):
    for text in SAMPLES:
        ours = Renderer(style.ttf, wght, 32).line(text, width=1200)
        theirs = Renderer(style.reference, wght, 32).line(text, width=1200)
        assert pixel_change(ours, theirs) < render_limit(style), text


SNAPSHOTS = {
    "waterfall": lambda path: waterfall(path),
    "waterfall-hinted-12px": lambda path: waterfall(path, ppem=12, hinted=True),
    "samples-400": lambda path: samples(path, 400),
}


@pytest.mark.parametrize("kind", SNAPSHOTS)
def test_snapshot_matches_baseline(style, kind):
    image = SNAPSHOTS[kind](style.ttf)
    target = BASELINE / f"{style.id}-{kind}.png"
    if os.environ.get("LATOVAR_UPDATE_BASELINE") or not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        image.save(target, optimize=True)
        pytest.skip(f"baseline written: {target.name} (review it, then commit it)")
    change = pixel_change(image, Image.open(target).convert("L"))
    if change > SNAPSHOT_TOLERANCE:
        DIFF_DIR.mkdir(parents=True, exist_ok=True)
        ImageChops.difference(image, Image.open(target).convert("L")).save(DIFF_DIR / target.name)
    assert change <= SNAPSHOT_TOLERANCE, f"{change:.4%} of pixels changed, see {DIFF_DIR}"
