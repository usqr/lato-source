# Windows images

`tools/windows/render.cs` made these images on 2026-12-02 from a build of
this pipeline, on Windows 11 25H2 (build 26200.9974). `gdi` is GDI and
`dw` is DirectWrite. Arial is the control. Refer to `docs/testing.md` for the
procedure.

The images are a record. They are not approved baselines, and no test compares
them.

## Comparison with v0.1.0 plus the `gasp` fix

v0.1.0 is the LatoVar build before the two fixes. Its images are in
`../windows-v0.1.0-gasp/`.

These fonts differ from v0.1.0 plus the `gasp` fix only in the x hints and in
`head`. The outlines and `gasp` are identical. The removal of the x hints
thus causes the differences below. `gasp` does not.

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
