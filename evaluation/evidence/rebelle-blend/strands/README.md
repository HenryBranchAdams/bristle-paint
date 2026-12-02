# Longitudinal streaks in wet Blend

The study prototype closes 58% and 74% of the one- and two-pixel contrast gaps on the southbound 65° crossing. It raises the visible footprint from 576 to 600 pixels against Rebelle’s 964. It passes the four registered dispersion guards. Two earlier crossings lose more than 0.30 points, and the independent 82° vendor captures are still pending. Use version 4 in the study overlay while the production comparisons continue to use v3. [Oil comparison #105](https://github.com/HenryBranchAdams/bristle-paint/issues/105) · [Measurements](measurements.json)

## Transfer

The prototype keeps the barrel-oriented contact, lateral steering and three reach distances of v3. It gives projected groups of hairs different grip strengths across travel. Their spacing and contrast diminish where the direction projects a narrower working edge. The leading part of the same contact gives a modest preference to take-up, and the grip increases where the mobile film is thin enough for the groups to move it forward on successive poses. All proposed withdrawals share the v3 budget for that pose on the current canvas. If a site would exceed its accessible mobile depth, all adjustments interpolate back toward the original withdrawals together. Every parcel carries its own mixture, age and tracer. [Study patch](prototype.diff)

Strong, uniform modulation across every angle raised the focal contrast to 16.90 and 22.14 and shrank the footprint to 448 pixels. Scaling the modulation by the projected separation of groups kept the registered scores and left 544 focal pixels. Increasing outer pickup and broadening the transverse fringe both reduced that focal area further. Prioritizing the thin film lifted the area to 590 pixels and raised aggregate donor-loss error by 6.59%. Giving the leading contact a small additional share brought the error inside the 3% allowance. The final prototype uses the original width and the same travel distances. [Probe settings and measurements](probes.csv)

The probe record uses `p` for the absolute barrel projection along travel and `s = max(0, (p − 0.48) / 0.52)` for group separation. The `u` and `v` coordinates are the site’s signed transverse and forward positions relative to the contact center, divided by the respective half-widths. The `m` and `t` terms are mobile and traction depth. Grip factors multiply the periodic grip before the withdrawal budget is normalized. Score and donor error changes are relative to v3. [Final study patch](prototype.diff) · [Final field hashes](measurements.json)

## Registered dispersion crossings

Each cell reports the same result against both separately timed Rebelle 8 Pro Trial 8.4.1 acquisitions. The four-case mean score rises 1.72 points on each repeat and every case stays within the 0.30-point loss limit. The scoring setup uses the native registered rectangle and a 12% visibility threshold. The bands column measures the reduction in crosswise band error against single-reach v3, using the previous forecast as the control. [Original captures and method](../README.md)

| Crossing | Receiving pixels, v3 → study / Rebelle | Score, v3 → study | Band error reduction |
| --- | ---: | ---: | ---: |
| North, 18°, 46% | 279 → 279 / 359 | 77.89 → 77.89 | 93.7% |
| South, 152°, 68% | 461 → 461 / 487 | 73.43 → 73.43 | 98.3% |
| North, 229°, 63% | 601 → 577 / 620 | 67.99 → 69.30 | 93.1% |
| South, 65°, 55% | 576 → 600 / 964 | 60.10 → 65.67 | 98.8% |

At 65°, overlap rises from 0.570 to 0.593 and the final RGB contrast rises from **2.48 and 4.91** to **7.76 and 12.92** against **11.60 and 15.73**. The unlit strip has distinct parallel pigment tracks. Eight pixels along travel, the coherent high-frequency pigment measure rises from 0.000 to 0.036 against 0.058. The Bristle height panel shows the same tracks and the finished image retains them. The prototype still tapers in a diagonal wedge and leaves less pigment across the width and far end than either vendor repeat. Both focal vendor bump fields encode every positive addition in this crop as 25. That field shows the extent of its relief and offers no finer vertical discrimination. [Matched unlit, height and finished crops](south-65-p55.png)

The four-case absolute projected donor-loss error rises from 203.17 to 207.89 on each repeat, or 2.32%. This is a pigment signal from normalized layer color. For simulated oil and tracer, the largest absolute before/after canvas volume difference among all eight archived crossings and both Bristle arms is `1.04e-7` native units, within the `0.001` tolerance. The recipe uses one tagged donor. [Material and score receipts](measurements.json)

## Earlier crossing set

The earlier four comparisons were used to evaluate v3 and first scored against this prototype after it was frozen. Unlit streak coherence improves on all four. At north 242°, the mark reaches more receiving pixels and the overlap drops from 0.565 to 0.481. The contact sheet shows more of its visible paint landing to the right of the reference. South 144° has a smaller score loss and a slightly worse two-pixel contrast gap. These observations limit adoption across angles. [North 242° crops](north-242-p52.png) · [Earlier scoring](measurements.json)

| Crossing | Score, v3 → study | Change |
| --- | ---: | ---: |
| North, 40°, 60% | 80.45 → 80.74 | +0.29 |
| South, 144°, 58% | 73.47 → 73.15 | −0.33 |
| North, 242°, 52% | 57.82 → 56.99 | −0.83 |
| South, 58°, 67% | 70.48 → 72.66 | +2.18 |

## Fresh angle

The unscored southbound 82°, 59% condition uses the same donor, 40 px factory Flat, 320 × 260 white canvas, 254 dpi, approximately seven-second donor rest and registered receiving rectangle. It was recorded before any vendor observation of this condition. Two cold replays agree on every saved field in both arms. Before vendor acquisition, the forecast measures unlit streak coherence across the entire registered rectangle, `0.0037 → 0.0372`, and a smaller receiving area, `699 → 654 px`. Scoring with the vendor mask requires two independently acquired vendor repeats. [Registered gesture](fresh-angle.json) · [Frozen native forecast](forecast.json)

The workspace supplied two paired sets of vendor exports. Henry's installed desktop and additional materials were unavailable. The existing manual and authoring lanes can evaluate Bristle work. The artist demonstration and physical flat tests supply qualitative comparisons under different gestures. They leave the matched wet-crossing acquisition open. [Registered physical evidence](../../../../outputs/paint-physics/Physical-validation.md) · [Authoring protocol](../../../authoring/README.md) · [Artist reference](https://community.wacom.com/en-cl/digital-vs-traditional-painting-with-daniel-ibanez/)

## Reproduce

From the repository root, use the native C++17 prerequisites, Python, NumPy and Pillow. Choose new output directories. The overlay starts at the integrated comparison baseline `3e42b325058755da70d37e4999ecc891d80b1f15`.

```sh
blend_overlay=work/blend-strand-engine
mkdir -p "$blend_overlay"
git archive 3e42b325058755da70d37e4999ecc891d80b1f15 engine | tar -x -C "$blend_overlay"
patch -p1 -d "$blend_overlay" < evaluation/evidence/rebelle-blend/strands/prototype.diff
python3 evaluation/rebelle_blend_strands.py work/blend-strand-study --engine-root "$blend_overlay"
cmp work/blend-strand-study/forecast.json evaluation/evidence/rebelle-blend/strands/forecast.json
cmp work/blend-strand-study/measurements.json evaluation/evidence/rebelle-blend/strands/measurements.json
```

Use `--forecast-only` with a new output directory to reproduce the fresh-angle prediction by itself. The study journals record `brush_blend.version: 4` and reopen through the overlay's `engine/paint.py`. Use the published `rebelle_blend.py` with and without `--engine-root "$blend_overlay"`, for both capture sets, to compare the v2 and v3 field hashes. All 160 hashes agreed on the recorded run. The overlay also reopened a previously saved integrated v3 journal with exact visible field hashes and rejected a v4 setup attributed to the integrated v3 build. [Blend runner](../../../rebelle_blend.py) · [Study runner](../../../rebelle_blend_strands.py)

For the 82° comparison, capture the registered gesture twice on independently initialized canvases and retain the actual build, settings, timing and receipts. Use the archive layout from the previous dispersion study. In `cases.json`, enter `cases.south-82-p59` with the registered `receiver` and `poses`. Under `repeats`, record the SHA-256 of `post-layer.png`, `post-finished.png`, `cross-layer.png` and `cross-finished.png` for runs `1` and `2`. Add both height EXRs to a run’s receipt if relief was captured. Under `timing`, record each run’s `acquired_utc` with its timezone and the `receipt_sha256` for its acquisition receipt. Store the named exports under `south-82-p59/run-1/` and `south-82-p59/run-2/` in `native.zip`. The scorer checks registration, distinct acquisition records and export integrity. The operator receipts establish the acquisition provenance. [Prior capture manifest](../dispersion/cases.json) · [82° registration](fresh-angle.json)

```sh
python3 evaluation/rebelle_blend_strands.py work/blend-82-comparison \
  --engine-root "$blend_overlay" --fresh-captures /path/to/vendor-pair
```

The scorer writes `fresh-comparison.json` when the reproduced build, recipe and both arms’ field hashes match the frozen forecast. It measures both arms on each repeat’s own newly visible paint mask, including unlit streak coherence and the signed finished contrast. It scores vendor repeatability in both directions and reports the existing absolute repeat-relative gates. The fresh-angle contrast guard requires a smaller absolute error at both one and two pixels on both repeats. A spacing without valid pixel pairs remains unevaluable. [Score and repeat-verification method](../../../score_oil_flat.py)
