# Paint at the sides of a crossing

Across ten photographed oil crossings with measurable red entry strokes, the simulated red track was already about 19% narrower than the photographed track before touching the blue. Giving the red flat a wider head while keeping its paint volume fixed cut the entry-width error in half on five comparison strokes. The same change helped the color carried beyond the stripe on four of those five. The width multiplier belongs to this replay family. Its relation to bristle spacing, roll and normal force on a particular physical brush remains open.

![Real oil before and after crossing, measurement strips, and the two simulated brushes](evidence/wet-rework/Scanned-flanks.png)

## Where the blue fades

The RealBrush archive supplies a separate blue-before image, an after image and annotated foreground and background masks. The authors describe manual image alignment. At the working resolution of 0.32 pixels per original scan pixel, a quarter-pixel translation is already 0.78 original pixel. We fitted a translation on textured blue away from the red passage and repeated the fit on two disjoint sections of that blue. Twelve of thirteen marks had at least 128 suitable pixels. Mark 27 had 91 and is reported separately. A manufactured quarter-pixel shift was recovered exactly on a known test image. [Acquisition method, section 6.2](https://gfx.cs.princeton.edu/pubs/Lu_2013_RPW/Lu_2013_RPW.pdf) · [Source images and masks](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php) · [Per-mark registration](evidence/wet-rework/scan-flanks.json)

At each overlapping cross-section, the green sampling strips start 0.075 nominal receiver widths outside the annotated red edges and extend to 0.275 widths. The gold strips span 0.45–0.65 widths outside the same edges. Each side and mark gets equal weight. On the 24 sides with split-registration checks the mean signed blue change was −0.123 in the green strips and +0.019 in the gold strips. The two independently fitted alignments and the original alignment each gave a mean green-strip loss within 0.001 of the pooled fit. On the untouched half, transferring the fitted shift actually raised mean absolute red-channel registration error from 0.040 to 0.045. The scans as supplied already line up well enough for this aggregate comparison.

Some physical red extends beyond its annotated silhouette. On average 35% of the green-strip samples gained more than 0.10 on the normalized red scale. At sites whose red change stayed within ±0.10, blue changed by only +0.007 across the 24 sides. The same test at ±0.05 and ±0.20 gives +0.008 and −0.001. At sites that gained more than 0.10 red, blue changed by −0.283 on average across the 21 sides with eligible sites. The scans constrain visible color and contact extent. They cannot supply the volume of a pressure-driven bead or distinguish masking by red, pickup and lateral motion at a specific pixel. [Signal definitions and sensitivity checks](evidence/wet-rework/flank-summary.json)

## Replay with the same dose on a wider flat

Count the fraction of a transverse line on which red rises by more than 0.10, measured in nominal brush widths. Use only marks with four or more input sections entirely off the blue and four or more overlapping sections. All ten paired marks use the same source grid and optical endpoints for both simulated versions. Before meeting blue, the physical and digital widths are 1.271 and 1.035. At the crossing they are 1.254 and 1.030. The difference persists across red thresholds of 0.05, 0.10 and 0.20. This is an apparent painted width that includes gaps between bristles. [Full width and centroid measurements](evidence/wet-rework/receiver-width.json)

Use the median entry-width ratio on five odd-numbered strokes to set one multiplier, 1.171. Apply it to the red brush in five even-numbered strokes, keeping the blue brush, red and blue starting pigment volumes, gesture, timing, angle, pressure, seed, surface, lighting and render scale fixed. The wider head holds more paint at full charge, so the trial loads it to 77.04% rather than giving it more red. The blue stripe before contact reproduces pixel for pixel. The split tests transfer of a setting between previously inspected marks. It is retrospective.

| Mean absolute error on the five comparison marks | Current flat | Wider flat |
| --- | ---: | ---: |
| Apparent red width on entry, nominal widths | 0.139 | 0.070 |
| Apparent red width within the crossing, nominal widths | 0.139 | 0.094 |
| Visible blue one-eighth to one width beyond the stripe | 0.212 | 0.206 |
| Visible blue one to two widths beyond the stripe | 0.213 | 0.202 |

Stroke 24 had worse width error at both stages. Stroke 18 had better width and worse far-blue error. The wider head is available as a replayable study, alongside the original. [All results and dose checks](evidence/wet-rework/matched-receiver.json) · [Wider mark 14](evidence/wet-rework/wide-receiver-14.json) · [Original mark 14](evidence/wet-rework/rework-crossing-14.json)

## Direct motion of wet paint

Two reference calculations now distinguish sliding under the bristles from squeezing paint out of their way. These run independently of production pickup and deposition.

- **Sliding.** Take the engine's wet blue stripe at crossing entry, then drive a conservative surface transport calculation with the measured-in-simulation tip paths and radii. Between one stationary wall and one moving wall the zero-pressure-gradient, no-slip Newtonian solution carries a uniform film at half the wall speed. The reference calculation reproduced a 0.15-cell pigment shift for a 0.30-cell motion in either direction. Airborne motion and a stationary head gave zero transport. In the saved 2× numerical crossing, this isolated mechanism shifted the blue centroid forward by 0.638 mm and gave zero change in the first millimetre ahead of the leading tip at mid-crossing. That region started with 136.5 µg of blue. Aging the undercoat before the trial gave zero relocated blue. Overlapping tip disks use a capped coverage estimate. The calculation freezes wetness over the short impulse and omits pickup, deposition, pressure flow and free-surface leveling. [Native trajectory and signed-mass results](evidence/wet-rework/sliding-film.json) · [Blade flow and experimental limits of a rigid-tool analogy](https://www.cambridge.org/core/journals/journal-of-fluid-mechanics/article/analysis-of-lowspeed-blade-coating-flows/11CE40D09DEA5E97C4BB23D04D54F0DC)
- **Normal squeeze.** Lower a rigid disk of 2.5 mm radius through a prescribed gap change from 60 to 40 µm in a uniform film. Incompressibility requires 0.39270 mm³ to leave the disk. The independent finite-volume calculation moved 0.38730, 0.39132 and 0.39236 mm³ at 1×, 2× and 4×. The volume lost inside equals the volume gained outside. At 4×, changing the assumed width over which the emerging film slows down from 0.3 to 1.2 mm changed peak ridge height from 312 to 110 µm while keeping expelled volume within 0.2% of the analytic target. Measuring total displacement alone cannot determine the ridge profile. A porous tuft, yield-stress paint and a deformable ground require their own contact and flow law. [Reference calculation and controls](../../bench/sliding_film.py) · [Radial and squeeze flows between disks](https://www.sciencedirect.com/science/article/pii/S0377025720301683)

Holding the fine-grid starting film and bristle trajectories fixed still gave a 28.3% relative L1 difference between the 1× and 4× signed redistribution maps after area aggregation. Changing only the trajectory sampling interval at 2× gave 1.6%. A production displacement law needs better spatial transport and a measurement of gap or excluded wet volume as the hairs enter, traverse and leave the stripe. Register snapshots while the tuft is over the blue, plus an untouched same-age coupon. In this numerical trial the head ends well past the donor, so observing ahead of the *final* handle position alone misses the event. [Signed maps](evidence/wet-rework/sliding-film-fields.npz) · [Physical capture procedure](Registered-capture.md)

From the repository root, use Python with NumPy and Pillow for the comparisons and add Matplotlib for the figure.

```sh
python3 bench/scan_flanks.py work/overnight/RealBrush.zip
python3 bench/receiver_width.py work/overnight/RealBrush.zip
python3 bench/matched_receiver.py work/overnight/RealBrush.zip
python3 bench/flank_report.py work/overnight/RealBrush.zip
python3 bench/sliding_film.py
python3 paint.py render outputs/paint-physics/evidence/wet-rework/wide-receiver-14.json wider.png
```
