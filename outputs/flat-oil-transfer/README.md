# Tracing an oil swipe one bristle at a time

The next headless release carries these per-bristle records onto measured ground. It distinguishes firm contact from immersion and tests the same pull on digitized cotton against two separate photographed linen marks. [Measured-ground engine, controls and replays](../flat-oil-ground/README.md)

The lighter Princeton swipe should fade to about 0.40 brush widths just beyond the donor stripe. The headless brush leaves 0.78. Its bristle records explain where the extra blue came from. Paint along the sides of the hairs supplies 79% of the donor deposited in the part of that swipe below the scan’s visibility threshold. The stronger swipe has a different pattern. Its faint outer deposits come almost entirely from hairs rooted at the edges of the tuft. The two patterns persist at 1×, 2× and 4×. [Matched photographs, replays and bristle shares](Bristles-after-pickup.png) · [Numerical results](evidence/current/summary.json) · [Princeton RealBrush](https://gfx.cs.princeton.edu/pubs/Lu_2013_RPW/index.php)

## Two receiving strokes

| Scanned swipe | Visible width in scan | Visible widths in engine at 1× / 2× / 4× | Hairs in contact at stripe exit | Source of simulated donor where the scan is faint, at 1× |
| --- | ---: | --- | ---: | --- |
| Weak, 08 | 0.403 | 0.781 / 0.785 / 0.784 | 270 of 270 | 73.4% from the middle three fifths of the ferrule span. The film on the bristle flanks contributes 78.7% across all five groups. |
| Strong, 04 | 0.736 | 0.788 / 0.792 / 0.791 | 190 of 190 | 99.8% from the outer two fifths. The flank film contributes 35.1% here and 88.7% where the scan shows blue. |

Width is the mean occupied transverse width in nominal brush widths. The figure uses the region from one eighth to one brush width beyond the original stripe, with visibility at 12% of source contrast. Attribution uses registered samples that were bare in both the scan and the reconstruction before the swipe. A faint sample can contain real paint. The photographic threshold measures appearance. The bristle shares come from gross simulated deposition at those locations, including paint that could subsequently move. Five groups span the ferrule from left to right, each covering one fifth of its width. A spanning pair contributes half to each print site. The footprint of the shared liquid film identifies where paint was printed and can draw paint from neighboring hairs. [Per-hair records for the weak swipe](evidence/current/transfers-08-1x.csv) · [Corresponding contact records](evidence/current/bristles-08-1x.csv) · [Registered weak-swipe fields](evidence/current/registered-08-1x.npz)

Across 48 replays, lowering the receiving pressure improved mean width error while slightly worsening the match to the color profile. Reducing both settings brought the weak mark to 0.541, still wider than the measured 0.403. It narrowed the strong one to 0.590 against 0.736. Reducing only the source load made the deposited source stripe look less like the photographed starting stripe. Width alone gives the wrong incentive here. The original reconstructed pressure and load remain the defaults for these comparisons. Actual tool, load, contact force, surface relief and donor thickness in the photographs are uncertain. The twelve scans have all informed earlier development. [All 48 trials with errors, time, ledger and render hashes](evidence/current/pressure-and-load.csv)

| Source load | Receiver pressure | Mean source appearance error | Mean downstream profile error | Mean absolute width error in brush widths |
| ---: | ---: | ---: | ---: | ---: |
| 0.85 | 0.85 | 0.068 | 0.159 | 0.173 |
| 0.85 | 0.50 | 0.068 | 0.163 | 0.092 |
| 0.30 | 0.85 | 0.174 | 0.228 | 0.108 |
| 0.30 | 0.50 | 0.174 | 0.249 | 0.135 |

Pressure is the peak of the normalized receiving gesture. Load is the fraction of brush capacity used to paint the donor stripe. Appearance errors are differences in binned, normalized optical contrast. Each trial has the same registration, brush sizes and gesture timing as its corresponding scan’s other trials.

## Can the brush carry narrow stripes?

A separate headless test marks alternating bands on the source brush with a passive tracer, paints a short donor swath, then sends a wiped receiving brush through its end and onto two clean areas. For each run the all-tagged, striped and complementary-tagged versions have identical rendered pixels and quantities of paint. Adding the two complementary tracer fields reproduces the all-tagged field within 0.0000021 engine depth units in every sampled window. This isolates the loss of detail in paint transfer from the color renderer. [Replayable striped gesture](evidence/current/stripe-transfer/striped-gesture.json) · [Registered donor profiles](evidence/current/stripe-transfer/Stripe-retention.png)

At 4×, eight initial bands retained 62% of the original transverse variation just past pickup and 76% on the second landing. Sixteen narrower bands retained 20% and 55%. Increasing native resolution from 2× to 4× changed the fine-band result immediately after pickup from 20.8% to 20.3%. A thin intervening coat at 1× reduced fine-band retention at the second landing from 54% to 33%. Retention is the standard deviation of the local tagged fraction, divided by the corresponding deviation on the original donor. It measures variation in composition. The second landing actually receives far less total paint. A physical donor printed in alternating bands would test how much of this attenuation belongs in the model. [Eight bands](evidence/current/stripe-transfer/8-bands-4x.json) · [Sixteen bands](evidence/current/stripe-transfer/16-bands-4x.json) · [Thin-coat control](evidence/current/stripe-transfer/16-bands-1x-skim.json)

## A stalled simulation clock

On the weak swipe with source load 0.30 and receiver pressure 0.85, one cell held about 10⁻²⁵ units of mobile depth. The previous solver reduced the entire canvas step to 7.33 × 10⁻²⁰ seconds. Adding this to the clock at 1.100227 seconds produced exactly the same floating-point time. The corrected replay reaches the end at 1.692629 simulated seconds in 1,434 flow steps, with 105 cell-level limits applied. [Previous clock trace](evidence/old-timestep.txt) · [Source for the previous kernel](evidence/trace-before-limiter-source.zip) · [Corrected trials](evidence/current/pressure-and-load.csv)

The native solver now scales all outgoing face fluxes of a draining cell together so they spend at most 95% of its available mobile paint in one step. Each shared face has one flux for both cells and carries the donor’s constituents. Other cells use their normal step. In an independent three-way draining test the tiny cell retained 5.0% and its neighbors received 19.0%, 28.5% and 47.5% of its original tag. The total volume closed to machine precision and the relative tag error was 9.3 × 10⁻⁹. An unrelated transfer advanced through the full step. Directional ripples, partial yield, bound layers and step refinement were also checked. Limiting outgoing flux in a draining cell has precedent in finite-volume water solvers. The oil model still needs measured time and height. [Native implementation](agent/src/ridge.hpp) · [Independent and manufactured controls](evidence/current/controls.json) · [Bollermann and colleagues](https://www.igpm.rwth-aachen.de/forschung/preprints/313)

## Tests through the headless tool

- In the slow filmed lift, the model still leaves a dark rim on all 29 measured sections. The physical brush shows a dark rim on 18. The quick physical lift and the simulated one have no qualifying dark sections among those measured. Bizarro’s slow mark is too faint to score with this rim test. [Latest section results](evidence/current/filmed-lifts.json) · [Matched reference images](../flat-oil-engine/Lift-comparison.png) · [MoMA footage](https://www.youtube.com/watch?v=r7sJ_WNiSrs&t=535s) · [Bizarro’s digital brush](https://brushes.bizar.ro/)
- With a thin intervening coat, the two clean receiving strokes gained 85.77 and 32.12 simulated donor units. Without the coat they gained 172.27 and 47.94. With the original heavier coat they gained 70.83 and 20.94. Wiping again, setting the donor, setting the overcoat, and omitting the donor each gave zero at both landing sites. [Every landing and control](evidence/current/two-landings.json)
- The steady pull, run-dry stroke, wet crossing and timed rest were rerun at all three resolutions. The pressure and turn traces were repeated at 1×. The four saved 1× release and rest images matched the preceding ridge version pixel for pixel. Small numerical changes remain in some checkpoints and coat transfers. At 60 seconds the 2× and 4× crossing contained 27,904.05 and 27,903.37 units, with sampled section peaks of 0.7044 and 0.7128. [1× comparison](evidence/current/regression-1x.json) · [2× comparison](evidence/current/regression-2x.json) · [4× comparison](evidence/current/regression-4x.json)
- Forking the same loaded brush and turning onto its edge earlier moved the narrowing point from x = 259 to x = 172. Both branches reproduced their own saved image and material fields after restart and export. Six studies without wet leveling retained their saved images and paint statistics. Artist preference is unrecorded. [Replay receipts](evidence/current/agent-replay.json)

## Replaying the same gesture at different sample rates

Two independent wet crossings exposed a timing problem. A brush following one smooth curve deposited blue in different cells depending on how many handle positions the recorder supplied. A new, optional headless command prepares positions on a common clock. It retains the timing of pressure release, brief contact, stops and corners, and inserts extra poses where the fitted path would exceed the gesture tolerances. Agents can apply it to a saved study or request a proposed stroke inside a journal. [Preparation code](agent/pose_clock.py) · [Results at three canvas resolutions](evidence/current/gesture-sampling/Gesture-sampling.png)

| Experiment | Original samples | Prepared at 120 Hz |
| --- | --- | --- |
| Regular curve, 240 inputs per second, compared with 3,840 | 8.57%, 8.93% and 9.11% difference in downstream donor at 1×, 2× and 4× | Zero at all three native resolutions. Each resolution also gave identical rendered pixels for 240, 480, 960, 1,920 and 3,840 inputs per second. |
| Earlier turn and varying speed, with timing jitter and every eleventh interior observation dropped | 5.35–6.79% difference over 12 combinations of input rate and resolution | 0.04–0.56%. The disagreement in the faint, four-count RGB edge fell from 1.51–2.66% to 0–0.22%. |
| Same 30 Hz piecewise-linear path, with each segment divided exactly in half | Identical image, material fields and paint ledger at each resolution | Identical on the same checks. |

The percentages sum the absolute cell-by-cell difference in donor paint and divide by the donor present in the downstream reference region. Each replay mode is compared with its own 3,840 Hz run on the same canvas grid. This measures repeatability. It takes a physical recording to test the correct spatial distribution. A sparsely sampled curve also carries less information. With 30 regularly spaced inputs per second there was still a 1.08–2.64% difference after preparation. [Ordinary 4× sweep](evidence/current/gesture-sampling/extended/sampling-4x.json) · [Prepared 4× sweep](evidence/current/gesture-sampling/clock120/sampling-4x.json) · [Independent irregular crossing](evidence/current/gesture-sampling/irregular-4x.json) · [All rates and grids](evidence/current/gesture-sampling/summary.json)

A 120 Hz clock converted the densely sampled regular crossing to 152 receiving poses, moving the handle by at most 0.0034 material units. The preparer bounds position difference to 0.02 material units, normalized pressure to 0.001, angle to 0.1° and lean to 0.002. A one-hour hold, a brief sub-frame pressure pulse, angle wrap and the 8,192-pose input limit have separate tests. The timed ridge-crossing study, pressure ramp, reversal and two clean landings reproduced their original images and paint ledgers. A separate rolling lift redistributed 0.45% of final canvas paint by the cell-difference measure. Rechecking the matched lift recordings gave 29 dark sections out of 29 in the slow simulated lift under either clock, against 18 in the footage. Both clocks and the physical quick lift gave zero qualifying dark rims on their measured sections. [Geometry, journal and film checks](evidence/current/gesture-sampling/clock-checks.json)

### A recorded artist’s hand motion

Bidgoli and colleagues published a 120 Hz recording of a brush and its paper holder. I projected the tracked handle origin into the plane defined by three holder markers. All 18 intervals with at least 25 consecutive valid frames were included, for 5,953 observed positions. Supplying all frames to the clock moved them by at most 0.00057 mm in this projection. Supplying every second, third or fourth frame and measuring the omitted positions gave 95th-percentile errors of 0.283, 0.421 and 0.635 mm. The original and prepared paths had essentially the same errors on those omitted frames. Replaying a sparse recording cannot recover the motion that the tracker missed. These values measure reconstruction of the tracked handle, including tracking noise. The tip offset, force, actual contact patch and correspondence to a mark on the scanned sheet remain undetermined. [Per-rate results and frame intervals](evidence/current/gesture-sampling/measured-motion.json) · [Authors’ motion data](https://github.com/manuelladron/ArtisticStyleRoboticPainting/blob/699b891446fd837d7711ee0fa8389d05fd26d68d/raw_data/Mocap_session_sample_01.csv) · [Bidgoli et al.](https://arxiv.org/pdf/2007.03647)

## Trace a stroke

Use Python 3.9+ and the included macOS arm64 kernel, or a C++17 compiler for a local build. Run the following commands in this directory. Existing journals are tied to their engine identity. A gesture JSON exported from an earlier engine can be replayed in this one.

```sh
python3 agent/paint.py trace evidence/current/rolling-lift-study.json lift.zip --at 6 --crop 382 68 42 57 --sample-ms 12
python3 agent/paint.py resample evidence/current/gesture-sampling/crossing-30hz.json prepared.json --hz 120
python3 agent/paint.py render agent/studies/ridge-crossing.json crossing.png
python3 agent/paint.py measure agent/studies/ridge-crossing.json crossing.zip
python3 agent/paint.py serve study.sqlite --study agent/studies/blank.json
```

An agent can send `{"op":"trace","at":6,"crop":[382,68,42,57],"sample_ms":12}` to a journal containing that stroke. The CLI and live journal replay its actual starting brush and canvas. Omit `at` to select the most recent stroke. A tracing request reads the saved history and returns the ZIP path. [Agent entry point](agent/paint.py) · [Ready-to-read sample archive](evidence/current/rolling-lift-trace.zip)

For a live gesture, send `{"op":"resample","hz":120,"stroke":{"op":"stroke","brush":"flat","points":[[0,20,30,0,90],[50,28,30,0.7,90],[180,80,32,0,60]]}}` to a journal with a brush named `flat`. The response contains the prepared stroke and the measured change to the input. Submit that returned stroke to a fork to compare its deposited paint with the original gesture.

| Archive entry | Meaning |
| --- | --- |
| `metadata.json` | Engine and revision identity, native crop and scale, time interval, field names, binary types, event counts and final paint ledger. |
| `transfers.bin` | Per-cell pickup, tip, flank, peeling sheet, inter-hair and shared-foot transfers in stroke time order. Each record contains time in ms, gross paint and tagged donor volume, native x and y, two hair indices, transfer kind and contact state. Exact byte order and record size are in metadata. |
| `hairs.npy`, `times.npy` | Entire brush sampled at the recorded stroke-relative times. Roots, native position and footprint radius, off-surface/pressed/bridge-only flag, and paint and tagged donor on the tip, belly, skin and in the pocket. The event crop preserves full-tuft snapshots. |
| `appearance.png` | Ordinary engine rendering of the selected crop immediately after the stroke. |

The public regression sums all six mechanisms into the ordinary stroke ledgers, checks exact full/crop agreement at a shared site, compares fork/restart event bytes, and checks a stroke wholly in the air. Its rolling lift recorded 2,603,158 transfers. The native kernel for this release is `b16b109e1451ca3c`. [Trace verification](evidence/current/trace-checks.json) · [Transfer schema](agent/src/transfer.hpp)

The benchmark scripts use NumPy, Pillow, the sibling studies and the original RealBrush archive verified by its SHA-256. For the factorial, run the four combinations with `--load` 0.30 or 0.85 and `--pressure` 0.50 or 0.85. For the resolution comparison run the traced pair at scales 1, 2 and 4.

```sh
python3 bench/flow_controls.py evidence/current/controls.json
python3 bench/check_trace.py evidence/current
python3 bench/recheck_strokes.py evidence/current --scale 4
python3 bench/public_controls.py evidence/current landings
python3 bench/public_controls.py evidence/current lift
python3 bench/public_controls.py evidence/current replay
python3 bench/swipes.py trials --marks 0 1 2 3 4 5 6 7 8 9 10 11 --load .85 --pressure .50
python3 bench/swipes.py evidence/current --marks 8 4 --scale 4 --trace
python3 bench/report.py trials
python3 bench/donor_stripes.py evidence/current/stripe-transfer --scale 4
python3 bench/donor_stripes.py evidence/current/stripe-transfer --scale 1 --thin-coat
python3 bench/donor_stripes.py evidence/current/stripe-transfer --figure
python3 bench/gesture_sampling.py evidence/current/gesture-sampling/extended --scale 4 --extended
python3 bench/gesture_sampling.py evidence/current/gesture-sampling/clock120 --scale 4 --extended --clock 120
python3 bench/irregular_clock.py evidence/current/gesture-sampling --scale 4
python3 bench/clock_controls.py evidence/current/gesture-sampling/clock-checks.json
python3 bench/sampling_report.py evidence/current/gesture-sampling
python3 bench/measured_motion.py ../../work/paint-physics/bidgoli-session01.csv evidence/current/gesture-sampling/measured-motion.json
```

For the sampling figure, run each of the three scale-dependent commands at 1, 2 and 4 before running `sampling_report.py`. The report uses Matplotlib.

The next physical comparison needs the donor before contact, the receiving footprint through the exit and the paint carried through two subsequent landings. Record the actual force, mass and wet height on the same documented ground. This would distinguish a wide contact patch, excessive transfer from the bristle flank and a thin film rendered too strongly. The physical scan reader accepts the bare and painted surfaces and returns registered profiles and volume. [Capture procedure and reader](../paint-physics/Registered-capture.md) · [Twelve measured surfaces and tint tests](../paint-physics/Pigment-and-surface.md) · [Progress across all work items](../paint-physics/Progress.md)
