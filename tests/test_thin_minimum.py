"""The thinner minimum stroke below weight 300 in the built fonts (hinting.add_thin_minimum)."""

import freetype
import numpy as np
import pytest
from fontTools.ttLib import TTFont
from fontTools.varLib.models import normalizeValue, piecewiseLinearMap, supportScalar

import hinting
from conftest import load, stroke_minimum

pytestmark = pytest.mark.font

TEXT = "Hamburgefonstiv AVATAR Zażółć"
FLAGS = freetype.FT_LOAD_DEFAULT | freetype.FT_LOAD_TARGET_NORMAL | freetype.FT_LOAD_RENDER
# The exact quotient at weight 100 is half a unit below 1 - THIN_LOSS / 64 (hinting.thin_scale).
LIGHTEST = 1 - (hinting.THIN_LOSS + 0.5) / 64


def marker_and_scale(font: TTFont, weight: int) -> tuple[float, int]:
    axis = font["fvar"].axes[0]
    place = normalizeValue(weight, (axis.minValue, axis.defaultValue, axis.maxValue))
    place = piecewiseLinearMap(place, font["avar"].segments["wght"])
    marker, scale = font["cvt "].values[-2:]
    for variation in font["cvar"].variations:
        marker += supportScalar({"wght": place}, variation.axes) * variation.coordinates[-2]
    return marker, scale


def minimum(font: TTFont, weight: int) -> float | None:
    """The minimum thickness in pixels, as function 3 calculates it, or None from the limit."""
    marker, scale = marker_and_scale(font, weight)
    if marker >= 0:
        return None
    return 1 + marker / scale  # DIV[ ] multiplies by 64, and ADD[ ] adds 64


def ink(path, ppem: int, weight: int) -> int:
    face = freetype.Face(str(path))
    face.set_char_size(ppem * 64)
    face.set_var_design_coords((weight,))
    total = 0
    for char in TEXT:
        face.load_char(char, FLAGS)
        total += int(np.array(face.glyph.bitmap.buffer, np.uint32).sum())
    return total


def test_minimum_increases_up_to_one_pixel(style):
    font = load(style.ttf)
    values = [minimum(font, weight) or 0.0 for weight in range(100, hinting.THIN_LIMIT + 1)]
    assert values[0] == pytest.approx(LIGHTEST, abs=0.002)
    assert values[-1] == pytest.approx(1, abs=0.01)
    assert values == sorted(values)


def test_lightest_minimum_is_the_same_at_each_ppem(style):
    """Regression: a scale of marker * 64 / THIN_LOSS gave 57 in place of 56 at 86 ppems."""
    font = load(style.ttf)
    marker, scale = marker_and_scale(font, 100)
    upm = font["head"].unitsPerEm
    minimums = {stroke_minimum(round(marker), scale, ppem, upm) for ppem in range(6, 201)}
    assert minimums == {64 - hinting.THIN_LOSS}


@pytest.mark.parametrize("weight", [300, 340, 400, 700, 900])
def test_no_minimum_from_300(style, weight):
    assert minimum(load(style.ttf), weight) is None


@pytest.mark.parametrize("ppem", [9, 12, 16, 20, 28, 40])
def test_ink_increases_with_weight(style, ppem):
    weights = [*range(100, 300, 25), 299, 300, 325, 350, 400]
    inks = [ink(style.ttf, ppem, weight) for weight in weights]
    assert inks == sorted(inks)
