# Wet ridge leveling in the headless flat brush

A subsequent release fixes a nearly empty cell that could stall a lighter-load gesture. It adds per-bristle transfer traces, repeats these benchmarks and compares source load and receiving pressure across twelve physical swipes. [Latest engine and evidence](../flat-oil-transfer/README.md)

The headless engine now moves deposited wet paint while the brush is working and after it lifts. On a straight pull, a ridge 12 mm from the start fell from 1.75 to 1.43 engine height units over a 60-second simulated rest. The same section in the earlier engine stayed at 2.00. Flow during the stroke accounts for the difference already present at release. The paint’s physical height scale and relaxation time still need measurements on a specified formulation. [Timed before and after](Native-ridge-leveling.png) · [Cross-sections](evidence/sections-flow-1x.csv)

## What the brush can do

The example charges a 15 mm flat with blue, pulls it 150 mm at 20 mm/s, wipes the brush, crosses the fresh deposit, and waits 60 seconds. It tags the original load so the material can be followed through the brush, canvas and wipe. A tag is a passive fraction by inventory and has no effect on color. The handle uses a dimensionless pressure and an in-plane angle. The modeled ground is generic paper. [Editable gesture](agent/studies/ridge-crossing.json)

From this directory, render the crossing, export its material at release and 60 seconds later, or open it as a journal for further brush actions.

```sh
python3 agent/paint.py render agent/studies/ridge-crossing.json crossing.png
python3 agent/paint.py measure agent/studies/ridge-crossing.json release.zip --at 4 --trace-ms 25
python3 agent/paint.py measure agent/studies/ridge-crossing.json rested.zip
python3 agent/paint.py serve study.sqlite --study agent/studies/ridge-crossing.json
```

The CLI takes JSON lines on standard input in a live session. For example, send `{"op":"measure"}` to inspect the current revision, or `{"op":"wait","seconds":10,"id":"next-rest"}` to advance it. Fork a saved journal with `python3 agent/paint.py fork study.sqlite 4 at-release.sqlite`. For the actual mark unfolding, use `render` with `--motion frames`. The timeline records simulated times at native steps so observation leaves the result reproducible. An existing journal keeps its engine version. An exported gesture can be replayed under the new version. Python and the included macOS arm64 library are sufficient for the agent. Other supported Unix platforms can build the library with a C++17 compiler. [CLI and journal](agent/paint.py) · [Measurement fields](agent/measurement.py)

The example enables `"leveling": {"capillary_rate": 0.003, "yield_threshold": 0.025}`. Both numbers are trial settings. Omitting the option reproduces six saved baseline renders and their paint ledgers. With leveling enabled, measurements expose total depth, mobile depth, bound depth, donor depth, bound donor depth, occupancy, support relief and RGB. The transfer ledger also reports donor supply, wipes, remaining brush inventory, and the most recent stroke’s donor pickup and deposition. Its cumulative face-flow counter counts each passage between neighboring cells. [Matched legacy checks and fork receipts](evidence/agent-replay.json)

## The model and its checks

The solver treats the surface as a horizontal thin film. The curvature of the total paint surface drives flow in two dimensions. The age-weighted mobile depth and the pressure gradient determine whether a cell face yields and how much paint traverses it. The finite-volume update transports color density, tracer, thin-film content and workability with the paint. It retains the contact provenance of the current pass. Bound material stays fixed. The first version pins a wet edge next to a dry cell. Canvas weave height, absorption and contact-line wetting do not yet enter the flow law. Aging uses the engine’s existing exponential workability model. A particular paint’s shear-dependent viscosity or recovery after working needs its own experiment. [Native implementation](agent/src/ridge.hpp) · [Independent two-dimensional reference](../paint-physics/bench/leveling_2d.py)

| Test | Result |
| --- | --- |
| Small ripple on a sealed film | At 80 cells the axial and oblique waves retained 37.73% and 37.29% of their amplitude. The small-amplitude analytical prediction is 36.79%. Both errors fell with grid refinement. Volume errors stayed below 2 × 10⁻¹⁵. |
| Partly yielding film carrying a tracer | Maximum depth and tracer differences from the independent solver were below 6 × 10⁻⁷ in engine units. A threshold above the driving stress arrested the ridge exactly. |
| Two coats of different ages | The test conserved total volume, tracer, optical density and thin-film inventory to within 7 × 10⁻⁹ relative error. Bound material and bound donor remained identical in every cell. Splitting a wait changed local depth by at most 8.6 × 10⁻⁶ in this test. |
| Straight pull and wiped crossing | The sampled peak on the crossing fell from 0.685 at release to 0.666 after 60 seconds at 1×. Across the canvas, 47,433 cells changed depth by more than 10⁻⁶. The occupied footprint remained fixed during rest. |
| Same 15 mm brush at 1×, 2× and 4× | After a 60-second rest, the crossing’s peak on the same sampled line was 0.666, 0.704 and 0.713. Total canvas inventories were 27,960.59, 27,904.05 and 27,903.37 engine units. Fine relief is still sensitive to sampling. |

The public replay checks also cover a pressure ramp, an edge turn and reversal, a no-reload pull, a wet crossing and a rest. An agent fork started from the same partially loaded brush, changed only its angle schedule, and reached half-width 87 pixels earlier. Both forks reproduced their final measurement and image after restart, crop, motion export and independent replay. Artist preference is still unrecorded. [Numerical controls](evidence/controls.json) · [1× stroke measurements](evidence/native-flow-1x.json) · [2× measurements](evidence/native-flow-2x.json) · [4× measurements](evidence/native-flow-4x.json) · [Earlier edge turn](evidence/earlier-edge.png) · [Original edge turn](evidence/original-edge.png)

The full public crossing was also measured after one 60-second wait and after waits of 10 and 50 seconds. The maximum difference at a cell was 0.000272 engine height units, compared with 0.330 of movement during the single wait. The two canvas totals agreed to 1.8 × 10⁻¹⁰ relative error. Each linked ZIP contains the registered image and material arrays from the indicated crop at native resolution. [Material at release](evidence/crossing-release-material.zip) · [Material after 60 seconds](evidence/crossing-60s-material.zip) · [Whole-canvas wait comparison](evidence/crossing-waits.json)

## Comparison to real marks

**The weak pickup mark is already too wide when the brush leaves.** On RealBrush mark 08 the visible swipe spans 0.40 nominal brush widths at the 12% contrast threshold. The earlier and moving-paint engines both give 0.78. The moving version still gives 0.78 after a minute. Of the simulated donor depth sampled between one-eighth and one brush width downstream, 31.4% was outside the scan’s visible boundary at release and 31.4% after the rest. This statistic weights the registered samples equally. The scan measures optical contrast and its faint edge could contain real paint. Contact, redeposition and thin-film appearance each remain candidates. These twelve scans have all been seen during development. [Two matched swipes](Pickup-comparison.png) · [Results for all twelve](evidence/scanned-smudges.json) · [RealBrush source](https://gfx.cs.princeton.edu/pubs/Lu_2013_RPW/index.php)

**How much can appearance alone explain?** I froze the simulated deposit and selected a single depth threshold from eleven scans, then used it to predict the twelfth scan’s visible samples. I repeated this for each mark. The comparison covers common, initially bare ground with the physical scan at or above 12% contrast counted as visible. On mark 08, 737 of 2,367 samples showed blue. The native renderer found every one and added 689. The independently selected depth threshold also found every one, with 510 extras. Averaging the false-visible rate and missed-visible rate equally, the mean error over twelve swipes fell from 15.35% to 13.33%. Four of the twelve marks got worse. The result supports measuring how thin deposits become visible and how much paint the moving brush places at the flanks. The fitted threshold is a diagnostic on these previously studied scans. It has no measured film thickness or pigment absorption coefficient. [Spatial map of matches and misses](Weak-swipe-diagnostic.png) · [Results for every mark](evidence/depth-visibility.json) · [Registered sample fields](evidence/weak-swipe-samples.npz)

**The real brush breaks its dark rim during a slow lift.** In the MoMA footage, the rim was at least ten percentage points darker than the film behind it in 18 of 29 sections. Both engine versions produced that rim in all 29. The quick filmed lift had a median rim contrast of −12.57 points, compared with −17.11 in the moving version. Bizarro’s digital brush gives a much lighter, broken tip in this gesture and controls its own orientation. [MoMA, earlier engine, moving paint and Bizarro](Lift-comparison.png) · [Section readings](evidence/filmed-lifts.json) · [Source footage](https://www.youtube.com/watch?v=r7sJ_WNiSrs&t=535s) · [Bizarro’s Brushes](https://brushes.bizar.ro/)

**A thin intermediate coat changes how much donor reaches the next two strokes.** Without an overcoat the receiving areas gained 172.27 and 47.95 tagged units of donor. With a coat applied at 2.25% of brush capacity they gained 85.99 and 32.26. With the 15% load they gained 72.42 and 21.30. Absent donor, set donor, aged overcoat and wiping again before landing all gave zero on both receivers. A physical crossing followed by two weighed clean landings would let us test the magnitudes. [Tagged inventories at each action](evidence/two-landings.json)

## Physical calibration

The conversion tool takes a lateral scale, above-ground film-depth scale, surface tension, plastic viscosity and yield stress from the same specimen. With horizontal unit length L and vertical unit depth H, the native rate is σH³/(3ηL⁴) and the threshold is τᵧL³/(σH²). The supplied arithmetic check gives the same ripple time, 32.08 seconds, in SI and native units for a synthetic example. Determining those coefficients for a real oil needs measured film volume, surface tension, rheology and time-stamped relief. Paper and primed canvas have separate uptake and height baselines. [Conversion tool](bench/material_units.py) · [Mass and volume scale](../paint-physics/bench/volume_scale.py) · [Physical capture and held-out trial plan](../paint-physics/Roadmap.md)

Bidgoli and colleagues make a separate motion reference available. An inspected capture has 7,160 frames at 120 Hz, with complete six-degree brush and paper-holder poses together on 5,993 frames. The separately inspected scan is 3,275 × 4,347 pixels. Registering intervals of the take to individual marks, locating the tip relative to the tracked rigid body and measuring contact force remain open. Their robotic setup used acrylic. These files can inform a motion test. They contain no oil-paint relief series. [Audited source files and hashes](evidence/motion-reference.json) · [Paper](https://arxiv.org/pdf/2007.03647) · [Authors’ pinned repository](https://github.com/manuelladron/ArtisticStyleRoboticPainting/tree/699b891446fd837d7711ee0fa8389d05fd26d68d)

## Reproduce the comparisons

Run these from this directory in the project's research Python environment. The control fixture uses a C++17 compiler. The stroke and comparison scripts use the existing adjacent measurement studies, their registered footage and original Princeton archive in the workspace.

```sh
python3 bench/material_units.py verify
python3 bench/native_controls.py evidence/controls.json
python3 bench/native_strokes.py evidence --scale 1 --mode legacy
python3 bench/native_strokes.py evidence --scale 1 --mode arrested
python3 bench/native_strokes.py evidence --scale 1 --mode flow
python3 bench/native_strokes.py evidence --scale 2 --mode flow
python3 bench/native_strokes.py evidence --scale 4 --mode flow
python3 bench/native_transfer.py evidence
python3 bench/depth_visibility.py evidence
python3 bench/agent_replay.py evidence
python3 bench/figures.py .
```

The native kernel for these results is `e0414e9c5341ebbc`. The original no-flow measurement build and the prior offline solver remain independently reproducible. [Baseline measurements](../paint-physics/README.md) · [Progress across the full goal](../paint-physics/Progress.md)
