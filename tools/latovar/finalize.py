"""Turn the hinted FontLab VF into the LatoVar release fonts.

The step keeps outlines, OpenType Layout and the FontLab y hinting. It removes
the x hinting, adds minimum-distance links and a thinner minimum stroke
below weight 300 (see hinting.py). It writes names for
the family of the style, a STAT table that links upright and italic, the
OS/2 and head style bits, and a WOFF2 copy.
"""

from pathlib import Path

from fontTools.otlLib.builder import buildStatTable
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

import hinting
from config import FAMILY, WEIGHTS, Style

RIBBI = ("Regular", "Bold")
ELIDABLE = 0x2
VERSION_TAG = "LatoVar build"
GASP_GRAY = 0x2
SMART_DROPOUT = bytes.fromhex("b801ff85b0048d")  # PUSHW 511 SCANCTRL PUSHB 4 SCANTYPE


def style_name(weight_name: str, italic: bool) -> str:
    """Style name as Lato uses it: 'Bold Italic', 'Italic', 'Regular'."""
    if not italic:
        return weight_name
    return "Italic" if weight_name == "Regular" else f"{weight_name} Italic"


def ps_name(weight_name: str, italic: bool, family: str = FAMILY) -> str:
    return family.replace(" ", "") + "-" + style_name(weight_name, italic).replace(" ", "")


def weight_name(value: float) -> str:
    for weight, name in WEIGHTS:
        if abs(weight - value) < 0.5:
            return name
    raise ValueError(f"no weight name for wght={value}")


def naming(default_weight: str, italic: bool, family: str = FAMILY) -> dict[int, str]:
    """Name IDs 1, 2, 4, 6, 16, 17 and 25 for the default instance."""
    full_style = style_name(default_weight, italic)
    names = {4: f"{family} {full_style}", 6: ps_name(default_weight, italic, family)}
    names[25] = family.replace(" ", "") + ("Italic" if italic else "")
    if default_weight in RIBBI:
        names[1], names[2] = family, full_style
        return names
    names[1] = f"{family} {default_weight}"
    names[2] = "Italic" if italic else "Regular"
    names[16], names[17] = family, full_style
    return names


def stat_axes(italic: bool) -> list[dict]:
    values = []
    for weight, name in WEIGHTS:
        value = {"value": weight, "name": name}
        if name == "Regular":
            value.update(flags=ELIDABLE, linkedValue=700)
        values.append(value)
    ital = (
        {"value": 1, "name": "Italic"}
        if italic
        else {"value": 0, "name": "Roman", "flags": ELIDABLE, "linkedValue": 1}
    )
    return [
        {"tag": "wght", "name": "Weight", "ordering": 0, "values": values},
        {"tag": "ital", "name": "Italic", "ordering": 1, "values": [ital]},
    ]


def description(family: str = FAMILY) -> str:
    """Name ID 10. The original text of the sources describes Lato, not this font."""
    return (
        f"{family} is a variable font (weight axis 100-900) based on the typeface family "
        "by Lukasz Dziedzic, with FontLab 9 TrueType hinting. It is a modified version "
        "under the SIL Open Font License."
    )


def set_names(font: TTFont, italic: bool, version: str, family: str = FAMILY) -> None:
    table = font["name"]
    table.removeNames(platformID=1)
    table.setName(description(family), 10, 3, 1, 0x409)
    for name_id in (1, 2, 3, 4, 6, 16, 17, 25):
        table.removeNames(nameID=name_id)
    default = weight_name(font["fvar"].axes[0].defaultValue)
    for name_id, text in naming(default, italic, family).items():
        table.setName(text, name_id, 3, 1, 0x409)
    unique = f"{version};{VERSION_TAG};{ps_name(default, italic, family)}"
    table.setName(unique, 3, 3, 1, 0x409)
    for inst in font["fvar"].instances:
        wname = weight_name(inst.coordinates["wght"])
        inst.subfamilyNameID = table.addName(style_name(wname, italic))
        inst.postscriptNameID = table.addName(ps_name(wname, italic, family))


def set_style_bits(font: TTFont, italic: bool) -> None:
    default = weight_name(font["fvar"].axes[0].defaultValue)
    os2, head = font["OS/2"], font["head"]
    os2.usWeightClass = int(font["fvar"].axes[0].defaultValue)
    bold = default == "Bold"
    regular = not (bold or italic)  # name ID 2 is "Regular" in this case
    os2.fsSelection = (os2.fsSelection & ~0b1100001) | (italic << 0) | (bold << 5) | (regular << 6)
    head.macStyle = (bold << 0) | (italic << 1)


def add_smart_dropout(font: TTFont) -> None:
    """Start 'prep' with smart dropout control (SCANCTRL 511, SCANTYPE 4), as ttfautohint does.

    Without it, thin stems can lose pixels at small sizes in Windows GDI.
    """
    if "prep" not in font:
        return
    prep = font["prep"].program
    code = prep.getBytecode()
    if not code.startswith(SMART_DROPOUT):
        prep.fromBytecode(SMART_DROPOUT + code)


def add_gasp_gray(font: TTFont) -> None:
    """Permit grayscale smoothing at all sizes.

    The FontLab 'gasp' does not permit it up to 16 ppem, so Windows GDI shows
    black-and-white text when ClearType is off.
    """
    if "gasp" not in font:
        return
    ranges = font["gasp"].gaspRange
    for ppem in ranges:
        ranges[ppem] |= GASP_GRAY


def strip_names(font: TTFont) -> None:
    for record in font["name"].names:
        text = record.toUnicode()
        if text != text.strip():
            record.string = text.strip()


def version_string(font: TTFont) -> str:
    return f"Version {font['head'].fontRevision:.3f}"


def move_default(font: TTFont, weight: int | None) -> TTFont:
    """Make 'weight' the default instance. The outlines at all weights stay the same.

    The new default becomes a third master: gvar gets one region below and
    one region above it. Software without variable font support shows the default.
    """
    if weight is None:
        return font
    axis = font["fvar"].axes[0]
    limits = {"wght": (axis.minValue, weight, axis.maxValue)}
    return instancer.instantiateVariableFont(font, limits)


def finalize(source: Path, style: Style) -> TTFont:
    font = TTFont(source)
    print(f"{style.id}: removed x hints from {hinting.remove_x_hints(font)} glyphs")
    links = hinting.add_min_links(font)  # with the FontLab default: the Hairline geometry
    print(f"{style.id}: {links} minimum-distance links")
    font = move_default(font, style.default_weight)
    version = version_string(font)
    set_names(font, style.italic, version, style.family)
    set_style_bits(font, style.italic)
    add_smart_dropout(font)
    add_gasp_gray(font)
    hinting.add_thin_minimum(font)  # after move_default: the cvar regions use the final default
    buildStatTable(font, stat_axes(style.italic), elidedFallbackName="Regular", macNames=False)
    font["name"].removeNames(platformID=1)
    font["name"].removeUnusedNames(font)
    strip_names(font)
    return font


def write(font: TTFont, style: Style) -> list[Path]:
    style.ttf.parent.mkdir(parents=True, exist_ok=True)
    font.flavor = None
    font.save(style.ttf)
    web = TTFont(style.ttf)
    web.flavor = "woff2"
    web.save(style.woff2)
    return [style.ttf, style.woff2]
