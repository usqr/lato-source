"""Each known source bug must still be present. If one is fixed, remove it from known_issues.py."""

import pytest
from fontTools.pens.areaPen import AreaPen

import known_issues
from config import STYLES
from conftest import load
from proof import Renderer
from test_font_parity import glyph_data, interpolation_problems
from test_font_shaping import shaper, tabular_widths
from test_font_visual import LOST_SHARE, lost_share, on_canvas

pytestmark = pytest.mark.font
STYLE = {s.key: s for s in STYLES if not s.lite}


@pytest.mark.parametrize(("key", "glyph"), list(known_issues.INTERPOLATION))
def test_interpolation_issue_still_present(key, glyph):
    assert glyph in interpolation_problems(STYLE[key]), "fixed: remove it from known_issues.py"


@pytest.mark.parametrize(("key", "glyph"), list(known_issues.INK_LOSS))
def test_ink_loss_still_present(key, glyph):
    areas = [glyph_data(STYLE[key].ttf, w)[glyph][2] for w in range(100, 901, 50)]
    assert any(b < a * 0.998 for a, b in zip(areas, areas[1:], strict=False)), "fixed: remove it"


@pytest.mark.parametrize(("key", "glyph"), list(known_issues.TABULAR))
def test_tabular_issue_still_present(key, glyph):
    widths = tabular_widths(shaper(STYLE[key], 400))
    assert widths[glyph] != max(set(widths.values()), key=list(widths.values()).count), (
        "fixed: remove it"
    )


@pytest.mark.parametrize(("key", "glyph"), list(known_issues.PLACEHOLDER))
def test_placeholder_issue_still_present(key, glyph):
    font = load(STYLE[key].ttf)
    pen = AreaPen(font.getGlyphSet())
    font.getGlyphSet()[glyph].draw(pen)
    assert abs(pen.value) < 10_000, "fixed: remove it from known_issues.py"


@pytest.mark.parametrize(("key", "scope"), list(known_issues.HINTING))
def test_light_hinting_issue_still_present(key, scope):
    style = STYLE[key]
    font = load(style.ttf)
    gids = [font.getGlyphID(font.getBestCmap()[ord(c)]) for c in "/\\2Σ΄"]
    worst = 0.0
    for wght in (100, 200, 300):
        for ppem in (11, 16, 20):
            hinted = Renderer(style.ttf, wght, ppem, True)
            plain = Renderer(style.ttf, wght, ppem, False)
            for g in gids:
                worst = max(worst, lost_share(on_canvas(hinted, g), on_canvas(plain, g)))
    assert worst > LOST_SHARE, (
        "fixed: remove it from known_issues.py and add the light weights to TEXT_WEIGHTS"
    )
