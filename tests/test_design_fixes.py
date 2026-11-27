"""Unit tests for design_fixes.py and the new parts of fl9_run.py. No build necessary."""

import pytest
from fontTools.ttLib import TTFont

import design_fixes as fix
import finalize
import fl9_run
from config import UPRIGHT, UPRIGHT_LITE
from test_pipeline_units import tiny_vf

# A square with a curve on the right side. Clockwise in y-up coordinates.
SQUARE = ["0 0", "0 100 s", "100 100", "120 70  120 30  100 0 {n:'r'}"]
# The same square with a curve that closes the contour ("c").
CLOSED = ["100 0", "0 0", "0 100", "100 100", "120 70  120 30 c"]


def layer(name, nodes, advance=500):
    contour = {"nodes": list(nodes)}
    return {
        "name": name,
        "advanceWidth": advance,
        "elements": [{"elementData": {"contours": [contour]}}],
    }


def test_parse_keeps_off_curve_points_and_flags():
    points = fix.parse(SQUARE)
    assert len(points) == 4
    assert points[1].flags == ("s",)
    assert points[3].offs == (("120", "70"), ("120", "30"))
    assert points[3].flags == ("{n:'r'}",)


def test_parse_moves_closing_curve_to_the_start_point():
    points = fix.parse(CLOSED)
    assert len(points) == 4
    assert points[0].offs == (("120", "70"), ("120", "30"))


@pytest.mark.parametrize("nodes", [SQUARE, CLOSED])
def test_serialize_writes_the_parsed_nodes_again(nodes):
    assert fix.serialize(fix.parse(nodes)) == nodes


def test_reverse_twice_gives_the_same_contour():
    points = fix.parse(SQUARE)
    assert fix.reverse(fix.reverse(points)) == points


def test_reverse_moves_off_curve_points_to_the_other_segment():
    reversed_ = fix.reverse(fix.parse(SQUARE))
    assert [p.xy() for p in reversed_] == [(0, 0), (100, 0), (100, 100), (0, 100)]
    assert reversed_[2].offs == (("120", "30"), ("120", "70"))


def test_match_finds_direction_and_start_point():
    target = fix.parse(SQUARE)
    wrong = fix.rotate(fix.reverse(target), 2)
    assert fix.match(target, wrong) == target


def test_match_rejects_incompatible_contours():
    with pytest.raises(ValueError):
        fix.match(fix.parse(SQUARE), fix.parse(["0 0", "0 100", "100 100"]))


def test_match_masters_changes_only_the_other_layers():
    wrong = fix.serialize(fix.rotate(fix.reverse(fix.parse(SQUARE)), 1))
    glyph = {"layers": [layer("Hairline", SQUARE), layer("Black", wrong)]}
    assert fix.match_masters(glyph, "Hairline") == 1
    assert fix.contours(glyph["layers"][1])[0]["nodes"] == SQUARE
    assert fix.match_masters(glyph, "Hairline") == 0


def test_set_advance_centers_the_outline():
    glyph = {"layers": [layer("Hairline", SQUARE, advance=400)]}
    fix.set_advance(glyph, 600)
    assert glyph["layers"][0]["advanceWidth"] == 600
    assert glyph["layers"][0]["elements"][0]["transform"] == {"xOffset": 100}


def test_set_advance_centers_the_ink_of_a_zero_width_glyph():
    glyph = {"layers": [layer("Hairline", ["-10 0", "-10 100", "10 100", "10 0"], advance=0)]}
    fix.set_advance(glyph, 600)
    assert glyph["layers"][0]["elements"][0]["transform"] == {"xOffset": 300}


def test_apply_fixes_only_the_listed_glyphs():
    glyph = {"name": "six", "layers": [layer("Hairline", SQUARE, advance=1067)]}
    vfj = {"font": {"defaultMaster": "Hairline", "masters": [], "glyphs": [glyph]}}
    assert fix.apply(vfj, "Upr") == []
    assert fix.apply(vfj, "Ita") == ["six"]


# fl9_run and finalize: names and the two versions -------------------------------------


def test_rename_sets_the_family_in_the_build_copy():
    vfj = {"font": {"info": {"tfn": "Lato"}, "masters": [{"fontMaster": {"name": "Black"}}]}}
    fl9_run.rename(vfj, "LatoVar Lite")
    master = vfj["font"]["masters"][0]["fontMaster"]
    assert vfj["font"]["info"]["tfn"] == "LatoVar Lite"
    assert (master["ffn"], master["psn"]) == ("LatoVar Lite Black", "LatoVarLite-Black")


def test_only_the_full_version_moves_the_default():
    assert UPRIGHT.default_weight == 400
    assert UPRIGHT_LITE.default_weight is None


def test_move_default_keeps_the_axis_range(tmp_path):
    font = TTFont(tiny_vf(tmp_path / "vf.ttf"))
    assert finalize.move_default(font, None) is font
    moved = finalize.move_default(font, 100)
    axis = moved["fvar"].axes[0]
    assert (axis.minValue, axis.defaultValue, axis.maxValue) == (100, 100, 900)


def test_styles_of_the_two_versions_use_different_files():
    assert UPRIGHT.ttf.name == "LatoVar[wght].ttf"
    assert UPRIGHT_LITE.ttf.name == "LatoVarLite[wght].ttf"
    assert UPRIGHT.build_vfj == UPRIGHT_LITE.build_vfj  # one FontLab export for the two
