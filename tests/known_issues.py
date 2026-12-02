"""Known bugs in the VFJ design sources that the pipeline does not fix.

Each entry is (style key, glyph or check) -> description. The normal tests
ignore these entries. test_known_issues.py makes sure that each bug is still
present: when a designer fixes one, that test fails, and you remove the entry.
"""

# Fixed in the build copy by tools/latovar/design_fixes.py (2026-11-27):
# italic exclamdown, c_h and c_k (contour direction and start point),
# italic six (advance 1160) and quarternote-musical (U+2669, advance 600).
INTERPOLATION: dict[tuple[str, str], str] = {}

INK_LOSS: dict[tuple[str, str], str] = {}

HINTING = {
    # The min-distance links of tools/latovar/hinting.py fixed the horizontal
    # strokes and dots of the light weights. FontLab 9 does not hint the
    # diagonal hairlines and the small marks in y, and the fonts have no x hints,
    # so these glyphs still lose ink at wght 100-300 and 9-20 px.
    ("Upr", "wght<=300"): "diagonal hairlines and small marks lose ink",
    ("Ita", "wght<=300"): "diagonal hairlines and small marks lose ink",
}

PLACEHOLDER = {
    # The outline is a line of 4 units, not a quarter note. Hinting
    # cannot keep a line this thin. A designer must draw the glyph.
    ("Upr", "uni2669"): "placeholder outline, a line 4 units thick",
    ("Ita", "uni2669"): "placeholder outline, a line 4 units thick",
}

TABULAR: dict[tuple[str, str], str] = {}


def glyphs(table: dict, style_key: str) -> set[str]:
    return {glyph for key, glyph in table if key == style_key}
