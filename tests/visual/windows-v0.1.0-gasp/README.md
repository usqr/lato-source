# Windows images: gasp and x hints

`tools/windows/render.cs` made the images on 2026-12-02, on Windows 11 25H2 (build 26200.9974). Windows restarted
between the font sets, and the hashes of the installed fonts were correct.

| Set | Fonts | `gasp` up to 16 ppem | x hints | Images |
|---|---|---|---|---|
| A | v0.1.0, the build before the two fixes | 5 | yes | `control-v0.1.0/` (GDI grayscale only) |
| B | v0.1.0 with `finalize.add_gasp_gray` | 7 | yes | this folder |
| C | build of this pipeline | 7 | no | `../windows/` |

`compare-*.png` show A, B and C from top to bottom (LatoVar, 12 px, GDI
grayscale, 2x). Set A has the same LatoVar pixels as set B in the 20 images of
the other modes, thus the control has only the 4 changed images. Set C was
rendered again, and its LatoVar images are identical to `../windows/`.

## Results

- `gasp` (A to B): only the GDI grayscale images change. They go from 2 gray
  levels to 16 at all sizes from 9 to 14 px, in all four fonts.
- x hints (B to C): images change in all modes. The ink loss in GDI grayscale
  comes from the removal of the x hints, not from `gasp`.

Mean ink (0-255), GDI grayscale, 12 px. LatoVarLite is equal within 0.1.

| Style | Set | 100 | 200 | 300 | 400 | 900 |
|---|---|---|---|---|---|---|
| Upright | A | 21.5 | 20.9 | 21.0 | 22.1 | 36.0 |
| Upright | B | 13.5 | 13.6 | 14.4 | 16.3 | 29.7 |
| Upright | C | 7.6 | 8.3 | 10.5 | 16.4 | 27.4 |
| Italic | A | 21.0 | 20.5 | 20.8 | 21.8 | 35.0 |
| Italic | B | 9.0 | 9.3 | 11.0 | 14.6 | 26.8 |
| Italic | C | 7.0 | 7.6 | 9.6 | 14.8 | 26.5 |

In the compare images, B is uneven at weights 100-300: some stems are black
and the diagonals are almost invisible. C is paler but more even.

Four Arial DirectWrite images (`dw-gdiclassic` and `dw-natsym`) of set B
differ from sets A and C. Arial did not change, so this is a difference
between runs. The cause is not known.
