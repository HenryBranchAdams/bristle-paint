# Where the flat leaves its loaded film

A faster-recovering tuft brought the length of the broken tail closer to three filmed flicks. Across the whole mark it made the contrast error larger on all three. Increasing the supply of paint to the tips mostly changed **what the brush printed next**. The recommended artist flat keeps its current recovery and feed settings.

## Replaying the visible motion

These are three neighboring marks in Nic Thurman’s demonstration. The camera shows a moving tuft. Its painted edge, the force on the handle, the real load, the ferrule roll and the relief of the support are unknown. Each replay starts from the same synthetic charge. The film supplies image-plane motion and a before/after color change. These repeatedly examined marks are development cases. [Source footage](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4)

![Six exposures from each flick with the detected distal tuft position and projected transverse direction](evidence/filmed-paths/Tuft-positions.png)

Each frame retains its native pixels. The cyan segment crosses the distal tuft at the estimated position. We fit the shaft direction through two slices of the moving warm-colored silhouette. The replay uses the distal position as a proxy for the commanded path. Each mark has its own approach, press and withdrawal times. The central estimate brings pressure to zero halfway between the final sweeping exposure and the next. The other trials use either bounding exposure. Repeated movie frames and the uncertainty of first contact limit the timing. The ferrule's transverse angle stays horizontal in the first control. A second control fixes it perpendicular to the shaft's projected direction during the press. Neither direction measures the actual contact line. [Coordinates, original frame numbers, threshold sensitivity and scores](evidence/filmed-paths/study.json)

| Flick | Filmed tail, px | Starter, px | Travel-dependent recovery, px | Whole-region contrast RMS, starter → trial | Filmed body contrast / starter |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 44 | 26 | 50 | .257 → .264 | .884 / .531 |
| 2 | 51 | 44 | 51 | .293 → .297 | .852 / .293 |
| 3 | 59 | 43 | 72 | .276 → .287 | .875 / .430 |

The table uses the midpoint release, horizontal flat and native paint optics throughout. The tail runs from the end of the last broad high-contrast band to the last row with three faint sites. A longer tail can reflect earlier loss of the broad band as well as a later tip. The evidence retains both endpoints and track widths. Rotating the flat according to the shaft projection reduced footprint overlap on every mark. Doubling movement sampling on the rotated recovery trial moved its tail endpoint separation by at most one pixel. Across all 42 replays, brush and canvas paint and tag balances through two more landings closed within 0.00024 native volume units.

![Photographed flicks and registered engine replays, with cropped native details enlarged twice](evidence/filmed-paths/Three-flicks.png)

The first column shows the finished source crops. On the third row the existing left-hand mark is excluded from scoring. The second column shows the horizontal starter. The third changes both orientation and the optical projection. The fourth varies recovery alone relative to the third. The score file also includes both optical views of every mechanical trial.

## Does the loaded body need more paint?

We tested a smaller question than inferring true thickness from the film. **Given the first flick’s existing optical model, how much simulated paint would it take to reach a modest green-channel target at each observed body pixel?** For each pixel, we start with its own before-frame background, subtract local background drift, allow two camera codes of error or the 99th percentile of the static-frame residual, whichever is larger, and cap the target at 85% of the available opaque contrast. We invert the diffuse finite-layer response and sum depth times cell area. The body mask uses 60% of the measured contrast scale. Pixels outside it impose zero demand. The forward response was checked against the engine’s finite-layer material and each inverted target was projected back to the camera channel. Directional lighting, spectral calibration and film thickness remain unknown. [Optical assumptions](Flick-optics.md) · [Budget, alternative thresholds and two-print quantities](evidence/filmed-paths/budget.json)

| Flick | Paint left anywhere on canvas | Paint in photographed body | Conditional target | Paint meeting target at its deposited site |
| --- | ---: | ---: | ---: | ---: |
| 1 | 58.44 | 36.68 | 32.97 | 22.78 |
| 2 | 46.76 | 28.34 | 49.66 | 19.03 |
| 3 | 55.29 | 32.03 | 32.98 | 18.67 |

All amounts are simulated native volume units. The last column credits each site up to its target. Surplus in a thick bristle track cannot brighten its neighbor. On the first mark there is sufficient material **inside the body alone** for this conditional test if redistributed. On the second even the whole mark falls short by 2.90 units at the central threshold. Its target spans 32.90–69.31 under the saved allowances. That change of sign and the unknown absolute optical strength prevent a physical mass diagnosis from the footage.

At equal charge (1,662.30 units), shortening the tip feed length from one brush width to a quarter increased net canvas paint on the first flick from 58.44 to 61.31. Credited paint rose only from 22.78 to 22.84. Mean body contrast rose from .531 to .533. The next two clean prints grew from 101.62 / 91.31 to 138.50 / 132.96. The two neighboring flicks likewise gained less than .005 in mean body contrast. A global feed increase carries a large cost elsewhere. Compare the width and position of the loaded tuft’s actual wet footprint during withdrawal, and calibrate the optical strength against a known-thickness drawdown before fitting a release rate.

## The same registered gesture on two grounds

The first path also drives a loaded red pull, a light red pull and red over fresh or set blue on both the smooth and prepared controls. The prepared ground is the documented rigid, nonabsorbing cotton-derived proxy. The brush, paint, charge, pressure and map registration are matched within each support pair. Resting flow is disabled across these eight coupons to hold initial wet and set geometry equal on each support. Red and blue use the artist configuration’s native optics. Recorded fields include direct bristle deposits, final bare area, crown/valley deposits, backing transmission, surface-height span, residual brush stock and two clean prints. [Matched fields and inventories](evidence/filmed-paths/budget.json) · [Surface provenance and artist setup](Prepared-canvas.md)

![Eight matched digital pulls over two supports, with the same tail detail below each view](evidence/filmed-paths/Matched-grounds.png)

| Simulated observation | Smooth | Prepared proxy |
| --- | ---: | ---: |
| True gaps in light tail patch | 59.4% | 44.3% |
| True gaps in loaded tail patch | 15.3% | 0.7% |
| Backing contrast retained in loaded tail patch | 99.9% | 99.6% |
| Backing contrast retained in loaded body patch | 14.6% | 15.8% |
| Loaded body height span, 5th–95th percentile | 4.7 µm | 49.2 µm |
| Brush stock after loaded pull | 1,601.93 | 1,603.87 |
| Blue delivered to next two prints after wet overpaint | .127 / .048 | .130 / .048 |
| Blue delivered after equal-height set overpaint | 0 / 0 | 0 / 0 |

The filled-in tail on the prepared proxy is nearly transparent. The loaded body hides most backing contrast while retaining much greater relief than the smooth body. Before altering the primer, register the real bare surface and both strokes at the same sites. Weigh the brush and panel, image the first uncovered film and measure wet height over crowns and valleys. Use matched diffuse and raking views. Repeat at fresh weave positions before assigning an effective tooth, uptake or deflection to the artist support. [Working-surface roadmap](Roadmap.md#the-prepared-canvas-is-part-of-the-contact-model)

## Replay

Run from the repository root with the benchmark Python environment (NumPy and Pillow) and FFmpeg. The reference rebuild verifies the movie digest. The export uses saved coordinates, embeds the prepared height map and includes the two clean receiver strokes. The native starter replay can be run without the movie.

```sh
python3 bench/filmed_paths.py --mark 1 --export /tmp/registered-flat.json
python3 paint.py render /tmp/registered-flat.json /tmp/first-flick.png --at 2
python3 paint.py render /tmp/registered-flat.json /tmp/flick-and-prints.png
python3 bench/filmed_paths.py /path/to/thurman.mp4
python3 bench/flick_budget.py /path/to/thurman.mp4
```

Select mark 2 or 3 to replay the other paths. The experimental travel rule runs in the benchmark kernel. Each saved row identifies the rule, endpoint timing, angle, sampling and optical view. [Replay gestures](evidence/filmed-paths/gestures.json) · [Path benchmark](../../bench/filmed_paths.py) · [Film budget and matched coupons](../../bench/flick_budget.py)
