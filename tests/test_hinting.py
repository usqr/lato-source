"""Unit tests for hinting.py. No build necessary."""

import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib.tables.ttProgram import Program

import hinting

# A bar from y=0 to y=20 with a point in the middle of each long edge.
# Counter-clockwise (PostScript direction, as FontLab exports it): the ink is on
# the left side, the bottom edge goes to the right, the top edge to the left.
BAR = [(0, 0), (50, 0), (100, 0), (100, 20), (50, 20), (0, 20)]
BOTTOM, TOP = 1, 4


def bar_font(asm: list[str]):
    pen = TTGlyphPen(None)
    pen.moveTo(BAR[0])
    for point in BAR[1:]:
        pen.lineTo(point)
    pen.closePath()
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "bar"])
    fb.setupCharacterMap({0x41: "bar"})
    glyph = pen.glyph()
    glyph.program = Program()
    glyph.program.fromAssembly(asm)
    fb.setupGlyf({".notdef": TTGlyphPen(None).glyph(), "bar": glyph})
    fb.setupHorizontalMetrics({".notdef": (500, 0), "bar": (500, 0)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupOS2(sxHeight=500, sCapHeight=700)
    fb.setupPost()
    return fb.font


ROUND_BOTH = [
    "SVTCA[0]", "PUSHB[ ]", "0", "MDAP[1]",
    "SVTCA[0]", "PUSHB[ ]", "1", "MDAP[1]",
    "IUP[0]", "IUP[1]",
]  # fmt: skip


def test_y_rounded_ignores_x_moves():
    asm = ["SVTCA[1]", "PUSHB[ ]", "3", "MDAP[1]", *ROUND_BOTH]
    assert hinting.y_rounded(asm) == [0, 1]


def test_direction_follows_the_contour():
    assert hinting.direction(BAR, [5], BOTTOM) == 1
    assert hinting.direction(BAR, [5], TOP) == -1


def test_stroke_pairs_finds_the_two_edges_of_ink():
    assert hinting.stroke_pairs(BAR, [5], [BOTTOM, TOP], side=1) == [(BOTTOM, TOP)]


def test_stroke_pairs_ignores_a_counter():
    counter = list(reversed(BAR))  # the same edges, but white between them
    bottom, top = 5 - BOTTOM, 5 - TOP
    assert hinting.stroke_pairs(counter, [5], [bottom, top], side=1) == []
    assert hinting.stroke_pairs(counter, [5], [bottom, top], side=-1) == [(bottom, top)]


def test_link_moves_the_point_away_from_the_zone():
    coords = [(0, 0), (0, 20)]
    assert hinting.link(0, 1, coords, (0,)) == [
        "SVTCA[0]", "PUSHB[ ]", "0", "SRP0[ ]", "PUSHB[ ]", "1", hinting.LINK,
    ]  # fmt: skip
    assert hinting.link(0, 1, coords, (20,))[2] == "1"


def test_ink_side_of_a_counter_clockwise_font():
    assert hinting.ink_side(bar_font(ROUND_BOTH)) == 1


def test_add_min_links_puts_the_link_before_iup():
    asm = ["SVTCA[0]", "PUSHB[ ]", str(BOTTOM), "MDAP[1]", "SVTCA[0]", "PUSHB[ ]", str(TOP)]
    font = bar_font([*asm, "MDAP[1]", "IUP[0]", "IUP[1]"])
    glyph = font["glyf"]["bar"]
    assert hinting.add_min_links(font) == 1
    result = glyph.program.getAssembly()
    assert hinting.LINK in " ".join(result)
    assert result.index(next(x for x in result if x.startswith(hinting.LINK))) < result.index(
        next(x for x in result if x.startswith("IUP"))
    )


def test_add_min_links_keeps_glyphs_without_pairs():
    font = bar_font(ROUND_BOTH)  # points 0 and 1 are on the same edge
    assert hinting.add_min_links(font) == 0


def test_remove_x_hints_keeps_y_hints_and_iup():
    x_part = ["SVTCA[1]", "PUSHB[ ]", "3", "MDAP[1]", "PUSHB[ ]", "2", "SRP0[ ]"]
    font = bar_font([*ROUND_BOTH[:4], *x_part, *ROUND_BOTH[4:]])
    expected = bar_font(ROUND_BOTH)["glyf"]["bar"].program.getBytecode()
    assert hinting.remove_x_hints(font) == 1
    assert font["glyf"]["bar"].program.getBytecode() == expected


def test_remove_x_hints_keeps_iup_after_an_x_part():
    font = bar_font(["SVTCA[1]", "PUSHB[ ]", "3", "MDAP[1]", "IUP[0]", "IUP[1]"])
    hinting.remove_x_hints(font)
    ops = [line.split("\t")[0] for line in font["glyf"]["bar"].program.getAssembly()]
    assert ops == ["IUP[0]", "IUP[1]"]


def test_remove_x_hints_does_not_change_a_glyph_without_x_hints():
    assert hinting.remove_x_hints(bar_font(ROUND_BOTH)) == 0


@pytest.mark.parametrize(
    "asm",
    (
        ["SPVTCA[1]"],
        ["SFVTCA[1]"],
        ["SVTCA[1]", "PUSHB[ ]", "1", "0", "SPVTL[0]"],
        ["SVTCA[1]", "PUSHB[ ]", "1", "0", "SDPVTL[0]"],
    ),
)
def test_remove_x_hints_rejects_other_vector_instructions(asm):
    """The rule knows only SVTCA. With other vectors it could remove y hints."""
    with pytest.raises(ValueError, match="vector"):
        hinting.remove_x_hints(bar_font([*asm, "IUP[0]", "IUP[1]"]))
