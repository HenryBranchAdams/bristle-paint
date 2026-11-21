# Wet displacement and the end of a thick oil stroke

The new routing model removes most of the grid dependence in the bead immediately ahead of a moving flat. The same trial also reveals two remaining failures. Total local redistribution grows as the grid gets finer, and individual tracks stay wet and continuous too far into a lift. The new model is available as an explicit study setting.

![Original thick oil marks, details at lift and two registered renders](evidence/pressure-rim/Thick-oil-lifts.png)

The three marks come from the RealBrush authors’ thick-oil sheet, oil2. Stroke 09 narrows to a few tracks. Stroke 12 ends abruptly after turning, with gaps between the darkest tips. Stroke 15 loses contact and regains it in small patches. Both simulated flats keep a broad band of color to the end. Each box on the left corresponds to the unscaled scan patch beside it. The digital details occupy the same 104 × 104 source-pixel window. [Authors’ physical media archive](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php) · [Study settings](../../bench/fixtures/thick-oil-pulls.json) · [All three measured profiles](evidence/pressure-rim/thick-oil-pulls.json)

## How the brush moves wet paint

The earlier brush sent displaced paint along eight fixed directions. The new brush uses the same moving tip geometry, surface paint, pigment and initial inventory. A closing tip expels a depth of available wet paint. A local finite-volume solve distributes that material down a pressure potential, with no flow through the canvas boundary. Paint can collect where the hairs leave part of the surface open. A dry cell outside the tuft can receive a bead at its edge. It cannot conduct pressure to the next dry cell during that step.

In grid coordinates the equation is `−Δp + (open_fraction / length²) p = expelled_depth`. A 4 × 4 subcell sample estimates the open fraction under overlapping tips. The release length is one mean engaged-tip radius. The computational window extends five of those radii around the tuft. The pressure field orders face-to-face transfers. Each outgoing share carries the same fractions of volume, pigment and thin film, with older paint and the brush’s own recent deposits tracked separately. This potential has no measured pressure scale in Pa. The length and local flow resistance are engineering assumptions. [Solver](../../engine/src/pressure_rim.hpp) · [Material transport](../../engine/src/bristle.cpp)

A uniform pressed strip gives a check with an independent solution. The analytical fraction of expelled material landing within one release length is 0.632121. The solver gives 0.628374, 0.631168 and 0.631882 at successive doublings. A round press displaced the analytical 18.8496 native units at all three scales. At 4×, the eightfold angular component of the rim fell from 0.130261 to 0.000128. Moving the disk center off the grid axes gave 0.000263. Stationary contact, lift, closed walls, a dry edge and an aged film have separate controls. [Numerical and public replay regressions](evidence/pressure-rim/regression.json)

## The actual moving tuft

These are simulated gains at 294 ms in a 1 mm strip immediately ahead of the pressed tips. The measurement subtracts signed brush pickup and deposit in each cell. It integrates the actual fraction of the cell inside the observation strip. The earlier report used pixel centers. The underlying brush paths and wet starting fields match between versions.

| Numerical measure | 1× | 2× | 4× |
| --- | ---: | ---: | ---: |
| Earlier front bead, nL | 0.715 | 0.344 | 0.166 |
| Pressure-routed front bead, nL | 0.916 | 1.005 | 0.926 |
| Pressure-routed gain on side A, nL | 0.522 | 0.722 | 0.674 |
| Pressure-routed gain on side B, nL | 0.264 | 0.277 | 0.247 |
| Earlier positive redistribution over the whole crossing, mm³ | 0.0495 | 0.0551 | 0.0548 |
| Pressure-routed positive redistribution over the whole crossing, mm³ | 0.0356 | 0.0483 | 0.0634 |

The last row sums positive residuals at each render’s own resolution. Integrating signed transfers on a common 0.2 mm observation grid first gives **0.0356, 0.0386 and 0.0393 mm³** for pressure routing. The remaining difference from 2× to 4× is 1.9%. Earlier routing gives 0.0495, 0.0436 and 0.0378 mm³ on the same grid. Most of the native-resolution increase under pressure comes from local changes that cancel inside a coarser cell. A forward bead of the right numerical size still needs a measured wet profile beside a real flat. [1×](evidence/pressure-rim/crossing-1x.json) · [2×](evidence/pressure-rim/crossing-2x.json) · [4×](evidence/pressure-rim/crossing-4x.json)

An unguarded 1× wipe trial put 0.00034 µg of donor on the adjoining first coupon. We inserted 5 mm of bare ground between each pair of 15 mm coupons, keeping the original cells and translating the print paths with their coupons. The bench measures donor on both receiving surfaces before touchdown. Every measured guarded coupon started at zero. At 2× on the wider ground the corrected brush printed 3.12 and 2.83 µg, compared with 3.17 and 2.78 µg under the earlier routing. The maximum final mass-balance error across the guarded switches and grids was 0.00000105 mg. A–F ran at 1× on the cotton surface, including the two clean landings, wipe, absent/set donor and timed relief. At 2×, the untouched leveling-enabled stripe redistributed 0.02427 mm³ with either setting. Under moving bristles, the corresponding totals were 0.06288 and 0.05682 mm³. [Moving and resting wet paint](evidence/pressure-rim/leveling-2x.json) · [A–E](evidence/pressure-rim/gestures/1x/strokes.json) · [Set and absent controls](evidence/pressure-rim/gestures/1x/controls.json) · [Resting ridge](evidence/pressure-rim/gestures/1x/rest.json)

## Comparison with real oils

![Scanned oil alongside earlier and pressure-routed crossings with native detail](evidence/pressure-rim/Real-oil-crossing.png)

Across five previously examined red-over-blue marks, pressure routing reduced near and far visible-donor error from 0.193 to 0.190 and from 0.200 to 0.196. Brush-width error inside the wet stripe fell from 0.086 to 0.082 nominal widths. Entry-width error increased from 0.122 to 0.136. Mean adjacent-pixel contrast inside the red-only region fell from 15.17 to 13.13 RGB code values, against 4.93 measured. The native scan still has darker, more irregular tracks. [Optical and width scores](evidence/pressure-rim/scanned-oils.json) · [Native camera-grid comparison](evidence/pressure-rim/native-oil-detail.json)

The three thick-oil pulls at the top provide a separate transfer test. We used four earlier specimens on that sheet to estimate one image-space brush width and pigment color, then supplied only each further specimen’s spine to the engine. Stroke IDs, pressure schedule, load, ground, scoring window and pale threshold were fixed before running the three comparison marks. In the final 9% of travel, pale samples accounted for **59.7% on the physical strokes, 23.1% with squeeze off, 21.4% under the earlier routing and 19.8% under pressure routing**. In the central half of the strokes the corresponding figures were 17.9%, 2.5%, 0.03% and 0.00%. “Pale” means less than 12% of the development paint-to-ground contrast. A pale sample can be exposed ground or a thin deposit. The archive identifies thick oil and records the path. The exact brush, contact force, wet load, millimetre scale and lighting of these individual strokes are unknown.

Next, measure the contracting contact area, available tip paint and actual coverage during the last brush width. Use under-load and lift views of a documented flat to separate lost contact from failure to deposit a thin film. Keep these three specimens available as regressions and reserve further whole strokes for independent predictions after changing contact or release.

## Headless replay and cost

Add `"squeeze_routing":"pressure"` under `wet_rework` alongside `squeeze_depth` to use the solver. The default remains the previously selected brush behavior. On this arm64 Mac, three fresh-process runs of the 550 × 150, 13-action study took a median 0.86 s with the earlier routing and 1.22 s with pressure. Peak process RSS was 47.6 and 49.2 MiB respectively. These numbers apply to this coupon. A journal created by the preceding release retained its revision identity and reproduced all 67,500 pixels after a fork. [Cross-version replay](evidence/pressure-rim/previous-journal.json) [Inputs and timing runs](evidence/pressure-rim/cost.json)

```sh
D=outputs/paint-physics/evidence/pressure-rim
python3 paint.py render "$D/pressure/enabled.json" pressure-prints.png
python3 paint.py render "$D/rays/enabled.json" previous-prints.png
python3 paint.py render "$D/native-crossing-14.json" oil-crossing.png
python3 paint.py regress --strict-reference --output regression.json
```
