# Weighing the paint on a flat brush

A headless stroke can start with a measured quantity of fresh paint in milligrams. After the stroke, the agent can read how much base paint and donor paint remain on the brush, landed on the support or went onto the wiping cloth. Henry’s preferred loaded pull, dry tail and wet crossing reproduce byte for byte with the original inputs. [Matched swatches](../flat-oil-color-texture/oil-paint-swatch-sheet.png) · [Replay checks](evidence/weighed-replay-checks.json)

On the earlier normalized studies the measured RGB and amount strips reproduce in all seventeen cases per grid. The timed rest fields also reproduce at 1×, 2× and 4×. [1× controls](evidence/controls-1x.json) · [2× controls](evidence/controls-2x.json) · [4× controls](evidence/controls-4x.json)

## What the real flats establish

Jacques Grobert reported paint retained after dipping and paint released over four back-and-forth motions for six flagged polyamide flats. The liquid was an emulsion paint. The smaller brushes measured 50 × 15 mm across the bundle and the larger ones 80 × 19 mm. The tables identify bristle geometry and paint weights. The publication gives no numerical stroke length, brush speed, normal load or paint density for the release test. [Primary experiment, Tables I and II](https://patents.google.com/patent/US3344457A/en) · [Transcribed measurements](bench/grobert-flat-brushes.csv)

| 80 mm head | Pickup measured | Pickup predicted from smaller head | Released in four cycles | Release predicted given measured pickup |
| --- | ---: | ---: | ---: | ---: |
| D · trefoil | 8.00 g | 8.11 g | 5.10 g | 6.00 g |
| E · Greek cross | 10.00 g | 9.12 g | 6.30 g | 7.22 g |
| F · potent cross | 9.10 g | 10.13 g | 6.40 g | 7.28 g |

For this retrospective comparison the three small brushes supply the pickup per square millimetre of bundle cross section and the fraction released. Applying that relationship to the three large heads predicted pickup to 0.67 g mean absolute error. Reusing the small pickup gave 4.53 g error. Scaling by bundle area *and* bristle length gave 3.38 g error. D has trefoil filaments and its small comparator has circular filaments. B/E and C/F share filament shapes across sizes. Giving the simple release model the actual large-brush pickup still left a mean error of 0.90 g. This is a comparison among six reported heads from one patent. [Specified comparisons](bench/release-protocol.json) · [All predictions](evidence/flat-emulsion.json)

In the previous native release, a full 80 mm flat held 1.38 g under the assumed scale of 40 µm per depth unit, 1 mm per length unit and 1.2 mg/mm³ wet density. That put all three measured releases beyond its total initial inventory. The revised engine can take brush E's 10.00 g as an input. Over eight traversals of the same 240 mm strip at pressure 0.5, the old setup left 1.17 g and the revised one left 4.24 g. Across the six declared combinations of travel and pressure the revised result spans 0.47–7.00 g. The observed 6.30 g falls inside that interval. The experiment does not identify which simulated gesture corresponds to its real one. [Matched sensitivity runs and the previous-engine controls](evidence/flat-emulsion.json) · [Replayable 10 g example](evidence/flat-E-eight-traversals.json)

## Liquid released on successive strokes

Howard Oakley measured two size 12 round brushes after successive 100 mm strokes with tap water on cold-pressed watercolor paper. Digitizing the published mass-change graph gave cumulative losses of 165 mg for the synthetic brush and 590 mg for the sable. Reading the endpoints independently from the absolute-weight graph gave approximately 165 and 589 mg. The balance resolution was 1 mg. [Original method and both graphs](https://eclecticlight.co/2015/07/22/able-or-%C2%A2ynthetic-2-test-method/) · [Per-interval readings](evidence/water-per-stroke.csv)

An exponential release law fitted on the first four intervals predicted 33 mg over the synthetic brush’s next 12 intervals. The brush lost 83 mg. On the sable it predicted 207 mg over the next 22 intervals, against 348 mg measured. A constant per-stroke estimate from the same four early readings overshot both. The sustained release suggests measuring how paint held deeper in the bundle replenishes the tip on the target flat. These two histories concern water in round brushes. [Numerical comparison](evidence/water-discharge.json)

## Load and weigh a brush

From this directory, these commands inspect the paint immediately after loading and then after all eight traversals. The agent needs Python 3 and a C++ compiler for the first run.

```sh
python3 agent/paint.py weigh evidence/flat-E-eight-traversals.json --at 1
python3 agent/paint.py weigh evidence/flat-E-eight-traversals.json
```

Declare the material length in mm, the paint-height unit in µm, the two wet densities in mg/mm³ and optionally the clean internal capacity of each calibrated brush in mm³. A registered ground can supply the length and height units. A separate base-paint capacity weighing gives `(fully charged mg − tare mg) / wet density`. The current model treats that volume capacity as constant for the specified brush while composition changes. A real change of formulation can require a new capacity measurement.

```json
{
  "charge_calibration": {
    "mm_per_unit": 0.2,
    "paint_unit_um": 40,
    "base_density_mg_per_mm3": 1.25,
    "donor_density_mg_per_mm3": 1.48,
    "capacity_mm3": {"flat": 40}
  }
}
```

One agent action can supply `{"op":"load","brush":"flat","color":"#2847a4","mass_mg":13.5,"tracer":0.25}`. The tracer is the volume fraction of donor paint. With a partly loaded brush, `mass_mg` describes fresh paint entering on that action. `replace` first wipes the selected hairs according to their coverage. `topup` uses their available space. Both support a transverse range and feathering. For a wet mixture, the requested mass and its volume-weighted density determine the volume to distribute. The solver checks the representable dose before changing any compartment. A failed load and a retried request ID preserve the journal and paint inventory. The JSONL observer `{"op":"weigh"}` reads the current revision. [Headless implementation](agent/paint.py) · [Range, composition, fork and retry checks](bench/charge_controls.py)

## A held straight pull and crossing

The joined trial can freeze both a separately tared capacity and an independently established depth unit. It reports development-coupon mass error even when the depth comes from another measurement. The starting charge becomes a known input. Remaining brush paint, net deposited paint, the timed relief, width, depletion and donor paint on two consecutive landings remain predictions. The example uses a 50 mg manufactured capacity and a 13.5 mg two-paint dose on the straight pull. All three resolutions use the same development weighing and physical depth. [Example design](evidence/joined-trial/design.json) · [Public trial runner](../paint-physics/bench/trial_prediction.py) · [Three-grid checks](evidence/joined-trial/checks.json)

When a separate depth standard is unavailable, the development coupon can instead identify a native height scale if its predicted mass depends on that scale. A manufactured 40 µm case recovered 39.999999 µm in 25 trials. A fully unpressed brush gave no such information. The predictor detected the flat response and preserved the previous prediction. [Weighed-dose fit and negative control](evidence/depth-controls.json)

To test oil on primed canvas, the missing measurements are the charge of the conditioned artist's brush, its actual stroke poses and contact force, tared receiving masses, wet profiles with acquisition times and an independent donor measurement on both subsequent landings, all tied to the same batches and support. A wet density and a picture alone cannot identify this transfer. [Capture protocol](../paint-physics/Registered-capture.md)

## Reproduce the controls

The source comparisons use the project’s NumPy and Pillow research environment. Run these commands from the workspace root. The graph filenames identify the two original images on Oakley’s method page.

```sh
PY=work/paint-physics/analysis-env/bin/python
BENCH=outputs/flat-oil-charge/bench
"$PY" "$BENCH/physical_release.py" --flat
"$PY" "$BENCH/physical_release.py" --delta-plot work/paint-physics/oakley-brushgraph2.png --weight-plot work/paint-physics/oakley-brushgraph1.png
"$PY" "$BENCH/charge_controls.py"
"$PY" "$BENCH/measured_trial.py"
for scale in 1 2 4; do "$PY" "$BENCH/replay_controls.py" "$scale"; done
```
