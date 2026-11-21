# Where a moving flat leaves paint as it lifts

An agent can now hold the opening pressure for part of a recorded release, then finish lifting on the original path. On the fourth filmed flick this put more paint into the bright body while retaining a broken ending. Holding pressure until forward travel stopped produced a brighter body again, but a short, blunt ending. The four films support giving the artist this control. They give mixed results for adopting one pressure curve across strokes. [Source footage](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4) · [Registered paths and their limitations](Flick-registration.md)

![Four filmed oil flicks at native sampling beside falling pressure, pressure held to the end of travel, a delayed release and an experimental bristle transfer.](evidence/pressed-flank/Film-split.png)

## A pressure edit an agent can replay

All arms started withdrawal with identical canvas paint, tracer fields and per-hair state for each mark. Position and rotation follow the registered gesture. The falling and delayed arms end with a 33.362 ms hover. The held arm uses the same time to lift in place. The delayed arm holds for half of the release interval and compresses the original pressure changes into the remaining half. The public fork reproduced the fourth crop byte for byte and the full replay through two untouched receiver strokes. The original crop before the added time still matches the preceding study for each mark. [Comparison data](evidence/pressed-flank/comparison.json) · [Public replay](evidence/pressed-flank/public-replay.json) · [Strict regression](evidence/pressed-flank/regression.json)

| Fourth flick | Filmed | Falling | Delayed | Held until travel stops |
| --- | ---: | ---: | ---: | ---: |
| Mean contrast in the filmed body | 1.025 | .429 | .693 | .815 |
| Broken tail, image pixels | 22 | 26 | 27 | 9 |
| Whole-region contrast RMS error | — | .402 | .334 | .373 |
| Net paint left during translation, native volume | — | 53.84 | 129.43 | 179.31 |
| Paint remaining on brush after lift | — | 1590.95 | 1515.36 | 1461.35 |
| Net paint left on next two clean prints | — | 99.95 / 90.95 | 91.84 / 85.92 | 86.31 / 81.37 |

Contrast is the camera RGB change projected along the observed paint-to-ground color difference, normalized to the sampled paint color. Delaying the release reduced whole-mark error on flicks 2 and 4 and increased it on 1 and 3. At native size the simulated bands still look like regularly spaced comb tracks. The film shows neighboring grooves merging into broader passages. Load, normal force, exact contact outline and the filmed ground are unknown. All four marks are now development cases.

Stopping horizontal travel at the start of the same fourth withdrawal reduced net transfer during that interval to 3.04 units at held pressure and 3.66 at falling pressure. A separate kernel trial let existing outer paint travel along the flank independently of the supply from inside each bristle. It also let a pressed hair keep some flank contact through peeling. Together they raised fourth-mark falling-pressure flank transfer from 4.81 to 19.19 units but barely changed whole-mark error (.402 to .400), and shortened the second mark’s broken tail from 44 to 36 pixels against 51 filmed. The recommended flat keeps its current transfer law. The study includes 128 one- and two-hair controls with reversed travel and finer sampling. Its largest whole-stroke paint or tagged-pigment ledger residual was below .00023 native volume units. [Transfer trial and control implementation](../../bench/pressed_flank.py)

In a separate physical plate-and-cavity experiment, the transferred fraction of a polyethylene oxide solution at 10 mm/s was about .21 for sliding and .37 for vertical separation. At 10 mm/s in both directions it was about .40. Weighting the two single-direction fractions by speed gives .29 for that condition. These approximate readings motivate recording sliding and opening separately during the oil experiment. The geometry and material do not supply a bristle transfer coefficient. The digitization records 15 marker centers and uses interpolation only between measured speeds. [Khandavalli and Rothstein, Fig. 12](https://people.umass.edu/jpr/pub_files/JNNFM2017v243p16_26.pdf) · [Digitized markers](../../bench/fixtures/khandavalli-2017-figure12.csv) · [Calculation](evidence/pressed-flank/mixed-bridge.json)

## What the delayed lift encounters on the canvas

![Two supports and four receiving conditions. Each panel includes the full gesture and the same ending patch enlarged twice with nearest-neighbor sampling.](evidence/pressed-flank/Coupon-lift.png)

Both rows use the fourth registered gesture, the delayed pressure curve, the same flat, pink paint, seed and view. The two bare pulls start at charges .86 and .20. Both overpaint pulls start at .86 over a tagged blue stripe made by the same donor gesture on that support. The fresh and set stripes have the same initial height field within .001 µm on each support. Resting flow is disabled throughout this matrix to isolate the receiving layer’s workability. The deposited donor can differ between the two supports. Each file records the true gaps, direct deposits, pigment depths, free-surface heights, residual backing contrast and both receiver prints. A second pair of neutral backings tests optical coverage with the same material fields. [Measurements and patch coordinates](evidence/pressed-flank/coupon-lift.json)

| Condition | Smooth / prepared, paint remaining on brush | Smooth / prepared, retained blue | Prepared body, backing contrast remaining | Prepared tail, final relief span |
| --- | ---: | ---: | ---: | ---: |
| Loaded | 1514.33 / 1515.36 | 0 / 0 | 5.2% | 54.7 µm |
| Light | 341.41 / 341.38 | 0 / 0 | 39.3% | 53.9 µm |
| Loaded over fresh blue | 1582.89 / 1582.76 | 47.48 / 46.75 | 5.1% | 53.9 µm |
| Loaded over set blue | 1512.14 / 1513.03 | 0 / 0 | 4.5% | 54.0 µm |

On both bare supports every sampled site in the loaded tail patch contained paint. It retained 39.7% of backing contrast on smooth ground and 41.9% on the prepared proxy. Their 5th–95th percentile free-surface spans were 3.3 and 54.7 µm. Farther downstream, the prepared ending still contained paint throughout and retained 85.1% of backing contrast. The loaded prepared body transmitted only 5.2%, yet the height correlation with bare relief at heavily obscuring sites was .79. These three reads distinguish continuous thin paint, body coverage, and a painted surface that follows the weave. The modeled primer, height conversion and indentation remain assumptions.

On prepared ground the loaded wet crossing put 25.03 and 11.48 blue units onto the next two clean prints. The set crossing put zero on both. In a separate lightly loaded wet crossing, delaying release increased blue remaining on the flat from 40.81 to 49.95 and raised blue in the second print from 5.05 to 6.40. The flank-law trial at the original timing changed retained blue by just .05 units, less than the .42-unit shift from doubling movement sampling. The timing effect is visible in material accounting and later landings. Its physical magnitude still needs a weighed comparison. [Light crossing and sampling controls](evidence/pressed-flank/comparison.json)

**Next comparison.** Register cross-sections across the loaded passage, including the positions of the wet bristle groups, local paint depth, and bare, firm and wet surface heights. Repeat the same lateral travel with steady pressure and with the measured release profile on smooth and documented primed coupons. Weigh the remaining brush charge and the two prints. This distinguishes a tuft that prints evenly spaced bands from a ground that makes an otherwise continuous film look striped. [Surface capture and registration](Registered-capture.md)

## Reproduce the fourth edit

In the benchmark Python environment, export the falling-pressure study and use the release duration reported by the exporter. The public edit changes action 2. Actions 3 and 4 print from the same brush without reloading.

```sh
python3 bench/pressed_flank.py --mark 4 --export /tmp/falling.json
python3 paint.py shape-lift /tmp/falling.json /tmp/delayed.json --at 2 --last-ms 183.49299999999948 --hold-fraction .5
python3 paint.py render /tmp/delayed.json /tmp/lift.png --at 2
python3 paint.py render /tmp/delayed.json /tmp/prints.png
python3 bench/pressed_flank_surface.py
python3 bench/mixed_bridge.py
python3 bench/pressed_flank.py /path/to/thurman.mp4
```
