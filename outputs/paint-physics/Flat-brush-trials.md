# Flat-brush force, wet film and a replayable physical trial

The same two flat brushes appear in experiments published two years apart. At a nominal 100 µm starting film, a simple model fitted to the first experiment predicted the second experiment’s mean wet thickness with a mean absolute error of 3.66 µm across ten conditions. Drag averaged 0.21 N absolute error. Predicting normal force from the same shear term gave 0.31 N error. A constant equal to the earlier brush’s mean gave 0.30 N. [Original 1979 experiment](https://doi.org/10.4011/shikizai1937.52.418) · [Original 1981 experiment](https://doi.org/10.4011/shikizai1937.54.61) · [All held-out predictions](evidence/flat-brush-trials/kuge-held-out.json)

![Measured and predicted film, drag and normal force on the same and shortened brushes](evidence/flat-brush-trials/Flat-brush-force.png)

## What the experiment measured

Kuge applied a measured dose of fluid to a 270 mm strip of 1000-grit-scuffed Mylar and spread it with a spatula. A reciprocator then drove a flat pig-bristle brush of known dimensions over the strip. The study read horizontal and vertical force on the third round trip. It weighed the coupon before coating and after brushing, and divided the difference by density and nominal painted area to estimate mean wet thickness. Consequently a mass reconstructed from that thickness is a second expression of the same weighing. Ridge height, brush reservoir mass and paint transferred to a fresh strip would each need another measurement. [1979 methods and tables 1–5](https://www.jstage.jst.go.jp/article/shikizai1937/52/8/52_418/_pdf)

The development set contains 19 means at 15 mm indentation from the 76 mm and 102 mm heads. Three unpigmented polyalkylene-glycol derivatives spanned 0.175–0.813 Pa·s at 15 °C. The later set contains 24 means from two calcium-carbonate-pigmented glycol formulations with measured Casson parameters, roughly 4% pigment by volume and sample temperature 24 ± 0.5 °C. The two long brushes were the same physical specimens. A sleeve reduced the 76 mm brush’s free length from 68 to 33 mm for six additional conditions. The two papers give three selected replicate measurements per condition, reported as rounded means. Repeat-level errors and covariances are unavailable. [1981 methods and tables 1–4](https://www.jstage.jst.go.jp/article/shikizai1937/54/2/54_61/_pdf) · [Transcribed condition means](sources/flat-brush-force/means.csv) · [Materials, contact geometry and PDF identities](sources/flat-brush-force/materials.json)

## Transfer to a different fluid

For each of the two long brushes, the development fit relates film thickness to viscosity and speed on a log scale. It fits each force component to the estimated shearing force, contact area × viscosity × speed / film thickness. Test predictions solve for the thickness and Casson apparent viscosity together. All force predictions use that predicted thickness. Only the diagnostic labeled `observed_film_diagnostic` uses a test observation as its input. Published rheometry covered 6.98–75.34 s⁻¹. Evaluating it at speed divided by mean film thickness extrapolates well beyond that range. This retrospective test was specified after inspecting the papers. The 1981 response data were excluded from coefficient estimation. [Scoring rule](bench/flat-force-protocol.json) · [Reproducible fit](bench/flat_brush_force.py)

| Held conditions | Prediction | Film MAE, µm | Drag MAE, N | Normal-force MAE, N |
| --- | --- | ---: | ---: | ---: |
| Same long brushes, 100 µm precoat, 10 tests | Earlier within-brush mean | 4.80 | 0.39 | 0.30 |
| | Coupled film and force | 3.66 | 0.21 | 0.31 |
| Same 76 mm brush, 20 or 60 µm precoat, 8 tests | Earlier within-brush mean | 18.13 | 0.37 | 0.23 |
| | Scale retained film in proportion to starting film | 5.95 | 2.08 | 1.33 |
| | Cap predicted film at the available amount | 7.80 | 0.55 | 0.39 |
| Shortened 76 mm brush, 6 tests | Earlier parent brush mean | 6.17 | 2.61 | 4.43 |
| | Parent brush fit with the shortened brush’s measured contact area | 2.72 | 2.90 | 4.18 |

The mean film bias on the 100 µm tests was −1.77 µm for the 76 mm head and +6.48 µm for the 102 mm head. On the thinnest coat, proportional retention produced three negative normal-force predictions. On the shortened brush, using its measured contact area still underpredicted normal force by roughly 4 N. These failures justify measuring bending resistance and starting load independently of deposit mass. The regressions are an offline benchmark. [Per-condition inputs, coefficients, results and failures](evidence/flat-brush-trials/kuge-held-out.json)

## Four successive real strokes from one load

Lu and colleagues' robot made four alternating 750 mm strokes on white paper from one dip with each of two 63 mm flat brushes. Figure 11 shows one coat. The common physical inputs are the stroke count, width, nominal travel and speed. For the headless comparison the flat follows these paths on white paper with a single full reservoir and the existing numerical pressure setting of 0.36. The robot specifies a 25 mm imposed displacement and a 30° brush pitch. Their equivalents in the native contact model are unknown. A separate entry normalization for each brush sets the average contrast in the first 10% of its first stroke to one. [Applicants’ setup and Figure 11](https://patents.google.com/patent/US20240197066A1/en) · [Fixed comparison protocol](bench/robot-depletion-protocol.json) · [Replayable four-stroke gesture](evidence/flat-brush-trials/robot-proxy-stroke.json)

![Relative contrast along four successive physical and simulated pulls](evidence/flat-brush-trials/Four-pull-depletion.png)

| Mean center-strip contrast over the whole mark | Pull 1 | Pull 2 | Pull 3 | Pull 4 |
| --- | ---: | ---: | ---: | ---: |
| Conventional flat in the printed photograph | 0.646 | 0.538 | 0.364 | 0.246 |
| HX3 flat in the printed photograph | 0.891 | 0.854 | 0.624 | 0.467 |
| Native flat with fixed loading and pressure | 0.794 | 0.114 | 0.026 | 0.008 |

The largest visual difference occurs when the brush lands again. Over the first tenth of pull four, the conventional and HX3 marks returned to 95% and 86% of their initial entry contrast. The native flat reached 1.4%. On the last three marks, repeating each photographed brush’s first profile gave lower mean absolute error than the native replay for both heads. The native brush had 13.0% of its starting paint left after the first stroke and 4.2% after the fourth. The applicants’ individual weight readings are unavailable, so these mass percentages can only describe the simulation. The figure provides a coverage comparison on glossy paper with a waterborne decorative paint. It leaves open whether starting charge, bristle storage, contact mechanics or optical readout accounts for the real difference.

The shaded bands span 27 choices of strip center, half-width and endpoints in the printed halftone. On the fourth conventional mark, that gives 0.231–0.276 mean contrast. On the HX3 mark it gives 0.458–0.515. These are registration sensitivities within one photograph. The nominal mm axis maps the printed endpoint separation to the programmed travel. Repeating the dry-tail and crossing with tared starting and remaining brush weights would isolate reservoir depletion on the artist’s actual flat. [All 160 measured bins](evidence/flat-brush-trials/robot-lane-profiles.csv) · [Errors and retained-load history](evidence/flat-brush-trials/robot-depletion.json)

## A joined test of the headless engine

The weighed-charge release adds an alternative to inferring the whole brush load from a normalized slider. A design can identify a separate reservoir weighing and use `mass_mg` in its recorded load actions. The native engine converts tared mass to a volume using the measured wet density. An independent depth conversion in `fixed_depth_um` keeps the development coupon’s discrepancy visible. Brush, base paint lot, specimen identities and densities travel with the frozen predictions. Starting paint on the brush is an input check. The returned brush and both receiving coupons test transfer. [Weighed example and three-resolution predictions](../flat-oil-charge/README.md) · [Design with independent reference IDs](../flat-oil-charge/evidence/joined-trial/design.json)

The calibration runner fits one native depth unit on a separately weighed development pull. With each candidate depth it replays the actual gesture because the depth scale also affects surface contact and the curvature of the wet film. The fitted length and depth then determine both projected relief and paint volume. Straight and crossing predictions are frozen in one ZIP before the held observations are read. The bundle identifies the engine and input hashes, brush and paint lots, ground scans, development specimens, held specimens, densities and native stroke revisions. [Prediction runner](bench/trial_prediction.py) · [Example design](evidence/flat-brush-trials/manufactured/design.json)

The held straight pull returns coupon mass, paint remaining on the brush, and above-ground thickness at the specified elapsed times. The score compares individual ridge samples at their line acquisition times and records samples whose time is unknown. A registered coverage mask can measure wet film above a declared detection threshold. Within a specified corridor along the handle path the scorer averages the painted area per millimetre of travel to obtain effective width and records the area of gaps. It reports the first distance bin beyond the specified start that meets the chosen gap fraction. The interval expresses the actual distance resolution. Partial bins retain their scored area and measured lower-bound width. A photograph of opaque-looking color alone cannot determine a wet-depth threshold. [Joined scorer](bench/trial_score.py) · [Example observations](evidence/flat-brush-trials/manufactured/observations.json)

One uninterrupted crossing replay supplies the donor and total paint on both subsequent landings. The two receiving regions start clean and occupy disjoint rectangles in the study. By default each is sampled at release. A landing can specify a later `read_revision` in the same timeline so that a measured map acquired during a rest can be compared at its actual clock. The manufactured test observes the first receiver 1.03 seconds after release, by which time the second stroke has landed. Two weighings can establish total gain. A separately measured donor fraction, a registered donor assay, or a single-source coupon can establish how much came from the original stripe. Missing observations remain available as unscored predictions. The original trial uses normalized loads. The weighed-charge design supplies measured milligrams at the same load actions and checks the mass returned on the brush after the pull. [Receiving-coupon evidence and measurement protocol](Registered-capture.md)

The manufactured control imposed 40 µm per native depth unit. The fit recovered 39.999998 µm. The scorer recovered an imposed 0.012 mg excess on the straight coupon and a 2.50 µm profile offset. A 0.60 mm sideways shift on the second receiving coupon preserved its donor mass and moved 34.18% of the normalized spatial distribution. The control also recovered the known six-bin width sequence of 0, 4, 4, 4, 0, 0 mm on different raster pitches. It retained a negative blank-corrected weighing and a missing donor measurement as distinct results. [Numerical controls](evidence/flat-brush-trials/manufactured/checks.json) · [Full scored trial](evidence/flat-brush-trials/manufactured/scored.json)

The same numerical trial can now be replayed at 1×, 2× and 4× with the original 1× calibration fixed. On the straight pull the predicted coupon mass changed from 0.631 to 0.622 mg between 1× and 4×. Donor mass on the first receiving coupon changed from 0.481 to 0.418 mg and on the second from 0.184 to 0.166 mg. After matching each coupon’s total donor and placing both on a common area grid, 5.46% and 3.86% of tagged paint respectively would have to move to reconcile their spatial distributions. This discrepancy is measurable independently of the three accepted color swatches. [Three-scale measurements and prediction identities](evidence/flat-brush-trials/held-grid-comparison.json) · [Artist’s three exact color replays](evidence/flat-brush-trials/artist-color-replay.json)

The separate A–F suite repeated its saved straight, pressure, turn, depletion, crossing and rest results, including the wet, skimmed, absent, wiped and set-donor controls. All 51 color and depth strips and the full timed-rest arrays reproduced against the previous run at their respective grids. The manufactured trial’s released command-line prediction ZIP and complete score also reproduced exactly. [1× controls](evidence/flat-brush-trials/gestures-1x.json) · [2× controls](evidence/flat-brush-trials/gestures-2x.json) · [4× controls](evidence/flat-brush-trials/gestures-4x.json) · [Public trial commands](evidence/flat-brush-trials/public-trial-checks.json)

### Run a trial

From the workspace root, the numerical tools use the existing research Python environment. Paths in a design or observation manifest resolve relative to that manifest. The following commands create a fresh frozen prediction and score it against the supplied numerical example.

```sh
PY=work/paint-physics/analysis-env/bin/python
BENCH=outputs/paint-physics/bench
TRIAL=outputs/paint-physics/evidence/flat-brush-trials/manufactured
"$PY" "$BENCH/trial_prediction.py" "$TRIAL/design.json" work/paint-physics/trial-prediction.zip
"$PY" "$BENCH/trial_score.py" work/paint-physics/trial-prediction.zip "$TRIAL/observations.json" work/paint-physics/trial-score.json
```

For a physical trial, supply calibrated wet densities, a tared development-coupon mass gain, the time-stamped loaded brush poses and the corresponding ground scan for each specimen. Coverage maps use aligned axes, the same physical extent, compatible cell edges, and a common zero at the upper-left edge. A coverage NPZ contains the sample, brush, paint and support identities, `basis="wet_height_above_threshold"`, `threshold_um`, `time_origin="end_of_stroke"`, `elapsed_s`, `origin_xy_mm`, `pitch_xy_mm`, `covered_fraction` and a boolean `valid` mask. Ridge bundles follow the established registered scan format. Equal raster pitches are the default. On a finer native grid, select `profile_sampling="cell_area_mean"` only if the reported scan values represent averages over the corresponding area. Physical uncertainty in density, balance, ground, optical detection and wet-profile timing remains part of interpreting the score. The numerical fit tolerance is only a root-solver tolerance. [Registered scan format](Registered-capture.md)

The artist-oil milestone still needs the weighed development pull, an independently weighed straight pull, line-timed wet profiles and a tagged crossing with assays of both receivers on the same documented primed canvas preparation. Kuge supplies a measured component comparison. Lu and colleagues’ four alternating robot stripes supply an additional single-load coverage reference on glossy paper. Their patent reports a balance procedure and publishes images. Individual balance readings are unavailable. [Four-stroke protocol and Figures 11–12](https://patents.google.com/patent/US20240197066A1/en)

### Three pulls from one weighed charge

Use `engine_release: "engine"` for new trials. Give each repeat its own bare scan and native study. Add a `successive_pulls` array to the existing design, alongside the development, straight and crossing specimens. Each run entry identifies its `sample_id`, `condition_id`, `support_id`, `study`, `ground_scan_id` and three `pulls`. Use the same condition and support IDs for physical repeats of a fixed loading and gesture condition. Keep prepared and smooth controls distinct.

Each pull supplies a distinct `sample_id`, the `release_revision`, a clean `coupon_xywh_mm`, the same `width` parameters as a straight pull, and `times_since_release_s`. Specify the coupon rectangle in study coordinates and the width ribbon's start and end in millimetres from the coupon's upper-left edge. Load the identified brush once before the first pull and record actual air intervals with `wait` actions. A release-only pull uses `[0]`. Later readings run separately from the original sequence, so the following pull still starts at its recorded time. The scorer checks that the net canvas gain matches the gain on the initially clean coupon.

The observation manifest takes the same `successive_pulls` array with the run identities and per-pull observations. Use the same keys as the existing straight observation for balance readings, returned brush mass, registered coverage and timed profile files. A missing reading remains unscored. The report gives sample counts, mean deposit and returned mass, their sample standard deviations within each physical condition, and mean prediction residuals for the available readings. Record instrument uncertainty separately. A single repeat supplies no estimate of between-specimen variation.

A held pull can also freeze a timed native contact trace. The comparison matches camera measurements of firm tip bounds to actual replay poses and carries normal and tangential force readings from the same clock. It reports pair offsets, disagreements about contact and span variation across repeats. The manufactured control recovers a 0.20 mm bound error and leaves a pre-stroke reading unpaired. [Timed observation format](Registered-capture.md#compare-timed-contact-and-force)

Run the manufactured control with the research Python environment. It freezes two rough coupons and one smooth control using doses in milligrams, follows the same brush through each series, recovers known offsets and confirms the prior prediction survives a rejected rerun. The fixture supplies synthetic balance readings and ground fields to exercise the scorer. [Test and example manifests](bench/successive_pull_checks.py)

```sh
python3 outputs/paint-physics/bench/successive_pull_checks.py
```
