"""Technical tests of the built LatoVar fonts: tables, names, style bits, coverage."""

import re
import subprocess
import sys

import pytest
from fontTools.ttLib import TTFont
from fontTools.varLib.models import normalizeValue, piecewiseLinearMap

import hinting
from config import WEIGHTS
from conftest import source_unicodes
from finalize import GASP_GRAY, SMART_DROPOUT, ps_name, style_name

pytestmark = pytest.mark.font

AVAR = {100: 0, 200: 100, 300: 250, 400: 540, 500: 600, 600: 666, 700: 780, 800: 880, 900: 1000}
REQUIRED = {"fvar", "gvar", "avar", "STAT", "HVAR", "MVAR", "GSUB", "GPOS", "GDEF", "gasp"}


def test_required_tables(font):
    assert REQUIRED <= set(font.keys())


def test_weight_axis(font):
    (axis,) = font["fvar"].axes
    assert (axis.axisTag, axis.minValue, axis.maxValue) == ("wght", 100, 900)


def test_avar_matches_designspace_map(font):
    """Map each user weight through fvar and avar, and compare with the design value.

    The full version has the default at 400, so the normalized values are not
    the same as in the Lite version. The design value is normalized with the
    design value of the default weight.
    """
    axis = font["fvar"].axes[0]
    user_axis = (axis.minValue, axis.defaultValue, axis.maxValue)
    design_axis = tuple(AVAR[int(v)] for v in user_axis)
    segments = font["avar"].segments["wght"]
    for user, design in AVAR.items():
        got = piecewiseLinearMap(normalizeValue(user, user_axis), segments)
        expected = normalizeValue(design, design_axis)
        assert abs(got - expected) < 2e-3, f"avar maps {user} to {got}, not {expected}"


def test_named_instances(font, style):
    names = font["name"]
    found = [
        (
            inst.coordinates["wght"],
            names.getDebugName(inst.subfamilyNameID),
            names.getDebugName(inst.postscriptNameID),
        )
        for inst in font["fvar"].instances
    ]
    expected = [
        (w, style_name(n, style.italic), ps_name(n, style.italic, style.family)) for w, n in WEIGHTS
    ]
    assert found == expected


def test_family_names_use_latovar(style, font):
    names = font["name"]
    family = names.getDebugName(16) or names.getDebugName(1)
    assert family == style.family
    for name_id in (1, 3, 4, 6, 16, 25):
        text = names.getDebugName(name_id)
        if text:
            assert re.search(r"\bLato(?!Var)", text) is None, f"name {name_id}: {text}"


def test_postscript_names_are_valid(font):
    for record in font["name"].names:
        if record.nameID == 6 or record.nameID >= 256 and "-" in record.toUnicode():
            text = record.toUnicode()
            assert len(text) <= 63 and re.fullmatch(r"[\x21-\x7e]+", text), text
            assert not set(text) & set("[](){}<>/%"), text


def test_no_mac_name_records(font):
    assert not [r for r in font["name"].names if r.platformID == 1]


def test_stat_covers_every_instance(font):
    stat = font["STAT"].table
    tags = [a.AxisTag for a in stat.DesignAxisRecord.Axis]
    assert tags == ["wght", "ital"]
    wght_values = {v.Value for v in stat.AxisValueArray.AxisValue if v.AxisIndex == 0}
    assert {inst.coordinates["wght"] for inst in font["fvar"].instances} <= wght_values


def test_stat_italic_value(font, style):
    ital = [v for v in font["STAT"].table.AxisValueArray.AxisValue if v.AxisIndex == 1]
    assert len(ital) == 1 and ital[0].Value == (1 if style.italic else 0)
    if not style.italic:
        assert ital[0].Format == 3 and ital[0].LinkedValue == 1


def test_style_bits(font, style):
    selection, angle = font["OS/2"].fsSelection, font["post"].italicAngle
    assert bool(selection & 1) == style.italic
    assert bool(font["head"].macStyle & 2) == style.italic
    assert (angle < 0) if style.italic else angle == 0
    assert font["OS/2"].usWeightClass == int(font["fvar"].axes[0].defaultValue)


def test_coverage_matches_source(font, style):
    cmap = set(font.getBestCmap())
    missing = source_unicodes(style.vfj) - cmap - {0x0000, 0x000D}
    assert not missing, sorted(hex(c) for c in missing)[:20]


def test_glyph_count_matches_reference(font, reference):
    assert len(font.getGlyphOrder()) == len(reference.getGlyphOrder())


def test_hinting_present(font):
    for tag in ("fpgm", "prep", "cvt "):
        assert tag in font, f"{tag} missing"
    glyf = font["glyf"]
    hinted = sum(
        1
        for g in font.getGlyphOrder()
        if getattr(glyf[g], "program", None) and glyf[g].program.getBytecode()
    )
    assert hinted / len(font.getGlyphOrder()) > 0.5
    ranges = font["gasp"].gaspRange
    assert ranges.get(0xFFFF) == 0x0F
    assert all(flags & GASP_GRAY for flags in ranges.values())
    assert font["prep"].program.getBytecode().startswith(SMART_DROPOUT)


X_MOVES = (
    "MDAP",
    "MIAP",
    "MDRP",
    "MIRP",
    "MSIRP",
    "ALIGN",
    "IP",
    "SHP",
    "SHC",
    "SHZ",
    "DELTAP",
    "ISECT",
    "SCFS",
)


def has_x_hints(asm) -> bool:
    """The vectors are x at the start of a program, until the first SVTCA."""
    if any(line.startswith(("SVTCA[1]", *hinting.VECTOR_OPS)) for line in asm):
        return True
    start = next((i for i, line in enumerate(asm) if line.startswith("SVTCA")), len(asm))
    if any(line.startswith(X_MOVES) for line in asm[:start]):
        return True
    # FontLab calls only function 0 here. It moves no points.
    return any(line.startswith("CALL") and asm[i - 1] != "0" for i, line in enumerate(asm[:start]))


@pytest.mark.parametrize(
    ("asm", "expected"),
    (
        (["SVTCA[0]", "MDAP[1]", "SVTCA[1]"], True),
        (["MDAP[1]", "SVTCA[0]"], True),
        (["MDRP[00000]"], True),
        (["SVTCA[0]", "SFVTCA[1]"], True),
        (["PUSHB[ ]", "1", "2", "3", "CALL[ ]"], True),
        (["PUSHB[ ]", "0", "CALL[ ]", "SVTCA[0]", "MDAP[1]", "IUP[0]"], False),
    ),
)
def test_has_x_hints(asm, expected):
    assert has_x_hints(asm) is expected


def test_no_x_hints(font):
    """FontLab x hints have no shared stem widths. Android (FreeType v35) obeys them."""
    glyf = font["glyf"]
    programs = {n: getattr(glyf[n], "program", None) for n in font.getGlyphOrder()}
    bad = [n for n, p in programs.items() if p and has_x_hints(p.getAssembly())]
    assert not bad, f"{len(bad)} glyphs: {bad[:10]}"


@pytest.mark.parametrize("ext", ["ttf", "woff2"])
def test_ots_sanitizer_accepts_font(style, ext):
    """Chrome and Firefox reject fonts that OTS rejects."""
    path = style.ttf if ext == "ttf" else style.woff2
    result = subprocess.run(
        [sys.executable, "-m", "ots", str(path)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_woff2_has_same_tables(style):
    ttf, woff2 = TTFont(style.ttf), TTFont(style.woff2)
    assert woff2.flavor == "woff2"
    assert set(woff2.keys()) == set(ttf.keys())
    for tag in ("GPOS", "GSUB", "gvar", "fvar", "name", "fpgm", "prep"):
        assert woff2.getTableData(tag) == ttf.getTableData(tag), tag
    assert woff2.getGlyphOrder() == ttf.getGlyphOrder()


LEGAL = {0, 7, 13}  # copyright, trademark and license text keep the original name


def test_only_legal_names_contain_lato_without_var(font):
    found = {r.nameID for r in font["name"].names if re.search(r"Lato(?!Var)", r.toUnicode())}
    assert found <= LEGAL, f"name IDs with 'Lato' but not 'LatoVar': {sorted(found - LEGAL)}"
