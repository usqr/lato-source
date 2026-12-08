# Windows images

`tools/windows/render.cs` made these images on 2026-12-08 from the fonts of
commit `df5c49896`, on Windows 11 25H2 (build 26200.9974). The fonts were
installed for all users. Their SHA-256 values were:

| File | SHA-256 |
|---|---|
| `LatoVar[wght].ttf` | `e7ae85aa…cc1d56` |
| `LatoVar-Italic[wght].ttf` | `12bd9fff…a87b81` |
| `LatoVarLite[wght].ttf` | `eda66e99…94b8e1` |
| `LatoVarLite-Italic[wght].ttf` | `c5886635…0533f0` |

`gdi` is GDI and `dw` is DirectWrite. Arial is the control. Refer to
`docs/testing.md` for the procedure.

The images are a record. They are not approved baselines, and no test compares
them.

## Comparison with the images of commit `625b26bc2`

Commit `f0cadc43c` lets thin strokes keep their natural thickness below weight
300. Commit `df5c49896` makes the thin minimum exact at all ppems. The images of
commit `625b26bc2` came from the fonts before these two commits.

Change of the mean ink, LatoVar upright:

| Size | GDI grayscale 100 | GDI grayscale 200 | DW natsym 100 | DW natsym 200 |
|---|---|---|---|---|
| 9 px | −29% | −6% | −14% | −4% |
| 10 px | −25% | −3% | −13% | −2% |
| 11 px | −27% | −3% | −13% | −3% |
| 12 px | −27% | −3% | −14% | −3% |
| 13 px | −30% | −5% | −14% | −3% |
| 14 px | −26% | −2% | −13% | −2% |

The ink is the sum of (255 − gray value) to the right of the labels, in a band
of 20 px around each baseline.

A render between the two commits showed the effect of the fix alone:

- The fix changed only weights 100 and 200. At weights 300-900, the images
  were identical.
- In GDI grayscale, LatoVar at weight 100 lost 21% of the ink at 11 px and 22%
  at 13 px. The italic lost 18% at the two sizes. The other sizes did not
  change at weight 100.
- In DirectWrite natsym, weight 100 changed by 1% or less.

Thus the fix has the same effect on Windows as on FreeType and Android. The
11 px and 13 px values are now in line with the other sizes.

The DirectWrite gdiclassic and natsym images of Arial change from one run to
the next, by 127 to 10,471 pixels, with the same fonts. Thus the Arial
changes are not related to the font changes. The GDI images of Arial are
identical between runs.

### Cause of the 11 px and 13 px values

The prep calculates the stroke minimum as `RCVT(marker) * 64 / RCVT(scale) + 64`.
`RCVT[ ]` rounds each value to 1/64 pixel, and `DIV[ ]` truncates toward zero.
Before the fix, the scale was `-lightest * 64 // THIN_LOSS`. Thus the exact
quotient was −8, and a small rounding error could truncate it to −7.

- In LatoVar (marker −1705), the minimum at weight 100 was 57, not 56, at 86 of
  the ppems from 6 to 200. These ppems include 11 and 13. The thin strokes
  thus stayed thicker at these sizes.
- In LatoVar Lite (marker −2000), the integer model gave an exact quotient at
  all ppems. But in FreeType, the old Lite upright font at weight 100 and 16 px
  rendered the same as a font with a minimum of 57. Thus the model is not
  exact for all renderers.

The fix in `thin_scale()` sets the exact quotient to −8.5. This value is half a
unit from each integer, so the rounding errors cannot change the truncated
result. The minimum at weight 100 is now 56 at all ppems from 6 to 200, in all
styles. `tests/test_thin_minimum.py` and `tests/test_hinting.py` do a test of
this value.

The fix also moves each step of the minimum between weights 100 and 275 a
little earlier. At these weights, the minimum can be 1/64 pixel smaller than
before. The Android baselines changed by 366 to 1,001 pixels for this reason.

## Earlier comparison: commit `625b26bc2` with v0.1.0 plus the `gasp` fix

v0.1.0 is the LatoVar build before the two fixes. Its images are in
`../windows-v0.1.0-gasp/`.

The fonts of commit `625b26bc2` differ from v0.1.0 plus the `gasp` fix only in
the x hints and in `head`. The outlines and `gasp` are identical. The removal
of the x hints thus causes the differences below. `gasp` does not.

Change of the mean ink, LatoVar upright, GDI grayscale:

| Size | 100 | 200 | 300 | 400 | 900 |
|---|---|---|---|---|---|
| 9 px | −44% | −42% | −36% | −20% | +1% |
| 10 px | −46% | −41% | −33% | −14% | −13% |
| 11 px | −45% | −41% | −32% | −10% | −12% |
| 12 px | −44% | −39% | −27% | +1% | −8% |
| 14 px | −43% | −35% | −23% | +6% | 0% |

- The italic loses less: 23% at weight 100 and 13% at weight 300, at 12 px.
- In GDI ClearType, weights 400-900 are equal within 2% at all sizes from 9 to
  14 px. Upright weight 100 loses 9-11%.
- By eye, the text is paler but more even. With x hints, weights 100-300 have
  black stems next to almost invisible diagonals, and some letters become bold
  too early (for example `H` at weight 700 and 12 px).
- At 9 px in GDI grayscale, weights 100-200 are almost unreadable.
