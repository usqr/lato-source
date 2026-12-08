"""Changes to the FontLab 9 TrueType hinting: no x hints, minimum-distance links,
and a thinner minimum stroke below weight 300.

The x hints: FontLab rounds each vertical stem to full pixels, without shared
stem widths (the glyph programs use no cvt values). Android (FreeType interpreter v35) obeys
these hints, so the stems of one line get different widths: at 28 px and wght
400, H gets 3 px and l gets 2 px. remove_x_hints() removes them and keeps the
y hints. FreeType v40 ignores almost all x movement.

FontLab rounds the two edges of a thin horizontal stroke to the grid one by
one (MDAP[1]), without a link between them. At small sizes the two edges can
go to the same pixel row, and the stroke disappears: for example the bottom
of the bowl of 'b' in Hairline at 12 px. FontLab has no setting that changes
this. This module adds a link with a minimum distance of one pixel
(MDRP[01100]) from one edge to the other, before the final IUP instructions.

A pair of points gets a link when all these conditions are true:
- the glyph program rounds the two points in y with MDAP[1],
- the points are near each other in the Hairline instance (MAX_DX, MAX_DY),
- the segment between the points goes through ink, not through a counter.

The FontLab TTF keeps the PostScript contour direction (outer contours go
counter-clockwise). ink_side() finds the direction from the outlines, so the
rule also works for fonts with the TrueType direction.
"""

from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from fontTools.varLib import instancer
from fontTools.varLib.models import normalizeValue, piecewiseLinearMap

MAX_DX = 40  # font units in the Hairline instance
MAX_DY = 260  # thicker than a Hairline stroke or dot, thinner than a counter
LIGHTEST = 100
VECTOR_OPS = ("SPV", "SFV", "SDPV")  # instructions that set vectors, other than SVTCA
LINK = "MDRP[01100]"  # no rp0 change, keep minimum distance, round
THIN_LIMIT = 299  # below this weight, the thin strokes keep their natural thickness
THIN_LOSS = 8  # at the lightest weight, the minimum is 64 - THIN_LOSS, in 1/64 pixel
MARKER_SIZE = 2000  # the cvt value of the marker at the default instance
ROUND_UP = ["ROUND[01]", "DUP[ ]", "PUSHB[ ]", "0", "EQ[ ]", "IF[ ]", "POP[ ]", "PUSHB[ ]", "64"]
ROUNDED_LINKS = ("MDRP[01100]", "MDRP[11100]")  # minimum distance and rounding


def y_rounded(asm: list[str]) -> list[int]:
    """Points that the program rounds with MDAP[1] while the vectors are on the y axis."""
    found, on_y = [], False
    for i, line in enumerate(asm):
        if line.startswith("SVTCA"):
            on_y = line.startswith("SVTCA[0]")
        elif line.startswith("MDAP[1]") and on_y and single_push(asm, i - 2):
            found.append(int(asm[i - 1]))
    return sorted(set(found))


def single_push(asm: list[str], i: int) -> bool:
    """True if asm[i] pushes one value: the point of the next instruction."""
    return asm[i].startswith("PUSH") and asm[i + 1].isdigit() and not asm[i + 2].isdigit()


def ink_side(font: TTFont) -> int:
    """+1 if the ink is on the left side of the contour direction, -1 if on the right.

    The outer contours are larger than the inner contours, so the sum of the
    signed areas of all contours has the sign of the outer contours.
    """
    glyf, total = font["glyf"], 0.0
    for name in font.getGlyphOrder():
        glyph = glyf[name]
        if glyph.isComposite() or glyph.numberOfContours <= 0:
            continue
        coords, start = glyph.getCoordinates(glyf)[0], 0
        for end in glyph.endPtsOfContours:
            ring = coords[start : end + 1]
            total += sum(
                x0 * y1 - x1 * y0
                for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1], strict=True)
            )
            start = end + 1
    return 1 if total > 0 else -1


def direction(coords, ends: list[int], i: int) -> int:
    """Direction of the contour in x at point i: +1 to the right, -1 to the left, 0."""
    start = 0 if i <= ends[0] else max(e for e in ends if e < i) + 1
    end = next(e for e in ends if e >= i)
    before = coords[i - 1] if i > start else coords[end]
    after = coords[i + 1] if i < end else coords[start]
    dx = after[0] - before[0]
    return (dx > 0) - (dx < 0)


def stroke_pairs(coords, ends: list[int], points: list[int], side: int) -> list[tuple[int, int]]:
    """Pairs (low, high) of points on the two edges of one horizontal stroke.

    With the ink on the left side (side=+1), the edge below a stroke goes to
    the right and the edge above the stroke goes to the left. With side=-1,
    the directions are the opposite.
    """
    pairs = []
    for low in points:
        for high in points:
            (lx, ly), (hx, hy) = coords[low], coords[high]
            near = abs(lx - hx) <= MAX_DX and 0 < hy - ly <= MAX_DY
            low_dir = direction(coords, ends, low) * side
            high_dir = direction(coords, ends, high) * side
            if near and high_dir < 0 < low_dir:
                pairs.append((low, high))
    return pairs


def link(low: int, high: int, coords, zones: tuple[int, ...]) -> list[str]:
    """Instructions that keep 'high' at least one pixel from 'low', or the reverse.

    The point nearer to an alignment zone stays, the other point moves.
    """

    def zone_distance(point):
        return min(abs(coords[point][1] - z) for z in zones)

    ref, move = (low, high) if zone_distance(low) <= zone_distance(high) else (high, low)
    return ["SVTCA[0]", "PUSHB[ ]", str(ref), "SRP0[ ]", "PUSHB[ ]", str(move), LINK]


def zones(font: TTFont) -> tuple[int, ...]:
    os2 = font["OS/2"]
    return (0, os2.sxHeight, os2.sCapHeight, font["hhea"].ascent, font["hhea"].descent)


def lightest(font: TTFont) -> TTFont:
    """The Hairline instance, for the geometry. The point numbers do not change."""
    if "fvar" not in font or font["fvar"].axes[0].defaultValue == LIGHTEST:
        return font
    return instancer.instantiateVariableFont(font, {"wght": LIGHTEST}, inplace=False)


def add_min_links(font: TTFont) -> int:
    """Add the links to all simple glyphs that have a program. Return the number of links."""
    glyf, light = font["glyf"], lightest(font)["glyf"]
    edges, side = zones(font), ink_side(font)
    count = 0
    for name in font.getGlyphOrder():
        glyph = glyf[name]
        program = getattr(glyph, "program", None)
        if glyph.isComposite() or program is None or not program.getBytecode():
            continue
        asm = program.getAssembly()
        if not any(line.startswith("IUP") for line in asm):
            continue
        coords = light[name].getCoordinates(light)[0]
        extra = []
        for low, high in stroke_pairs(coords, glyph.endPtsOfContours, y_rounded(asm), side):
            extra += link(low, high, coords, edges)
        if extra:
            at = next(i for i, line in enumerate(asm) if line.startswith("IUP"))
            program.fromAssembly(asm[:at] + extra + asm[at:])
            count += len(extra) // 7  # each link has 7 instructions and values
    return count


def without_x(asm: list[str]) -> list[str]:
    """The program without the parts that start with SVTCA[1], up to the next SVTCA or IUP."""
    if any(line.startswith(VECTOR_OPS) for line in asm):
        raise ValueError("the program sets vectors with an instruction other than SVTCA")
    out, on_x = [], False
    for line in asm:
        if line.startswith("SVTCA"):
            on_x = line.startswith("SVTCA[1]")
        elif line.startswith("IUP"):
            on_x = False
        if not on_x:
            out.append(line)
    return out


def remove_x_hints(font: TTFont) -> int:
    """Remove the x hints from all glyph programs. Return the number of changed glyphs."""
    glyf, count = font["glyf"], 0
    for name in font.getGlyphOrder():
        program = getattr(glyf[name], "program", None)
        if program is None or not program.getBytecode():
            continue
        asm = program.getAssembly()
        kept = without_x(asm)
        if len(kept) < len(asm):
            program.fromAssembly(kept)
            count += 1
    return count


# The minimum stroke thickness below THIN_LIMIT.
#
# FontLab function 3 rounds the thickness of a horizontal stroke to full pixels,
# with a minimum of one pixel. At weights 100-200 and small sizes, all thin
# strokes get one pixel, so these weights get almost the same ink as weight 300
# and the strokes are uneven. Below THIN_LIMIT, a stroke thinner than one pixel
# keeps its natural thickness, with a minimum that goes from 0.875 pixel at
# weight 100 to one pixel at THIN_LIMIT. Strokes of one pixel or more keep the
# FontLab rounding. From THIN_LIMIT + 1, the instructions do not change.
#
# A cvt value with a cvar delta is the weight marker: it is negative below
# THIN_LIMIT. A second cvt value scales the marker to the minimum.


def thin_scale(lightest_value: int) -> int:
    """The cvt value that DIV[ ] uses to change the lightest marker into -THIN_LOSS.

    RCVT[ ] rounds the marker and the scale separately, and DIV[ ] truncates toward zero.
    Thus the exact quotient is -(THIN_LOSS + 0.5), half a unit from each integer.
    """
    return -lightest_value * 128 // (2 * THIN_LOSS + 1)


def add_weight_marker(font: TTFont) -> tuple[list[str], list[str]]:
    """Add the marker and the scale to the cvt table, and the cvar table.

    Return the instructions that test the marker and those that push the minimum.
    """
    if "cvar" in font:
        raise ValueError("the font already has a cvar table")
    axis = font["fvar"].axes[0]
    peak = normalizeValue(THIN_LIMIT, (axis.minValue, axis.defaultValue, axis.maxValue))
    peak = piecewiseLinearMap(peak, font["avar"].segments["wght"])
    light = axis.defaultValue < THIN_LIMIT
    value = -MARKER_SIZE if light else MARKER_SIZE
    values = font["cvt "].values
    index = len(values)
    delta = round(-value / abs(peak))
    lightest_value = value if light else value + delta
    values.extend((value, thin_scale(lightest_value)))
    region = (0, 1.0, 1.0) if light else (-1.0, -1.0, 0)
    cvar = font["cvar"] = newTable("cvar")
    cvar.majorVersion, cvar.minorVersion = 1, 0
    deltas = [None] * index + [delta, None]
    cvar.variations = [TupleVariation({"wght": region}, deltas)]
    marker = ["PUSHB[ ]", str(index), "RCVT[ ]"]
    scale = ["PUSHB[ ]", str(index + 1), "RCVT[ ]", "DIV[ ]", "PUSHB[ ]", "64", "ADD[ ]"]
    return [*marker, "PUSHB[ ]", "0", "LT[ ]"], marker + scale


def replace_once(asm: list[str], old: list[str], new: list[str]) -> list[str]:
    found = [i for i in range(len(asm)) if asm[i : i + len(old)] == old]
    if len(found) != 1:
        raise ValueError(f"expected one match, found {len(found)}")
    return asm[: found[0]] + new + asm[found[0] + len(old) :]


def choose(test: list[str], when_true: list[str], otherwise: list[str]) -> list[str]:
    return [*test, "IF[ ]", *when_true, "ELSE[ ]", *otherwise, "EIF[ ]"]


def thin_function(font: TTFont, test: list[str], push: list[str]) -> None:
    """Change FontLab function 3: below the limit, the minimum replaces one pixel."""
    program = font["fpgm"].program
    asm = [line.split("\t")[0].strip() for line in program.getAssembly()]
    thin = ["DUP[ ]", "ABS[ ]", "PUSHB[ ]", "64", "LT[ ]", *test, "AND[ ]"]
    down = [*ROUND_UP, "NEG[ ]", "EIF[ ]"]
    up = [*ROUND_UP, "EIF[ ]"]
    asm = replace_once(asm, down, choose(thin, [*push, "NEG[ ]", "MIN[ ]"], down))
    asm = replace_once(asm, up, choose(thin, [*push, "MAX[ ]"], up))
    program.fromAssembly(asm)


def thin_links(font: TTFont, test: list[str], push: list[str]) -> None:
    """Below the limit, set the minimum distance in 'prep', and stop rounding the links."""
    prep = font["prep"].program
    prep.fromAssembly(prep.getAssembly() + [*test, "IF[ ]", *push, "SMD[ ]", "EIF[ ]"])
    longest = font["maxp"].maxSizeOfInstructions
    for name in font.getGlyphOrder():
        program = getattr(font["glyf"][name], "program", None)
        if program is None or not program.getBytecode():
            continue
        asm = []
        for line in program.getAssembly():
            link = line[:11]
            soft = [link.replace("100]", "000]")]
            asm += choose(test, soft, [link]) if link in ROUNDED_LINKS else [line]
        program.fromAssembly(asm)
        longest = max(longest, len(program.getBytecode()))
    font["maxp"].maxSizeOfInstructions = longest


def add_thin_minimum(font: TTFont) -> None:
    """Below THIN_LIMIT, let thin horizontal strokes keep their natural thickness.

    A font without the FontLab hinting tables does not change.
    """
    if not {"fpgm", "prep", "cvt "} <= set(font.keys()):
        return
    test, push = add_weight_marker(font)
    thin_function(font, test, push)
    thin_links(font, test, push)
