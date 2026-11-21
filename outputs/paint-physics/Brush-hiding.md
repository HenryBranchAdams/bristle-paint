# What makes the ground disappear under repeated brush strokes?

In the prepared-canvas simulation, moving the flat sideways by up to 0.2 mm between coats put paint into the thin tracks left by earlier passes. After six recharged passes, this increased the 10th-percentile thickness from 51 to 79 µm. The average fell from 107 to 102 µm. A uniform slab at either mean would hide the backing by the chosen contrast criterion. The actual tracks left parts of the backing visible.

![One, six and nine brush passes over a dark cross on smooth and prepared supports. Brown maps show sites below the contrast criterion in the adjacent native detail.](evidence/brush-hiding/Black-cross.png)

Every panel shows the whole simulated stroke, the same central 5.5 × 1.1 mm window at native resolution, and a map of sites where the dark-to-light luminance ratio was below 0.98. That ratio compares two views of the same paint on different backings. A value of one means that changing the backing makes no difference to luminance. The number 0.98 is a comparison criterion. Detecting a cross by eye also depends on the observer, light and spatial scale.

## What the physical comparison establishes

Pfund and Hauk applied three zinc-oxide paints in linseed oil over a black cross on white-primed clapboard. They recorded the number of coats and the paint consumed when the cross disappeared. They also measured the same preparations wet in a glass wedge. Dividing the reported US liquid gallon by the spread area gives a length that can be compared across methods. For the panel, it is consumed volume divided by area. Dry film thickness and local brush-groove depths were unmeasured. [Pfund, printed pp. 679–680](https://zenodo.org/records/2331438/files/article.pdf)

| Zinc oxide in oil | Coats at visual hiding | Wet wedge endpoint | Panel consumption per area | Consumption per coat per area |
| --- | ---: | ---: | ---: | ---: |
| Heavily leaded | 6 | 159 µm | 181 µm | 30.2 µm |
| Less heavily leaded | 7 | 191 µm | 200 µm | 28.5 µm |
| Pure | 9 | 272 µm | 272 µm | 30.2 µm |

The wedge and panel differed by 0–14% of the wedge value across these preparations. The author identified both thin brush marks and rounding up to a whole coat as possible contributors. The published measurements cannot determine their individual shares, the threshold contrast ratio, or the actual handle paths.

For a separate test of optical response with measured local thickness, the engine now reads absorption and scattering per micrometre. The supplied neutral palette uses the two previously fitted Bruce dry coatings, 5B and 2D. Their frozen fits reproduced reserved dark/light ratios with RMS errors of 0.029 across nine readings and 0.0075 across five respectively. The older study already used these measurements. This check verifies their passage through the public physical-depth model. Their luminance coefficients do not identify hue, and the two dry coatings differ from the three wet zinc preparations. [Bruce, Table 2](https://nvlpubs.nist.gov/nistpubs/nbstechnologic/nbstechnologicpaperT306.pdf) · [Fit and specimen split](../flat-oil-contact-film/evidence/optical-lift/measured-hiding.json)

## Geometry, amount and optics on the same mark

A 3 mm flat pulled horizontally on a smooth control and on the rigid prepared-cotton proxy. Each coat received the same charge and pressure schedule. Set-coat controls waited 13 modeled open times, with resting flow disabled. The staggered sequence used transverse offsets of 0, +4, −4, +2, −2, +4, −4, +2 and −2 samples at 50 µm pitch. One neutral formulation, Bruce 2D, was used throughout. Assigning the model depth to a dry optical equivalent is a controlled assumption. The geometry and timing of the historical panel strokes are unknown.

| Prepared ground | Mean thickness | Thinnest tenth at or below | Ratio from summed dark and light signals | Sites below 0.98 |
| --- | ---: | ---: | ---: | ---: |
| First coat, both paths | 18.1 µm | 8.2 µm | 0.655 | 100% |
| Six coats, same path | 106.9 µm | 51.5 µm | 0.974 | 39.6% |
| Six coats, staggered | 101.9 µm | 78.7 µm | 0.987 | 20.3% |
| Nine coats, same path | 158.9 µm | 75.3 µm | 0.991 | 15.6% |
| Nine coats, staggered | 151.1 µm | 119.4 µm | 0.998 | 0.0% |

All sampled sites held paint after the first coat. In an additional calculation, both six-coat depth maps were rescaled to a mean of exactly 100 µm before rendering. The shares below 0.98 were still 44.9% and 23.0%. The shape of the deposit therefore contributes independently of its mean. The smooth control showed the same ordering. The prepared ground’s assumed primer and tooth still require registered physical measurements.

At 25 µm sampling, shifting the path also helped, but the absolute shares moved. At six coats, 40.3% and 24.8% of native sites fell below 0.98 for the same and staggered paths. Averaging each backing’s radiance over 50 µm squares before taking the ratio gave 45.2% and 23.2%. Nine staggered coats still left two sites below threshold out of 9,680 at fine sampling. Those sites disappeared at the coarser observation size. [Per-coat heights, thresholds, stocks and resolution controls](evidence/brush-hiding/comparison.json)

## A wet return from the same load

Three immediate passes tested the operating advice on workable paint. Using one charge throughout, the aligned return left a mean of 23.1 µm and a 10th percentile of 15.5 µm. The staggered return left 23.9 and 18.4 µm. With time to set between passes, the same single charge gave 40.9 and 19.3 µm aligned, or 40.5 and 31.4 µm staggered. The difference has a mechanical cause in the engine. The third aligned wet return picked up 295 native units, while the set control picked up zero. A sideways shift can fill thin places; repeated wet contact also takes paint back onto the brush.

## What the agent can measure

From the repository root, generate the replay and read the pigment-specific backing comparison. The study builder uses NumPy and Pillow. The painting commands use the normal headless engine.

```sh
python3 bench/brush_hiding.py --export staggered.json
python3 paint.py backings staggered.json cards.zip --crop 64 45 110 22 --film-palette outputs/paint-physics/evidence/brush-hiding/dry-neutral.json
```

A journal accepts the same observation through its read-only `backings` action. Put the palette JSON object in `film_palette` and choose `at` and `crop`. The response identifies the material gaps, mean thickness, backing visibility and threshold fraction. The ZIP contains both bare and painted cards, material and optical fields, the palette itself, and fingerprints for the film implementation and palette. The numerical fields use linear, diffuse light before rounding the preview to RGB8. At coat nine on the staggered prepared panel, computing from the two rounded previews would put 27 sites below threshold. The unquantized calculation gave zero with exactly the same previews.

The same physical palette works with `render --film-palette` for a live replay and `film` for a saved layer stack. The ground or charge calibration supplies `paint_unit_um`; a palette with coefficients per micrometre needs that scale. A physical palette defaults to diffuse fill and uses the saved surface light when present. Historical per-native-depth and nominal-drawdown palettes retain their replay conventions.

**Next physical test.** On the same sealed coupon and documented primed canvas, compare repeated paths with a small measured transverse offset. Keep a uniform wedge or measured drawdown from the same paint batch beside the stroke. Record local height and diffuse backing response through the thin tracks as well as brush mass before and after the wet returns. This would test whether filling the grooves explains actual hiding and how much paint a real loaded flat takes back.
