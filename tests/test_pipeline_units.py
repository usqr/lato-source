"""Unit tests for the pipeline functions. They do not need FontLab or a build."""

import pytest
import ufoLib2
from fontTools.designspaceLib import AxisDescriptor, DesignSpaceDocument, SourceDescriptor
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables.ttProgram import Program

import finalize
import fl9_run
import preflight
from config import ITALIC, UPRIGHT


def square(glyph, x=0):
    pen = glyph.getPen()
    pen.moveTo((x, 0))
    pen.lineTo((x + 100, 0))
    pen.lineTo((x + 100, 100))
    pen.lineTo((x, 100))
    pen.closePath()


def master(composite: bool) -> ufoLib2.Font:
    font = ufoLib2.Font()
    square(font.newGlyph("base"))
    glyph = font.newGlyph("accent")
    if composite:
        glyph.getPen().addComponent("base", (1, 0, 0, 1, 0, 0))
    else:
        square(glyph)
    square(font.newGlyph("plain"), x=10)
    return font


# preflight -------------------------------------------------------------


def test_drop_partial_anchors_keeps_only_common_anchors():
    fonts = [master(False), master(False)]
    fonts[0]["base"].appendAnchor({"name": "top", "x": 0, "y": 100})
    fonts[0]["base"].appendAnchor({"name": "bar", "x": 0, "y": 50})
    fonts[1]["base"].appendAnchor({"name": "top", "x": 0, "y": 100})
    assert preflight.drop_partial_anchors(fonts) == ["base"]
    assert [a.name for a in fonts[0]["base"].anchors] == ["top"]


def test_mismatched_finds_component_vs_contour():
    assert preflight.mismatched([master(True), master(False)]) == ["accent"]


def test_mismatched_empty_when_compatible():
    assert preflight.mismatched([master(True), master(True)]) == []


def test_decompose_replaces_components_with_contours():
    font = master(True)
    preflight.decompose(font, "accent")
    assert preflight.structure(font["accent"]) == (1, ())


def test_fix_designspace_writes_compatible_copies(tmp_path):
    doc = DesignSpaceDocument()
    doc.addAxis(AxisDescriptor(name="weight", tag="wght", minimum=0, default=0, maximum=1000))
    (tmp_path / "src").mkdir()
    for value, composite in ((0, True), (1000, False)):
        path = tmp_path / "src" / f"M{value}.ufo"
        master(composite).save(path, overwrite=True)
        doc.addSource(SourceDescriptor(path=str(path), location={"weight": value}))
    doc.write(tmp_path / "src" / "test.designspace")
    out, names = preflight.fix_designspace(tmp_path / "src" / "test.designspace", tmp_path / "out")
    fonts = [ufoLib2.Font.open(s.path) for s in DesignSpaceDocument.fromfile(out).sources]
    assert names == ["accent"]
    assert preflight.mismatched(fonts) == []


# finalize: names ---------------------------------------------------------


@pytest.mark.parametrize(
    ("weight", "italic", "style", "ps"),
    [
        ("Regular", False, "Regular", "LatoVar-Regular"),
        ("Regular", True, "Italic", "LatoVar-Italic"),
        ("Bold", True, "Bold Italic", "LatoVar-BoldItalic"),
        ("Hairline", False, "Hairline", "LatoVar-Hairline"),
    ],
)
def test_style_and_ps_names(weight, italic, style, ps):
    assert finalize.style_name(weight, italic) == style
    assert finalize.ps_name(weight, italic) == ps


def test_naming_regular_default_is_ribbi():
    names = finalize.naming("Regular", italic=True)
    assert names[1] == "LatoVar" and names[2] == "Italic"
    assert 16 not in names and names[25] == "LatoVarItalic"


def test_naming_hairline_default_uses_typographic_names():
    names = finalize.naming("Hairline", italic=False)
    assert names[1] == "LatoVar Hairline" and names[2] == "Regular"
    assert names[16] == "LatoVar" and names[17] == "Hairline"


def test_weight_name_rejects_unknown_value():
    assert finalize.weight_name(700) == "Bold"
    with pytest.raises(ValueError):
        finalize.weight_name(450)


def test_stat_axes_link_upright_to_italic():
    upright = finalize.stat_axes(italic=False)[1]["values"][0]
    italic = finalize.stat_axes(italic=True)[1]["values"][0]
    assert upright == {"value": 0, "name": "Roman", "flags": 2, "linkedValue": 1}
    assert italic == {"value": 1, "name": "Italic"}


def tiny_vf(path):
    """A small one-axis VF with FontLab-like names, for finalize tests."""
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "A"])
    fb.setupCharacterMap({65: "A"})
    pen = TTGlyphPen(None)
    pen.moveTo((0, 0))
    pen.lineTo((500, 0))
    pen.lineTo((0, 500))
    pen.closePath()
    glyph = pen.glyph()
    fb.setupGlyf({".notdef": glyph, "A": glyph})
    fb.setupHorizontalMetrics({".notdef": (500, 0), "A": (500, 0)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "Lato", "styleName": "Hairline"})
    fb.setupOS2()
    fb.setupPost()
    fb.setupFvar(
        [("wght", 100, 400, 900, "Weight")],
        [
            {"stylename": n, "location": {"wght": w}}
            for w, n in ((100, "Hairline"), (400, "Regular"))
        ],
    )
    fb.setupGvar({})  # FreeType needs gvar before it accepts variation coordinates
    fb.save(path)
    return path


def test_finalize_renames_and_sets_italic_bits(tmp_path):
    font = finalize.finalize(tiny_vf(tmp_path / "vf.ttf"), ITALIC)
    names = font["name"]
    assert names.getDebugName(1) == "LatoVar" and names.getDebugName(2) == "Italic"
    assert [names.getDebugName(i.postscriptNameID) for i in font["fvar"].instances] == [
        "LatoVar-HairlineItalic",
        "LatoVar-Italic",
    ]
    assert font["OS/2"].fsSelection & 1 and not font["OS/2"].fsSelection & 0x40
    assert font["head"].macStyle == 0b10
    assert "Lato" not in {r.toUnicode() for r in names.names}


def test_finalize_replaces_the_lato_description(tmp_path):
    font = finalize.finalize(tiny_vf(tmp_path / "vf.ttf"), UPRIGHT)
    assert font["name"].getDebugName(10).startswith("LatoVar is a variable font")


def test_add_smart_dropout_runs_once(tmp_path):
    font = TTFont(tiny_vf(tmp_path / "vf.ttf"))
    font["prep"] = newTable("prep")
    font["prep"].program = Program()
    font["prep"].program.fromBytecode(b"\xb0\x01")
    finalize.add_smart_dropout(font)
    finalize.add_smart_dropout(font)
    assert font["prep"].program.getBytecode() == finalize.SMART_DROPOUT + b"\xb0\x01"


def test_add_gasp_gray_keeps_the_other_bits(tmp_path):
    font = TTFont(tiny_vf(tmp_path / "vf.ttf"))
    font["gasp"] = newTable("gasp")
    font["gasp"].gaspRange = {16: 0x05, 0xFFFF: 0x0F}
    finalize.add_gasp_gray(font)
    assert font["gasp"].gaspRange == {16: 0x07, 0xFFFF: 0x0F}


def test_strip_names_removes_trailing_space(tmp_path):
    font = TTFont(tiny_vf(tmp_path / "vf.ttf"))
    font["name"].setName("Copyright text. ", 0, 3, 1, 0x409)
    finalize.strip_names(font)
    assert font["name"].getDebugName(0) == "Copyright text."


def test_hairline_default_sets_regular_bit(tmp_path):
    font = TTFont(tiny_vf(tmp_path / "vf.ttf"))
    font["fvar"].axes[0].defaultValue = 100
    finalize.set_style_bits(font, italic=False)
    assert font["OS/2"].fsSelection & 0x40


def test_finalize_upright_sets_regular_bit(tmp_path):
    font = finalize.finalize(tiny_vf(tmp_path / "vf.ttf"), UPRIGHT)
    assert font["OS/2"].fsSelection & 0x40 and not font["OS/2"].fsSelection & 1
    assert font["OS/2"].usWeightClass == 400


# fl9_run ------------------------------------------------------------------


def test_strip_tt_hints_removes_only_tth():
    vfj = {
        "font": {
            "glyphs": [
                {
                    "name": "A",
                    "layers": [
                        {"name": "Hairline", "tth": ["alignt at01 caps"], "hints": [1]},
                        {"name": "Black"},
                    ],
                },
                {"name": "B"},
            ]
        }
    }
    assert fl9_run.strip_tt_hints(vfj) == 1
    assert vfj["font"]["glyphs"][0]["layers"][0] == {"name": "Hairline", "hints": [1]}


def test_job_exports_ufo_then_vf():
    job = fl9_run.job_for(UPRIGHT)
    assert job["vfj"] == str(UPRIGHT.build_vfj)
    assert "work" in job["vfj"] and job["vfj"].endswith("LatoVar-Upr.vfj")
    assert [e["profile"] for e in job["exports"]] == ["DesignSpace + UFO", "Variable TT"]


def test_run_refuses_when_fontlab_is_open(monkeypatch):
    monkeypatch.setattr(fl9_run, "fontlab_is_running", lambda: True)
    with pytest.raises(fl9_run.FontLabError, match="FontLab is open"):
        fl9_run.run()
