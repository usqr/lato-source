"""Shared fixtures for the LatoVar tests.

Unit tests run without a build. Tests marked 'font' need the built fonts:
    uv run tools/latovar/pipeline.py all
"""

import json
import math
from functools import cache

import pytest
from fontTools.ttLib import TTFont

from config import STYLES, Style

# Weights between the named instances. Glitches often hide there.
BETWEEN = (150, 350, 450, 650, 850)


def pytest_collection_modifyitems(config, items):
    for item in items:
        style = item.callspec.params.get("style") if hasattr(item, "callspec") else None
        if item.get_closest_marker("font") and style and not style.ttf.exists():
            item.add_marker(pytest.mark.skip(reason=f"{style.ttf.name} not built"))


def scaled_cvt(value: int, ppem: int, upm: int) -> int:
    """The cvt value that RCVT[ ] reads: in 1/64 pixel, rounded half away from zero."""
    exact = abs(value) * ppem * 64 / upm
    return int(math.copysign(math.floor(exact + 0.5), value))


def stroke_minimum(marker: int, scale: int, ppem: int, upm: int) -> int:
    """The SMD[ ] value from the prep: marker * 64 / scale + 64. DIV[ ] truncates toward zero."""
    numerator, denominator = scaled_cvt(marker, ppem, upm) * 64, scaled_cvt(scale, ppem, upm)
    quotient = abs(numerator) // abs(denominator)
    return 64 + (quotient if (numerator < 0) == (denominator < 0) else -quotient)


@pytest.fixture(params=STYLES, ids=lambda s: s.id)
def style(request) -> Style:
    return request.param


@cache
def load(path) -> TTFont:
    return TTFont(path)


@pytest.fixture
def font(style) -> TTFont:
    return load(style.ttf)


@pytest.fixture
def reference(style) -> TTFont:
    if not style.reference.exists():
        pytest.skip("reference build missing")
    return load(style.reference)


@cache
def source_unicodes(vfj) -> frozenset[int]:
    """All code points that the VFJ source assigns to glyphs."""
    glyphs = json.loads(vfj.read_text())["font"]["glyphs"]
    found = set()
    for glyph in glyphs:
        found.update(glyph.get("unicodes", []))
        for value in filter(None, glyph.get("unicode", "").split(",")):
            found.add(int(value, 16))
    return frozenset(found)
