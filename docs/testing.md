# LatoVar: what to test, and why

This document records the test investigation for the LatoVar variable fonts.
A full test of "all the things" is too much: about 3050 glyphs, every
weight between 100 and 900, every OpenType lookup, and every renderer and
application. Thus the tests use risk, not completeness, to select what to test.

## How we selected the tests

We asked one question for each candidate test: "What fails for a user, and
how probable is it for this pipeline?" The pipeline has these specific risks:

1. FontLab 9 compiles the release font, but its export is a closed tool.
   A wrong export is hard to see without a second compiler.
2. The sources have two masters only, so all weights are interpolations.
   An interpolation error can hide between the named instances.
3. FontLab autohints the font. Autohinting can damage glyphs at small sizes.
4. The pipeline changes names, STAT, and style bits after the export.
   A naming error makes the font menu wrong in applications.
5. Browsers reject fonts that their sanitizer (OTS) does not accept.

## Tier 1: automatic, every build (in `tests/`)

| Area | Test | Risk it covers |
|---|---|---|
| Binary validity | OTS sanitizer on TTF and WOFF2 | Browsers reject the font |
| Binary validity | WOFF2 has the same tables as the TTF | Web font differs from the desktop font |
| Variation tables | `fvar` axis 100–900, 9 named instances with names and PostScript names | Wrong weight menu |
| Variation tables | `avar` map equals the designspace map | Weights 400/700 look wrong |
| Variation tables | `STAT` has a value for each instance and links upright and italic with `ital` | Wrong style linking in apps |
| Names | Family `LatoVar` in all family names, no plain `Lato`, valid PostScript names, no Mac records | Name clash with Lato, broken menus |
| Style bits | `fsSelection`, `macStyle`, `usWeightClass`, `italicAngle` | Wrong italic/bold behavior |
| Coverage | The cmap has every code point of the VFJ source | Missing characters |
| Compiler parity | FontLab VF vs fontc build: advance and bounds of every glyph at 14 weights, the same GSUB/GPOS features, kerning of 1936 pairs at 4 weights | FontLab export errors |
| Interpolation | `fontTools.varLib.interpolatable` on the masters | Contour order, start point, node count, kinks |
| Interpolation | The ink area of every glyph grows with the weight (17 steps) | Glitches between the named instances |
| Shaping (HarfBuzz) | No `.notdef` in Latin, Polish, Vietnamese, Cyrillic, Greek samples; `liga`, `kern`, mark and mkmk position, Serbian `locl`, `frac`, `sups`, `sinf`, `onum`, `case`, `ordn`, `tnum`, `ss01`–`ss07` | Broken OpenType features |
| Hinting | `fpgm`, `prep`, `cvt`, `gasp`, smart dropout control, most glyphs instructed | Missing or partial hinting |
| Hinting (FreeType) | For each mapped glyph at 9–20 px: hinted ink stays within one pixel of the outline, no part of the glyph is lost, no glyph vanishes; FreeType must change most bitmaps; a negative control must fail | Hinting that damages glyphs |
| Visual parity | The FontLab VF and the fontc build render the same pixels (unhinted) | Outline differences that the bounds test does not see |
| Visual regression | Waterfall, hinted 12 px waterfall and samples equal the approved baseline images | Unwanted changes between builds |
| Release QA | FontBakery `universal` profile on the two fonts together; a FAIL is permitted only with a written reason | Known industry checks |
| Known source bugs | Each known bug is still present (`test_known_issues.py`) | A fixed bug that stays on the ignore list |

Unit tests (`test_pipeline_units.py`, `test_pipeline_io.py`,
`test_design_fixes.py`, `test_hinting.py`) test each pipeline function with
small synthetic fonts and VFJ data. They do not need FontLab.

The font tests run for the four fonts: upright and italic of the full
version (`Upr`, `Ita`) and of the lite version (`UprLite`, `ItaLite`). The
two versions of a style share one fontc reference, so the parity tests also
prove that the two versions have the same outlines.

## Tier 2: manual, for each release

- Open `build/LatoVar/proof/specimen.html` in Safari, Chrome and Firefox. The
  page uses CSS only. It shows an axis animation, all instances, languages
  and features.
- Look at the glyph grids `build/LatoVar/proof/*-glyphs-{100,400,900}.png`.
- Install the TTF fonts on macOS, and do a check of the font menus in an
  application with variable font support (for example, Pages or InDesign).
- On Windows (DirectWrite and GDI), look at 9–14 px text. FreeType is close
  to DirectWrite, but it is not the same. This is the only true check of
  the TrueType hinting.

## What we do not test, and why

| Not tested | Reason |
|---|---|
| Every glyph at every weight in pixels | The vector tests (bounds, area at 17 weights, interpolatable) find the same errors much faster |
| Every kerning pair | The pair test uses the letters with the most kerning; the compiler-parity tests cover the GPOS table as a whole |
| Every combination of OpenType lookups | Too many. The tests use the features that users select |
| Comparison with the old static Lato 3 fonts | The static fonts in `build/Lato3*/` are older than the 2025 source change |
| Real Windows rendering | It needs a Windows machine; FreeType is the automatic approximation |
| Legacy apps without variable font support | They show the default instance only: Regular (full version) or Hairline (lite version) |

## Findings of the first run (2026-11-27)

The tests found these problems. The pipeline fixes the first group. The
second group is in the design sources and is in `tests/known_issues.py`.

Fixed in the pipeline:

- Two upright glyphs (`commaaccentcomb`, `f_f_i`) have components in one
  master and contours in the other. FontLab decomposes them in its export.
  The preflight step does the same for the fontc reference build.
- `sources/data/*_stat.fea` has wrong STAT labels. Finalize writes a new STAT.
- The italic VFJ has old visual TrueType hints on the Hairline master only.
  With these hints, FontLab hinted only part of the italic (1219 glyphs, not
  for example `C` or `D`). The pipeline removes the old hints from a build
  copy of the VFJ, so FontLab autohints the two styles in the same way.
- FontLab `prep` has no smart dropout control. Finalize adds it.
- Name ID 2 is "Regular", but the `fsSelection` REGULAR bit was not set.
- The copyright name ends with a space.

## Changes of the second run (2026-11-27)

Fixed in the pipeline (see [LatoVar.md](LatoVar.md)):

- Italic `exclamdown`, `c_h`, `c_k`: contour direction and start point.
- Italic `six`: advance 1160.
- `quarternote-musical` (U+2669): advance 600.
- Thin horizontal strokes and dots that disappear at small sizes: the
  minimum-distance links in `hinting.py`.
- The default instance: the full version has Regular as the default.

Known issues (not fixed, because they are design data or tool limits):

- Hinting at wght 100–300: the min-distance links keep the horizontal
  strokes and the dots. The diagonal hairlines (`/`, `\`, `2`, `Σ`) and small
  marks (`΄`, U+200C–U+200F) still lose ink at 9–20 px, because FontLab 9
  does not hint them and FreeType v40 ignores x hints. The light weights get
  the reduced check (no ink off the outline, no glyph that disappears).
- The full version moves the default to 400 with the fontTools instancer.
  The instancer rounds the deltas again, so between masters an advance can
  differ from the reference by up to 2 units. The tests permit this.
- `quarternote-musical` (U+2669) is a thin vertical line, not a quarter
  note. The design must come from the designer.
- `f_j`, `f_f_j`: duplicate components; nested components (FontBakery).
- The vertical metrics are the same as in the static Lato 3 fonts
  (FontBakery `win_ascent_and_descent`, `os2_metrics_match_hhea`).
- FontLab 9 stops in the VF export of the italic VFJ with an interpolated
  Regular master. For this reason, `finalize` makes the full version from the
  2-master VF with fontTools `instancer`, not with a FontLab master.
