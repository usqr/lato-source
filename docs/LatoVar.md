# LatoVar build pipeline

The pipeline makes two versions of the variable fonts from the FontLab VFJ
sources. Each version has an upright and an italic font, as TTF and WOFF2:

| Version | Family | Files in `build/LatoVar/fonts/` | Default instance | Masters |
|---|---|---|---|---|
| Full | `LatoVar` | `LatoVar[wght]`, `LatoVar-Italic[wght]` | Regular (400) | 100, 400, 900 |
| Lite | `LatoVar Lite` | `LatoVarLite[wght]`, `LatoVarLite-Italic[wght]` | Hairline (100) | 100, 900 |

The two versions have the same outlines at all weights. Use the full
version on the desktop and as a web font with a static fallback: software
without variable font support shows the default instance (Regular). Use the
lite version as a web font when the file size is important: its WOFF2 files
are about 19% smaller.

| File | TTF | WOFF2 |
|---|---|---|
| `LatoVar[wght]` | 1,147,728 B | 422,600 B |
| `LatoVar-Italic[wght]` | 1,195,212 B | 460,064 B |
| `LatoVarLite[wght]` | 1,022,480 B | 340,736 B |
| `LatoVarLite-Italic[wght]` | 1,064,380 B | 371,256 B |

The WOFF2 of the full version is 24% (upright and italic) larger than the Lite version.

The fonts have one axis, `wght` 100–900, with nine named instances
(Hairline, Thin, Light, Regular, Medium, Semibold, Bold, Heavy, Black).
FontLab 9 compiles and hints the fonts. Open tools check them.

> Note: "Lato" is a Reserved Font Name under the SIL OFL. The name
> "LatoVar" contains it. Before you distribute LatoVar fonts, make sure that
> the name is permitted for your use.

## Requirements

- macOS with FontLab 9 in `/Applications/FontLab 9.app`
- uv

Install the Python dependencies once:

```
uv sync
```

## Run the pipeline

CAUTION: SAVE YOUR WORK AND QUIT FONTLAB 9 BEFORE YOU START THE PIPELINE.
THE PIPELINE STARTS ITS OWN FONTLAB INSTANCE AND QUITS IT. THE PIPELINE
STOPS IF FONTLAB IS OPEN.

```
uv run tools/latovar/pipeline.py all
uv run pytest
```

The full build takes about 1.5 minutes. The tests take about 3 minutes, plus
about 1.5 minutes for the Android tests if the Android SDK is installed.

## Steps

| Step | Command | What it does |
|---|---|---|
| `fl9` | `pipeline.py fl9` | Writes a build copy of each VFJ: without old TT hints, with the design fixes (`design_fixes.py`) and the LatoVar family name. FontLab 9 opens each copy, exports DesignSpace + UFO masters and a hinted "Variable TT", and quits. |
| `reference` | `pipeline.py reference` | Decomposes glyphs with mixed components/contours in copies of the UFO masters. fontc builds an unhinted reference VF. |
| `finalize` | `pipeline.py finalize` | Removes the x hints and adds minimum-distance links (`hinting.py`). For the full version, moves the default to Regular. Sets the names, STAT (`wght` + `ital`), style bits, smart dropout control and the `gasp` grayscale bit. Writes TTF and WOFF2. |
| `proof` | `pipeline.py proof` | Renders PNG proofs and copies the HTML specimen to `build/LatoVar/proof/`. |

The VFJ sources in `sources/` do not change.

If FontLab has a pending crash report, it shows a dialog at startup, and
this dialog stops the job. The `fl9` step then stops with a message. Open
FontLab once, close the dialog, quit FontLab, and run the step again.

## Design fixes

`tools/latovar/design_fixes.py` fixes these errors in the build copy of the VFJ:

- Italic `exclamdown`, `c_h`, `c_k`: the Black master had the other contour
  direction and a different start point. The fix aligns the contours of all
  masters to the default master.
- Italic `six`: advance 1067. The fix sets 1160, as for all other default
  figures, and centers the outline.
- `quarternote-musical` (U+2669): advance 0. The fix sets 600 and centers the
  outline. Note: this glyph is a thin vertical line, not a quarter note.

## No x hints

FontLab rounds each vertical stem to full pixels. The stems share no widths:
the glyph programs use no `cvt` values (no `MIRP`). Android uses the FreeType
interpreter v35, which obeys these hints. Thus one line of text got uneven
stems: at 28 px and wght 400, `H` got 3 px and `l` got 2 px.
`hinting.remove_x_hints()` removes the x hints and keeps the y hints. macOS
CoreText gives identical pixels before and after this change.

The effect on Android: thin vertical strokes of the upright fonts are paler,
because the x hints gave them a minimum width of one pixel. The highest
coverage in the stem of the upright `l` (FreeType v35, maximum 255) was 255 in
each of these cases before the change, and is now:

| wght | 12 px | 16 px | 28 px |
|---|---|---|---|
| 100 | 35 | 51 | 63 |
| 200 | 79 | 107 | 99 |
| 300 | 143 | 155 | 195 |

On Windows, the loss is mainly in GDI grayscale text (ClearType off). Refer to
`tests/visual/windows/README.md`.

## Hinting at small sizes

Limit: use weight 400 or more for text smaller than 14 px. The vertical stems
and diagonals of weights 100-300 become faint at these sizes, and hints in y
cannot prevent this.

FontLab rounds the two edges of a thin horizontal stroke to the grid one by
one, without a link between them. At 9–16 px and light weights, the two
edges can go to the same pixel row, and the stroke disappears (for example
the bottom of the bowl of `b`). The FontLab settings (TT hinter per master,
TT stems for the Hairline master) did not change the glyph programs.
`tools/latovar/hinting.py` adds a link with a minimum distance of one pixel
between the two edges of each thin stroke. The hinting stays on.

Hinting failures of the upright font at 9, 12 and 16 px (all mapped glyphs):

| wght | FontLab only | With the minimum-distance links |
|---|---|---|
| 100 | 149 | 11 |
| 200 | 37 | 7 |
| 300 | 29 | 7 |
| 400 | 3 | 3 |
| 700 | 3 | 3 |

## Files

| Path | Content |
|---|---|
| `pyproject.toml` | Python dependencies, pytest and ruff settings |
| `tools/latovar/config.py` | Paths, styles, weights |
| `tools/latovar/fl9_export.vfpy` | Script that FontLab 9 runs |
| `tools/latovar/fl9_run.py` | Starts FontLab 9, prepares the VFJ copies |
| `tools/latovar/design_fixes.py` | Fixes for the design data in the VFJ copies |
| `tools/latovar/hinting.py` | Removes the x hints, adds minimum-distance links |
| `tools/windows/render.cs` | Renderer for the manual Windows test (GDI and DirectWrite) |
| `tools/latovar/preflight.py` | Makes the UFO masters compatible for fontc |
| `tools/latovar/reference.py` | fontc reference build |
| `tools/latovar/finalize.py` | Names, STAT, default instance, style bits, WOFF2 |
| `tools/latovar/proof.py`, `specimen.html` | Proofs |
| `tools/latovar/android.py` | Renders in a temporary Android emulator, for the Android tests |
| `tests/` | Tests; see `docs/testing.md` |
| `tests/visual/baseline/` | Approved snapshot images |
| `build/LatoVar/work/` | Intermediate files |
| `build/LatoVar/qa/` | FontBakery reports and QA images |

## Tests

```
uv run pytest                      # all tests
uv run pytest -m "not font"        # unit tests only, no build necessary
uv run pytest -m "not visual"      # without the raster tests
uv run pytest -m "not android"     # without the Android emulator
```

If an intentional change alters the snapshots, examine the new images and
then approve them:

```
LATOVAR_UPDATE_BASELINE=1 uv run pytest tests/test_font_visual.py -k snapshot
```

If a test in `tests/test_known_issues.py` fails, the source bug is fixed.
Remove the entry from `tests/known_issues.py`.

The test selection and the findings are in [testing.md](testing.md).
