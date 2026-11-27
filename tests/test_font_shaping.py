"""Shaping tests with HarfBuzz at the axis ends and at the default."""

import pytest
import uharfbuzz as hb

import known_issues
from proof import SAMPLES

pytestmark = pytest.mark.font

WEIGHTS = (100, 400, 900)
MARK_SEQUENCES = ("x́", "ñ", "q̣", "ӂ", "ệ", "ẕ")


def shaper(style, wght):
    font = hb.Font(hb.Face(hb.Blob.from_file_path(str(style.ttf))))
    font.set_variations({"wght": wght})
    return font


def shape(font, text, features=None, language=None):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    if language:
        buf.language = language
    hb.shape(font, buf, features or {})
    return buf.glyph_infos, buf.glyph_positions


def names(font, text, features=None, language=None):
    infos, _ = shape(font, text, features, language)
    return [font.glyph_to_string(i.codepoint) for i in infos]


@pytest.fixture(params=WEIGHTS, ids=lambda w: f"w{w}")
def hbfont(style, request):
    return shaper(style, request.param)


@pytest.mark.parametrize("text", SAMPLES)
def test_samples_have_no_notdef(hbfont, text):
    infos, _ = shape(hbfont, text)
    assert all(i.codepoint != 0 for i in infos)


def test_liga_on_and_off(hbfont):
    assert len(names(hbfont, "ffi")) == 1
    assert len(names(hbfont, "ffi", {"liga": False})) == 3


def test_kerning_tightens_av(hbfont):
    kerned = sum(p.x_advance for p in shape(hbfont, "AV")[1])
    plain = sum(p.x_advance for p in shape(hbfont, "AV", {"kern": False})[1])
    assert kerned < plain


@pytest.mark.parametrize("text", MARK_SEQUENCES)
def test_marks_sit_on_their_base(hbfont, text):
    """Every mark ink center must be inside the advance box of its base glyph."""
    infos, positions = shape(hbfont, text)
    pen, base = 0, None
    for info, pos in zip(infos, positions, strict=True):
        if base is None or pos.x_advance:
            base = (pen, pen + pos.x_advance)
        else:
            ext = hbfont.get_glyph_extents(info.codepoint)
            center = pen + pos.x_offset + ext.x_bearing + ext.width / 2
            assert base[0] <= center <= base[1], (text, hbfont.glyph_to_string(info.codepoint))
            assert pos.x_offset or pos.y_offset or len(infos) == 1
        pen += pos.x_advance


def test_serbian_locl_changes_be(hbfont):
    assert names(hbfont, "б", language="sr") != names(hbfont, "б", language="ru")


@pytest.mark.parametrize(
    ("feature", "text"),
    [("frac", "1/2"), ("sups", "2"), ("sinf", "2"), ("onum", "3"), ("case", "("), ("ordn", "1a")],
)
def test_feature_changes_glyphs(hbfont, feature, text):
    assert names(hbfont, text, {feature: True}) != names(hbfont, text)


def tabular_widths(hbfont):
    infos, positions = shape(hbfont, "0123456789", {"tnum": True})
    return {
        hbfont.glyph_to_string(i.codepoint): p.x_advance
        for i, p in zip(infos, positions, strict=True)
    }


def test_tnum_digits_share_one_width(hbfont, style):
    widths = tabular_widths(hbfont)
    for glyph in known_issues.glyphs(known_issues.TABULAR, style.key):
        widths.pop(glyph, None)
    assert len(set(widths.values())) == 1, widths


@pytest.mark.parametrize("feature", [f"ss0{i}" for i in range(1, 8)])
def test_stylistic_sets_have_substitutions(font, feature):
    gsub = font["GSUB"].table
    indices = {
        i
        for r in gsub.FeatureList.FeatureRecord
        if r.FeatureTag == feature
        for i in r.Feature.LookupListIndex
    }
    count = 0
    for index in indices:
        for sub in gsub.LookupList.Lookup[index].SubTable:
            mapping = getattr(sub, "mapping", None) or getattr(
                getattr(sub, "ExtSubTable", None), "mapping", {}
            )
            count += len(mapping or {})
    assert count > 0, f"{feature} substitutes nothing"
