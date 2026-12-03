"""Make the prototype fonts: no TrueType hinting from wght 250 to below 350.

Usage (from the repository root):
    uv run tests/visual/light-hinting-switch/make.py OUTPUT_FOLDER
"""

import sys
from pathlib import Path

from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from fontTools.varLib.models import normalizeValue, piecewiseLinearMap

FONTS = Path("build/LatoVar/fonts")
LOW, HIGH = 250, 350  # the hinting is off from LOW (included) to below HIGH
SIZE = 2000  # the size of the cvt values at the default instance


def cvt_at(limit: int, font: TTFont) -> tuple[int, int]:
    """Return the cvt value and its delta. The value is negative below the limit."""
    axis = font["fvar"].axes[0]
    peak = normalizeValue(limit, (axis.minValue, axis.defaultValue, axis.maxValue))
    peak = piecewiseLinearMap(peak, font["avar"].segments["wght"])
    value = -SIZE if axis.defaultValue < limit else SIZE
    return value, round(-value / abs(peak))


def add_switch(font: TTFont) -> None:
    """Add two cvt values. 'prep' disables the glyph programs between LOW and HIGH."""
    if "cvar" in font:
        raise ValueError("the font has a 'cvar' table already")
    axis = font["fvar"].axes[0]
    values = font["cvt "].values
    low, high = len(values), len(values) + 1
    pairs = [cvt_at(LOW, font), cvt_at(HIGH, font)]
    values.extend(value for value, _ in pairs)
    light = axis.defaultValue < LOW
    region = (0, 1.0, 1.0) if light else (-1.0, -1.0, 0)
    deltas = [None] * low + [delta for _, delta in pairs]
    cvar = font["cvar"] = newTable("cvar")
    cvar.majorVersion, cvar.minorVersion = 1, 0
    cvar.variations = [TupleVariation({"wght": region}, deltas)]
    program = font["prep"].program
    below_high = ["PUSHB[ ]", str(high), "RCVT[ ]", "PUSHB[ ]", "0", "LT[ ]"]
    from_low = ["PUSHB[ ]", str(low), "RCVT[ ]", "PUSHB[ ]", "0", "GTEQ[ ]"]
    switch = ["AND[ ]", "IF[ ]", "PUSHB[ ]", "1", "1", "INSTCTRL[ ]", "EIF[ ]"]
    program.fromAssembly(program.getAssembly() + below_high + from_low + switch)


if __name__ == "__main__":
    for path in sorted(FONTS.glob("*.ttf")):
        font = TTFont(path)
        add_switch(font)
        font.save(Path(sys.argv[1]) / path.name)
