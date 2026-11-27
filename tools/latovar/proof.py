"""Render proofs of the LatoVar fonts with HarfBuzz (shaping) and FreeType (raster).

The visual tests use the same functions, so a proof and a test always show
the same pixels.
"""

from pathlib import Path

import freetype
import numpy as np
import uharfbuzz as hb
from PIL import Image, ImageDraw

from config import PROOF, STYLES, WEIGHTS, Style

SAMPLES = (
    "Hamburgefonstiv 0123456789 AVATAR Toyota fi fl ffi",
    "Zażółć gęślą jaźń · Ångström · Şişli · Đặng",
    "Съешь же ещё этих мягких французских булок",
    "Ξεσκεπάζω την ψυχοφθόρα βδελυγμία",
)
HINTED = freetype.FT_LOAD_DEFAULT | freetype.FT_LOAD_TARGET_NORMAL
UNHINTED = freetype.FT_LOAD_NO_HINTING


class Renderer:
    """One font file at one weight: shapes with HarfBuzz, rasterizes with FreeType."""

    def __init__(self, path: Path, wght: float, ppem: int, hinted: bool = False):
        self.ppem = ppem
        self.flags = HINTED if hinted else UNHINTED
        self.face = freetype.Face(str(path))
        self.face.set_char_size(ppem * 64)
        self.face.set_var_design_coords((wght,))
        self.hb_font = hb.Font(hb.Face(hb.Blob.from_file_path(str(path))))
        self.hb_font.set_variations({"wght": wght})
        self.scale = ppem / self.face.units_per_EM

    def glyph(self, gid: int) -> tuple[np.ndarray, int, int]:
        """Grayscale bitmap of one glyph and its left/top bearing in pixels."""
        self.face.load_glyph(gid, self.flags | freetype.FT_LOAD_RENDER)
        slot = self.face.glyph
        bmp = slot.bitmap
        pixels = np.array(bmp.buffer, dtype=np.uint8).reshape(bmp.rows, bmp.pitch)[:, : bmp.width]
        return pixels, slot.bitmap_left, slot.bitmap_top

    def shape(self, text: str, features: dict | None = None, language: str | None = None):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        if language:
            buf.language = language
        hb.shape(self.hb_font, buf, features or {})
        return buf.glyph_infos, buf.glyph_positions

    def line(self, text: str, width: int | None = None) -> Image.Image:
        infos, positions = self.shape(text)
        total = sum(p.x_advance for p in positions) * self.scale
        height = int(self.ppem * 1.6)
        canvas = np.zeros((height, width or int(total) + self.ppem), dtype=np.uint8)
        x, baseline = self.ppem * 0.3, int(self.ppem * 1.15)
        for info, pos in zip(infos, positions, strict=True):
            pixels, left, top = self.glyph(info.codepoint)
            gx = int(round(x + pos.x_offset * self.scale)) + left
            gy = baseline - top - int(round(pos.y_offset * self.scale))
            paste(canvas, pixels, gx, gy)
            x += pos.x_advance * self.scale
        return Image.fromarray(255 - canvas)


def paste(canvas: np.ndarray, pixels: np.ndarray, x: int, y: int) -> None:
    h, w = pixels.shape
    y0, x0 = max(y, 0), max(x, 0)
    y1, x1 = min(y + h, canvas.shape[0]), min(x + w, canvas.shape[1])
    if y1 <= y0 or x1 <= x0:
        return
    region = pixels[y0 - y : y1 - y, x0 - x : x1 - x]
    canvas[y0:y1, x0:x1] = np.maximum(canvas[y0:y1, x0:x1], region)


def stack(images: list[Image.Image]) -> Image.Image:
    width = max(i.width for i in images)
    out = Image.new("L", (width, sum(i.height for i in images)), 255)
    y = 0
    for image in images:
        out.paste(image, (0, y))
        y += image.height
    return out


def waterfall(
    path: Path, text: str = SAMPLES[0], ppem: int = 28, hinted: bool = False
) -> Image.Image:
    return stack([Renderer(path, w, ppem, hinted).line(text, width=ppem * 34) for w, _ in WEIGHTS])


def samples(path: Path, wght: float, ppem: int = 24, hinted: bool = False) -> Image.Image:
    renderer = Renderer(path, wght, ppem, hinted)
    return stack([renderer.line(text, width=ppem * 34) for text in SAMPLES])


def glyph_grid(path: Path, wght: float, cell: int = 40, cols: int = 64) -> Image.Image:
    """All glyphs of the font in a grid, unhinted, for interpolation review."""
    renderer = Renderer(path, wght, int(cell * 0.6))
    count = renderer.face.num_glyphs
    rows = -(-count // cols)
    canvas = np.zeros((rows * cell, cols * cell), dtype=np.uint8)
    for gid in range(count):
        pixels, left, top = renderer.glyph(gid)
        cx, cy = (gid % cols) * cell, (gid // cols) * cell
        paste(canvas, pixels, cx + cell // 6 + left, cy + int(cell * 0.75) - top)
    image = Image.fromarray(255 - canvas)
    draw = ImageDraw.Draw(image)
    for i in range(1, cols):
        draw.line([(i * cell, 0), (i * cell, image.height)], fill=225)
    return image


def build_style(style: Style) -> list[Path]:
    PROOF.mkdir(parents=True, exist_ok=True)
    out = []
    jobs = {
        f"{style.id}-waterfall.png": waterfall(style.ttf),
        f"{style.id}-waterfall-hinted-12px.png": waterfall(style.ttf, ppem=12, hinted=True),
        f"{style.id}-samples-400.png": samples(style.ttf, 400),
    }
    for wght in (100, 400, 900):
        jobs[f"{style.id}-glyphs-{wght}.png"] = glyph_grid(style.ttf, wght)
    for name, image in jobs.items():
        image.save(PROOF / name, optimize=True)
        out.append(PROOF / name)
    return out


def build_all() -> list[Path]:
    paths = [p for style in STYLES for p in build_style(style)]
    paths.append(write_specimen())
    return paths


def write_specimen() -> Path:
    """Static HTML specimen. CSS only: no JavaScript is necessary."""
    template = Path(__file__).with_name("specimen.html")
    target = PROOF / "specimen.html"
    target.write_text(template.read_text())
    return target
