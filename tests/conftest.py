"""Shared fixtures for the LatoVar tests.

Unit tests run without a build. Tests marked 'font' need the built fonts:
    uv run tools/latovar/pipeline.py all
"""

import json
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
