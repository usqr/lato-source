"""Make the FontLab UFO export compatible for open compilers (fontc, fontmake).

FontLab decomposes a glyph when its masters disagree about components.
fontc and fontmake stop instead. This step decomposes such glyphs in copies
of the masters, so the reference build sees the same outlines as FontLab.
"""

from pathlib import Path

import ufoLib2
from fontTools.designspaceLib import DesignSpaceDocument
from fontTools.pens.recordingPen import DecomposingRecordingPen


def structure(glyph) -> tuple:
    return len(glyph.contours), tuple(c.baseGlyph for c in glyph.components)


def mismatched(fonts) -> list[str]:
    """Names of glyphs whose contour count or component list differ between masters."""
    names = set.intersection(*(set(f.keys()) for f in fonts))
    return sorted(n for n in names if len({structure(f[n]) for f in fonts}) > 1)


def decompose(font, name: str) -> None:
    glyph = font[name]
    pen = DecomposingRecordingPen(font)
    glyph.draw(pen)
    glyph.clearContours()
    glyph.clearComponents()
    pen.replay(glyph.getPen())


def drop_partial_anchors(fonts) -> list[str]:
    """Remove anchors that are not in all masters. fontc rejects them.

    FontLab does not copy all anchors to a master that it interpolates.
    """
    changed = []
    for name in set.intersection(*(set(f.keys()) for f in fonts)):
        common = set.intersection(*({a.name for a in f[name].anchors} for f in fonts))
        for font in fonts:
            glyph = font[name]
            if any(a.name not in common for a in glyph.anchors):
                glyph.anchors = [a for a in glyph.anchors if a.name in common]
                changed.append(name)
    return sorted(set(changed))


def fix_designspace(source: Path, out_dir: Path) -> tuple[Path, list[str]]:
    """Copy the designspace and its masters to out_dir with mismatched glyphs decomposed."""
    doc = DesignSpaceDocument.fromfile(source)
    fonts = [ufoLib2.Font.open(s.path) for s in doc.sources]
    names = mismatched(fonts)
    drop_partial_anchors(fonts)
    out_dir.mkdir(parents=True, exist_ok=True)
    for src, font in zip(doc.sources, fonts, strict=True):
        for name in names:
            decompose(font, name)
        target = out_dir / Path(src.path).name
        font.save(target, overwrite=True)
        src.path = str(target)
        src.filename = target.name
    doc.instances = []
    out = out_dir / source.name
    doc.write(out)
    return out, names
