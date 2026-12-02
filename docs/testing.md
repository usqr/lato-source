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
| Hinting | No glyph program has x hints (`SVTCA[1]`, or a move before the first `SVTCA`) | Uneven stems on Android |
| Hinting (FreeType) | For each mapped glyph at 9–20 px: hinted ink stays within one pixel of the outline, no part of the glyph is lost, no glyph vanishes; FreeType must change most bitmaps; a negative control must fail | Hinting that damages glyphs |
| Visual parity | The FontLab VF and the fontc build render the same pixels (unhinted) | Outline differences that the bounds test does not see |
| Visual regression | Waterfall, hinted 12 px waterfall and samples equal the approved baseline images | Unwanted changes between builds |
| Android (optional) | The Android text stack draws the waterfall at 12, 16 and 28 px, with and without hinting, equal to the approved images; two renders are identical; hinting keeps the stem widths of `H`, `n` and `l`; the ink grows with the weight; hinting is active; a negative control must fail | Rendering faults that the FreeType mode of the other tests does not show |
| Release QA | FontBakery `universal` profile on the two fonts together; a FAIL is permitted only with a written reason | Known industry checks |
| Known source bugs | Each known bug is still present (`test_known_issues.py`) | A fixed bug that stays on the ignore list |

Unit tests (`test_pipeline_units.py`, `test_pipeline_io.py`,
`test_design_fixes.py`, `test_hinting.py`, `test_android_units.py`) test each pipeline function with
small synthetic fonts and VFJ data. They do not need FontLab.

The font tests run for the four fonts: upright and italic of the full
version (`Upr`, `Ita`) and of the lite version (`UprLite`, `ItaLite`). The
two versions of a style share one fontc reference, so the parity tests also
prove that the two versions have the same outlines.

### Android tests

`tests/test_android_visual.py` starts a headless emulator with a temporary
AVD, and it installs a small probe APK (`tests/android/`). The tests take
about 1.5 minutes. They do not use or change the AVDs of the user. They skip if
a part is missing. The necessary parts are:

- macOS on Apple silicon (there is no test on another host)
- a JDK, 17 or later (`JAVA_HOME`, or the macOS selection)
- Android SDK build-tools, platform-tools, the emulator and platform 35
- the system image `android-35/google_apis_playstore/arm64-v8a`

The API level is fixed, because another Android version can render other
pixels. A revision of the system image or of the emulator can also change
pixels. The images must be identical to the approved images. Do only one run
at a time, because the runs share an adb server and a build folder.

The probe draws with `Canvas` and `Paint`. A `TextView` or Chrome
can render differently. The tests do not compare WOFF2 files.

A missing baseline skips the test and does not write an image, because a
person must do a check of the images first. Look at
`build/LatoVar/proof/android/`, and then approve the images:

```
LATOVAR_UPDATE_BASELINE=1 uv run pytest tests/test_android_visual.py
```

To run the suite without the emulator, use `uv run pytest -m "not android"`.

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
| Real Windows rendering, automatically | It needs a Windows machine; FreeType is the automatic approximation. See the Windows test below for the manual procedure |
| Legacy apps without variable font support | They show the default instance only: Regular (full version) or Hairline (lite version) |

## Windows test (manual)

`tools/windows/render.cs` renders the four fonts and Arial (the control) at
9-14 px and nine weights, with GDI (monochrome, grayscale, ClearType) and
DirectWrite. It needs only the C# compiler that is part of Windows:

1. Install the four TTF fonts for all users and restart Windows.
2. Compile: `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /codepage:65001 /platform:x64 /r:System.Drawing.dll render.cs`
3. Run `render.exe OUTPUT_DIR` and look at the PNG files.

The run stops if Windows substitutes a face or (for LatoVar) a weight. The
text uses nominal advances, without kerning and ligatures. The FreeType and
ink numbers below come from a separate script that is not in the repository.

Results for v0.1.0 on Windows 11 25H2 (2026-12-02):

| Finding | Status |
|---|---|
| GDI grayscale text is black-and-white at 9-14 px, because `gasp` does not permit grayscale up to 16 ppem | Fix: permit grayscale in `gasp` for all sizes. With it, only the GDI grayscale images change, and diagonals of weights 100-300 become faint in this mode |
| Weights 100-300 have faint stems at small sizes in all smoothed modes | Accepted limit: use weight 400 or more for text smaller than 14 px |
| Upright 300 to 400 adds 39% ink at 12 px (GDI ClearType), 400 to 500 adds 6% | Open: a decision about the masters or the `avar` map for the designer |
| Italic 900 is narrower than italic 800 at 12 px in GDI | Not a font error: the unrounded advances of the test text increase (41326 to 41587 units for the Latin part). GDI probably rounds them to pixels |
| FreeType ink is within about 4% of GDI ClearType at weights 400-900 (9, 12 and 14 px), but 22-28% less at weight 100 | FreeType stays the approximation |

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

Fixed on 2026-12-02:

- Uneven stems on Android. The FreeType v40 tests did not show this fault,
  because v40 ignores almost all x movement.

Known issues (not fixed, because they are design data or tool limits):

- Hinting at wght 100–300: the min-distance links keep the horizontal
  strokes and the dots. The diagonal hairlines (`/`, `\`, `2`, `Σ`) and small
  marks (`΄`, U+200C–U+200F) still lose ink at 9–20 px, because FontLab 9
  does not hint them in y and the fonts have no x hints. The light weights get
  the reduced check (no ink off the outline, no glyph that disappears).
- The full version moves the default to 400 with the fontTools instancer.
  The instancer rounds the deltas again, so between masters an advance can
  differ from the reference by up to 2 units. The tests permit this.
- `quarternote-musical` (U+2669) is a thin vertical line, not a quarter
  note. The design must come from the designer.
- Italic `u` at wght 900 and 28 px: the hinted Android image has a white gap
  near the bottom. The unhinted image does not. The x hints are not the
  cause. The FreeType hinting check does not find this fault.
- Hairline at 12 px on Android: the horizontal strokes are dark and the other
  strokes are pale.
- `f_j`, `f_f_j`: duplicate components; nested components (FontBakery).
- The vertical metrics are the same as in the static Lato 3 fonts
  (FontBakery `win_ascent_and_descent`, `os2_metrics_match_hhea`).
- FontLab 9 stops in the VF export of the italic VFJ with an interpolated
  Regular master. For this reason, `finalize` makes the full version from the
  2-master VF with fontTools `instancer`, not with a FontLab master.
