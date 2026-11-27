"""The hinted FontLab VF must match the open fontc reference build.

Two independent compilers that agree make a strong check: a FontLab export
bug or a source problem shows as a difference. The tests also do a check
of interpolation along the full axis, not only at the named instances.
"""

import json
import subprocess
import sys
import unicodedata
from functools import cache

import pytest
import uharfbuzz as hb
from fontTools.pens.areaPen import AreaPen
from fontTools.pens.boundsPen import BoundsPen

import known_issues
from config import WEIGHTS
from conftest import BETWEEN, load

pytestmark = pytest.mark.font

LOCATIONS = tuple(w for w, _ in WEIGHTS) + BETWEEN
KERN_LETTERS = "AVTWYLPFKOCHnorvwyaekx.,-’ДГТУЯЬАОЛΑΤΥΛΟ0147"
ADVANCE_TOLERANCE = 1
BOUNDS_TOLERANCE = 2
AREA_DROP = 0.002  # ink area may not fall by more than 0.2 % when the weight grows


@cache
def glyph_data(path, wght):
    glyphset = load(path).getGlyphSet(location={"wght": wght})
    data = {}
    for name in glyphset.keys():
        bounds, area = BoundsPen(glyphset), AreaPen(glyphset)
        glyphset[name].draw(bounds)
        glyphset[name].draw(area)
        data[name] = (glyphset[name].width, bounds.bounds, abs(area.value))
    return data


def fingerprint(path, name):
    """Advance and bounds at both axis ends, to tell similar glyphs apart."""
    parts = []
    for wght in (100, 900):
        width, bounds, _ = glyph_data(path, wght)[name]
        parts += [width, *(bounds or (0, 0, 0, 0))]
    return parts


def distance(a, b):
    return max(abs(x - y) for x, y in zip(a, b, strict=True))


@cache
def glyph_map(path, ref_path):
    """Map FontLab glyph names to reference names: by name, by cmap, then by outline.

    FontLab writes production names (f_dotlessi), fontc keeps source names
    (f_idotless). A glyph without a match within BOUNDS_TOLERANCE is a real difference.
    """
    ours, theirs = load(path), load(ref_path)
    names, ref_names = set(ours.getGlyphOrder()), set(theirs.getGlyphOrder())
    mapping = {n: n for n in names & ref_names}
    ref_cmap = theirs.getBestCmap()
    for code, name in ours.getBestCmap().items():
        if name not in mapping and code in ref_cmap:
            mapping[name] = ref_cmap[code]
    free = {n: fingerprint(ref_path, n) for n in ref_names - set(mapping.values())}
    for name in sorted(names - set(mapping)):
        mine = fingerprint(path, name)
        best = min(free, key=lambda n: distance(mine, free[n]), default=None)
        if best is not None and distance(mine, free[best]) <= BOUNDS_TOLERANCE:
            mapping[name] = best
            del free[best]
    return mapping


def test_every_glyph_has_a_reference_twin(style, font, reference):
    mapping = glyph_map(style.ttf, style.reference)
    missing = sorted(set(font.getGlyphOrder()) - set(mapping))
    assert not missing, f"{len(missing)} glyphs without a twin: {missing[:10]}"


def differences(ours, theirs, mapping):
    bad = []
    for name, (width, bounds, _) in ours.items():
        if name not in mapping:
            continue
        ref_width, ref_bounds, _ = theirs[mapping[name]]
        if abs(width - ref_width) > ADVANCE_TOLERANCE:
            bad.append((name, "advance", width, ref_width))
        elif (bounds is None) != (ref_bounds is None):
            bad.append((name, "empty", bounds, ref_bounds))
        elif (
            bounds
            and max(abs(a - b) for a, b in zip(bounds, ref_bounds, strict=True)) > BOUNDS_TOLERANCE
        ):
            bad.append((name, "bounds", bounds, ref_bounds))
    return bad


@pytest.mark.parametrize("wght", LOCATIONS)
def test_outlines_and_advances_match_reference(style, wght, reference):
    mapping = glyph_map(style.ttf, style.reference)
    bad = differences(glyph_data(style.ttf, wght), glyph_data(style.reference, wght), mapping)
    assert not bad, f"{len(bad)} glyphs differ at wght {wght}: {bad[:5]}"


def feature_tags(font, tag):
    return sorted({r.FeatureTag for r in font[tag].table.FeatureList.FeatureRecord})


def test_same_features_as_reference(font, reference):
    for tag in ("GSUB", "GPOS"):
        assert feature_tags(font, tag) == feature_tags(reference, tag)


def hb_font(path, wght):
    font = hb.Font(hb.Face(hb.Blob.from_file_path(str(path))))
    font.set_variations({"wght": wght})
    return font


def pair_advances(font, pairs):
    out = []
    for pair in pairs:
        buf = hb.Buffer()
        buf.add_str(pair)
        buf.guess_segment_properties()
        hb.shape(font, buf, {})
        out.append(tuple(p.x_advance for p in buf.glyph_positions))
    return out


def differ(ours, theirs, tolerance=2) -> bool:
    """True if an advance differs by more than two units (0.1% of the em).

    The full version moves the default to 400 with the instancer, which rounds
    the deltas again. Between the masters, this can change an advance by two units.
    """
    return any(abs(a - b) > tolerance for a, b in zip(ours, theirs, strict=True))


@pytest.mark.parametrize("wght", (100, 400, 650, 900))
def test_kerning_matches_reference(style, wght, reference):
    pairs = [a + b for a in KERN_LETTERS for b in KERN_LETTERS]
    ours = pair_advances(hb_font(style.ttf, wght), pairs)
    theirs = pair_advances(hb_font(style.reference, wght), pairs)
    bad = [(p, a, b) for p, a, b in zip(pairs, ours, theirs, strict=True) if differ(a, b)]
    assert not bad, f"{len(bad)} of {len(pairs)} pairs differ: {bad[:8]}"


def negative_glyphs(font):
    """Glyphs such as U+24EC NEGATIVE CIRCLED NUMBER TWELVE: white shapes on black.

    Their ink must fall when the weight grows, because the white counters grow.
    """
    return {
        name
        for code, name in font.getBestCmap().items()
        if "NEGATIVE" in unicodedata.name(chr(code), "")
    }


def test_ink_grows_with_weight(style, font):
    """A glyph that gets lighter as wght grows has an interpolation problem."""
    steps = list(range(100, 901, 50))
    series = [glyph_data(style.ttf, w) for w in steps]
    skip = negative_glyphs(font) | known_issues.glyphs(known_issues.INK_LOSS, style.key)
    bad = []
    for name in sorted(set(series[0]) - skip):
        areas = [s[name][2] for s in series]
        drops = [
            (steps[i + 1], a, b)
            for i, (a, b) in enumerate(zip(areas, areas[1:], strict=False))
            if b < a * (1 - AREA_DROP)
        ]
        if drops:
            bad.append((name, drops[0]))
    assert not bad, f"{len(bad)} glyphs lose ink: {bad[:8]}"


@cache
def interpolation_problems(style):
    designspace = next(style.fixed_ufo_dir.glob("*.designspace"), None)
    if designspace is None:
        pytest.skip("fixed UFO masters missing")
    result = subprocess.run(
        [sys.executable, "-m", "fontTools.varLib.interpolatable", "--json", str(designspace)],
        capture_output=True,
        text=True,
        check=False,
    )
    return json.loads(result.stdout or "{}")


def test_masters_are_interpolatable(style):
    """fontTools.varLib.interpolatable: contour order, start points, node counts, kinks."""
    problems = dict(interpolation_problems(style))
    for glyph in known_issues.glyphs(known_issues.INTERPOLATION, style.key):
        problems.pop(glyph, None)
    assert not problems, {g: [p["type"] for p in ps] for g, ps in list(problems.items())[:10]}
