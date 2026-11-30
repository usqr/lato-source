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
are about 18% smaller.

| File | TTF | WOFF2 |
|---|---|---|
| `LatoVar[wght]` | 1,304,776 B | 440,952 B |
| `LatoVar-Italic[wght]` | 1,318,540 B | 472,748 B |
| `LatoVarLite[wght]` | 1,179,532 B | 358,356 B |
| `LatoVarLite-Italic[wght]` | 1,187,704 B | 382,452 B |

The WOFF2 of the full version is 23% (upright) and 24% (italic) larger than the Lite version.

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

The full build takes about 1.5 minutes. The tests take about 3 minutes.

## Steps

| Step | Command | What it does |
|---|---|---|
| `fl9` | `pipeline.py fl9` | Writes a build copy of each VFJ: without old TT hints, with the design fixes (`design_fixes.py`) and the LatoVar family name. FontLab 9 opens each copy, exports DesignSpace + UFO masters and a hinted "Variable TT", and quits. |
| `reference` | `pipeline.py reference` | Decomposes glyphs with mixed components/contours in copies of the UFO masters. fontc builds an unhinted reference VF. |
| `finalize` | `pipeline.py finalize` | Adds minimum-distance links to the hinting (`hinting.py`). For the full version, moves the default to Regular. Sets the names, STAT (`wght` + `ital`), style bits and smart dropout control. Writes TTF and WOFF2. |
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

## Hinting at small sizes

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
| `tools/latovar/hinting.py` | Minimum-distance links for the TrueType hinting |
| `tools/latovar/preflight.py` | Makes the UFO masters compatible for fontc |
| `tools/latovar/reference.py` | fontc reference build |
| `tools/latovar/finalize.py` | Names, STAT, default instance, style bits, WOFF2 |
| `tools/latovar/proof.py`, `specimen.html` | Proofs |
| `tests/` | Tests; see `docs/testing.md` |
| `tests/visual/baseline/` | Approved snapshot images |
| `build/LatoVar/work/` | Intermediate files |
| `build/LatoVar/qa/` | FontBakery reports and QA images |

## Tests

```
uv run pytest                      # all tests
uv run pytest -m "not font"        # unit tests only, no build necessary
uv run pytest -m "not visual"      # without the raster tests
```

If an intentional change alters the snapshots, examine the new images and
then approve them:

```
LATOVAR_UPDATE_BASELINE=1 uv run pytest tests/test_font_visual.py -k snapshot
```

If a test in `tests/test_known_issues.py` fails, the source bug is fixed.
Remove the entry from `tests/known_issues.py`.

The test selection and the findings are in [testing.md](testing.md).
