# A loaded brush crossing wet oil paint

This archived study preserves its original comparisons. The active oil reference shows the whole physical stroke and native scan detail. [Current engine comparison](../paint-physics/Live-squeeze.md)


Henry preferred the colors in the revised swatch sheet. That version is the color reference for the loaded pull, dry tail and wet crossing. His texture preferences are open. Both engine snapshots and the matched gestures are saved. [Artist feedback](evidence/artist-feedback.json) · [Matched swatches](oil-paint-swatch-sheet.png) · [Stroke files](studies/manifest.json)

## Inspect the color of the paint the brush carried

On the saved red-over-blue stroke, assign Winton Cobalt Blue Hue to the tagged donor and Winton Cadmium Red Deep Hue to the receiver. From this directory, export the ordinary stroke appearance, the two paint amounts and the predicted opaque mixture color in one measurement.

```sh
python3 agent/paint.py measure evidence/loaded-crossings/studies/14.json /tmp/loaded-oil-14.zip --opaque-pair CB CR
```

To reproduce the exact 2× measurement used for the illustrated example, use its saved gesture and the original camera crop in native pixels. The resulting ZIP includes both views. [2× study](../paint-physics/evidence/weighed-oil-mixtures/14-2x.study.json) · [Reference ZIP](../paint-physics/evidence/weighed-oil-mixtures/14-2x.material.zip)

```sh
python3 agent/paint.py measure ../paint-physics/evidence/weighed-oil-mixtures/14-2x.study.json /tmp/loaded-oil-14-2x.zip --crop 48 48 512 704 --opaque-pair CB CR
```

In a live session, send `{"op":"measure","opaque_pair":["CB","CR"]}` at the revision to inspect. The measured palette also includes burnt umber (`BU`), cadmium yellow pale hue (`CY`) and titanium white (`TW`). The first code identifies donor material. Each occupied cell in `opaque_mixture.png` shows the color of its two oils premixed at opaque thickness under D65 daylight. `appearance.png` shows the usual rendered stroke, and `occupied.npy` identifies the footprint. The default swatches reproduced byte for byte. Across 24 recipes reserved for evaluation in the same published study, the mean color error fell from 11.77 to 3.39 ΔE₀₀. Thin wet films and layer order need separate calibration. [Measured and predicted colors](../paint-physics/evidence/weighed-oil-mixtures/Weighed-red-and-blue.png) · [Method and limitations](../paint-physics/Pigment-and-surface.md) · [Replay and journal checks](../paint-physics/evidence/weighed-oil-mixtures/public-checks.json)

## Thirteen reserved physical crossings

Princeton’s RealBrush collection includes scans of a loaded red stroke crossing wet blue oil paint. Its oil-smear manifest lists 21 pairs. Eight have a final scan alone. Thirteen also have a scan of the blue donor before contact. I used the first group to set two brush widths and two starting colors, froze the settings, then replayed every pair in the second group. The path and endpoints are hand annotations from the authors. They supply the geometry. Pressure, timing, starting load and the procedural support are assumptions shared by both engines. The experiment tests visible width, depletion and carried color in image coordinates. [Scans and paper](https://gfx.cs.princeton.edu/pubs/Lu_2013_RPW/index.php) · [Frozen protocol](bench/loaded-crossings.json) · [Development fit](evidence/loaded-crossings/development-fit.json)

The thirteen donor paths each have an arc length within 5% of their endpoint distance. At 2× the measured marks occupy an average of 115 source-image pixels across their middle sections. The earlier engine gives 98 pixels and the revised engine gives 99. In the last fifth of the pull, the photograph exposes the ground in 4.3% of the central strip, against 8.1% and 7.5% respectively. The source supplies a common acquisition format but no physical pixel calibration or ferrule measurement for these strokes. [Per-mark measurements](evidence/loaded-crossings/marks.csv)

The color measurement gives the paper and unmixed red a score of zero and the blue donor a score of one. A location qualifies for comparison only where the photographed donor mask, the separate before image and the simulated donor deposits all leave the ground clear. The near window spans 0.125–1 nominal receiver widths past the blue stripe, and the next window spans 1–2 widths. Each pictured stroke has equal weight. The figures below use the common 2× render, reduced to one shared camera grid. [Registered photographs, native replays and Bizarro](evidence/loaded-crossings/Loaded-oil-crossing.png) · [Scoring and grid controls](evidence/loaded-crossings/summary.json)

| Measure | Scanned oil | Earlier engine | Preferred colors |
| --- | ---: | ---: | ---: |
| Mean blue signal, near window | 0.400 | 0.340 | 0.249 |
| Mean blue signal, next window | 0.333 | 0.294 | 0.155 |
| Mean color difference across two points 0.062 brush widths apart, near window | 0.071 | 0.076 | 0.138 |
| Mean absolute error at registered samples, near window | — | 0.204 | 0.220 |

The revised engine gives lower near-window error on four of thirteen marks. Across the same region a simulated red stroke on a clean surface averages about 0.001 under the revised measurement. In the photographs, unmixed incoming red averages 0.027. Changing the clean-before cutoff from 0.02 to 0.08 changes the mean photographed signal by less than 0.001. The common near window retains 89–100% of eligible locations. The blue score is an optical measurement. A separate material tracer measures simulated donor volume and remains zero in the donor-free controls.

## What produces the difference

Two additional 2× runs exchange only the native coating function. At fixed earlier transport the revised color calculation changes mean visible blue from 0.340 to 0.263. With the earlier color calculation, changing transport moves it from 0.340 to 0.293 and raises transverse variation from 0.076 to 0.126. Applying both changes gives 0.249 and 0.138. Each optical swap preserves every sampled material field and the complete brush and canvas ledgers. These runs explain the already inspected comparison. [Four combinations and material checks](evidence/loaded-crossings/factorial.json) · [Reproducible controls](bench/loaded_controls.py)

The engineering target is a stronger, more continuous visible band of blue past the crossing while retaining the preferred colors of the loaded passage. Measure red and blue films separately and as known mixtures, then measure actual donor mass or concentration beyond the crossing. Those measurements can distinguish weak transfer from a donor deposit that the renderer makes look too red. Synchronized force, mass, wet height and the two subsequent physical landings require a new capture. [Registered capture procedure](../paint-physics/Registered-capture.md)

## Six repeatable gestures at three scales

On the scanned cotton ground both releases completed the steady pull, pressure ramp and lift, reversal, dry pull, crossing through two landings, and timed rest at 1×, 2× and 4×. In the revised engine the final 15 mm of the dry pull received about 10.5–10.7% as much paint as the first 15 mm. A freshly wiped brush picked up donor from a wet stripe and printed on both following coupons, including through a thin intervening coat. An absent donor, a wipe after crossing or a 900 s wait before crossing gave zero donor on either coupon. The ordinary second landing printed 8.31% less donor on the coarse grid than on the fine one, against 8.50% in the preceding release. The 4× root-mean-square wet-surface slope decreased from 0.557 to 0.391 at 10 s and 0.356 at 60 s. These are numerical checks on measured textile geometry with assumed paint and time scales. The photographed oil comparisons above use the swatch settings and a different ground. [Both release series and ledger checks](evidence/roadmap/summary.json) · [Recorded gestures](bench/roadmap.py)

## Replay

The optional named-paint readout passed the same six-gesture cotton suite at 1×, 2× and 4×. At each scale, seventeen simulations exported a full-width strip with and without the readout. Every pre-existing field in those strips matched byte for byte. The full numerical records and timed rest arrays matched the earlier run at each scale. The tests include both receiving landings after each of the wet, skim, absent-donor, wipe and set-donor crossings. All 25 ordered choices from the five-paint palette also matched an independent integration at every lookup node, with at most one RGB code of error between nodes. [1× controls](../paint-physics/evidence/weighed-oil-mixtures/replay-controls-1x.json) · [2× controls](../paint-physics/evidence/weighed-oil-mixtures/replay-controls-2x.json) · [4× controls](../paint-physics/evidence/weighed-oil-mixtures/replay-controls-4x.json) · [Palette and exact illustrated replay](../paint-physics/evidence/weighed-oil-mixtures/public-checks.json)

The public CLI accepts the exported studies. All three prespecified examples replayed in a fresh process and matched every saved 2× RGB sample after the same crop and reduction. The example uses the reserved pair shown in the figure. [Replay checks](evidence/loaded-crossings/public-replay.json)

```sh
python3 agent/paint.py render evidence/loaded-crossings/studies/14.json /tmp/loaded-oil-14.png
```

The benchmark Python environment needs NumPy and Pillow. Plotting uses Matplotlib. Run the reference calibration and registration before the two release replays. The four-fold run evaluates the three examples named in the protocol. The Bizarro driver uses the pinned WebGPU renderer, the same nominal widths, seed, colors and paths sampled at 60 Hz, and its own brush dynamics.

```sh
python bench/loaded_reference.py fit
python bench/loaded_reference.py reference
python bench/loaded_replay.py before --scales 1 2 4
python bench/loaded_replay.py after --scales 1 2 4
python bench/loaded_results.py
python bench/loaded_controls.py color-only
python bench/loaded_controls.py transfer-only
python bench/loaded_factorial.py
python bench/loaded_bizarro.py prepare
python bench/loaded_bizarro.py render
python bench/loaded_figure.py
python bench/roadmap.py --scales 1 2 4
python bench/roadmap_summary.py
python bench/opaque_crossings.py
python bench/opaque_public.py
python bench/opaque_controls.py 1
python bench/opaque_controls.py 2
python bench/opaque_controls.py 4
```
