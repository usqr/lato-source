# Prototype: no hinting from weight 250 to below 350

A rejected experiment, kept as a record. The release fonts do not contain it.
`make.py` makes the prototype fonts from the fonts in `build/LatoVar/fonts/`.
The font files are not in this folder.

Two `cvt` values change with `wght` (`cvar`). `prep` disables the glyph
programs with `INSTCTRL` if the weight is in the range. Only `cvt `, `cvar`,
`prep` and `head` differ from the built fonts.

FreeType (12 px, 317 characters, four fonts): at weights 260, 300 and 340 the
glyphs are identical to unhinted glyphs. At weights 100, 200, 240, 360, 400
and 700 they are identical to the built fonts. The Android test was only for
the first prototype.

## Windows results

`tools/windows/render.cs` made `windows/*.png` on 2026-12-03, on Windows 11 25H2
(build 26200.9974). The baseline is the fonts of `df26e0bd4`, which differ from
those of `bf9affac1` only in `head`.

- Only weight 300 changes, in all six modes and at all sizes from 9 to 14 px.
  The other weights are identical to the baseline. Weights between 300 and
  400 have no Windows test.
- Four Arial images (DirectWrite ClearType) differ between Windows sessions.
  The cause is not known. Arial did not change.

Mean ink of LatoVar upright at 12 px (baseline to this prototype):

| Mode | 200 | 300 | 400 |
|---|---|---|---|
| GDI grayscale | 8.2 | 10.4 to 5.9 | 16.2 |
| DirectWrite natural symmetric | 10.9 | 13.6 to 9.2 | 19.6 |
| GDI ClearType | 13.3 | 15.5 to 15.0 | 21.7 |

**Defect: weight 300 is paler than weight 200** in GDI grayscale and DirectWrite
natural symmetric, upright and italic, at all sizes from 9 to 14 px. At 12 px
in GDI ClearType, weight 300 is darker than weight 200. Do not use this range
in the pipeline.

The first prototype (commit `052f99761`, no hinting below 350) kept the order
of the weights. But at 12 px, upright weight 100 lost 67% ink in GDI grayscale
and in DirectWrite natural symmetric.

`compare-12px-*.png` show the baseline above the prototype, for GDI grayscale,
GDI ClearType and DirectWrite natural symmetric.

## Decision (2026-12-03)

The pipeline does not get this switch. A second check confirmed the Windows
results above, and found the same defect in Android (API 35). Ink of the
upright text, in thousands:

| Size | 200 | 300, built fonts | 300, this prototype |
|---|---|---|---|
| 9 px | 56 | 70 | 42 |
| 12 px | 83 | 109 | 77 |
| 16 px | 126 | 173 | 141 |
| 28 px | 303 | 465 | 467 |

- At 14-24 px, weight 300 is darker than weight 200, but the order breaks in
  the axis (at 16 px, weight 260 is paler than weight 240). At 28 and 40 px
  the order is correct.
- In GDI monochrome, weight 300 is also paler than weight 200 at some sizes
  (LatoVar upright: 9, 12 and 13 px).
- With y hints, a thin horizontal stroke becomes one full pixel. This makes
  the text uneven, but it also gives most of the ink. The switch removes the two.
