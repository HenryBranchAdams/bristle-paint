# What an earlier lift changes

An agent can now replay a saved stroke with a softer lift. The edit starts releasing pressure a chosen number of brush widths before lift-off. On three reserved thick-oil marks from Princeton’s RealBrush archive, starting two widths back brought the pale fraction at the ending from **20.0% to 47.6%**, against **72.5%** in the scans. The real marks still have thinner, darker, more interrupted tracks. The middle of the rendered pull is too solid under both gestures. [Physical source](https://gfx.cs.princeton.edu/pubs/Lu_2013_RPW/index.php) · [Scores for each reserved stroke](evidence/lift-inputs/predict.json)

![Three native scan details with original and earlier lifts at the same image-space scale](evidence/lift-inputs/Reserved-lifts.png)

Each detail spans 104 × 104 original scan pixels, centered on the recorded end of the stroke. The digital patches use the same window. The scoring strip follows the marked spine across the central 80% of the development brush width. “Pale” counts samples below 12% of the contrast between the estimated pigment and ground. Photographing a light patch alone cannot distinguish thin blue paint from exposed ground.

| Thick-oil mark | Pale at ending, scan | Original gesture | Two-width lift |
| --- | ---: | ---: | ---: |
| 05 | 75.7% | 19.0% | 59.2% |
| 10 | 71.0% | 20.2% | 35.7% |
| 16 | 70.8% | 20.8% | 48.0% |

## Distinguishing lift from depletion

We tested three initial charges and three lift distances on four development strokes (00–03). The nine combinations used the same seed, brush, starting pigment, ground, lighting, path and duration. A single score averaged absolute errors for two quantities, normalized ground-to-paint contrast and pale fraction, across two regions, the middle half and final 9% of the stroke. At full charge the original gesture scored 0.215 and the two-width lift scored 0.122. Halving or quartering the charge with the original lift scored 0.217 and 0.226. The full charge and two-width lift won on development and were frozen for strokes 05, 10 and 16. These are further marks from the same sheet, with shared material and acquisition conditions. The old results for strokes 09, 12 and 15 also reproduced exactly under the original gesture. [Study design](../../bench/fixtures/lift-inputs.json) · [Development trials](evidence/lift-inputs/fit.json) · [Previously examined marks](evidence/lift-inputs/previous.json)

Near 95% of travel, the original replay still had all 29 bristles pressing on the surface in every reserved stroke. With the edited lift, the counts were 6, 15 and 9. On mark 05 the projected span of pressed hairs contracted from 1.14 to 0.53 nominal widths at that sample. At lift-off its tip reservoirs held 210 native volume units after the edit and 181 before it, from an initial 411. During the final 9% of *time* the tip deposits fell from 10.50 to 1.47 units. The separate peeling-sheet contribution fell from 6.86 to 1.14 units. These simulated inventories explain how a paler ending can coincide with more paint left on the brush. The scan supplies no corresponding mass or pressure measurement. [Bristle counts, projected widths and deposit channels](evidence/lift-inputs/predict.json)

On the three reserved strokes the mean absolute ending contrast error fell from 0.435 to 0.128. Middle-half samples were still 31.0% pale in the scans and 0.0% pale in both replays. With the edited lift on mark 05, the ending was 58.4%, 58.4% and 59.2% pale at 1×, 2× and 4×. The corresponding fractions of sampled sites carrying exactly zero simulated paint were 0.0%, 4.1% and 7.3%. Apparent coverage is more stable here than the fine material gaps. The next engineering test is to measure the width, continuity and contrast of individual tracks under controlled bristle contact, then check how those gaps survive grid refinement. [Three-scale replay](evidence/lift-inputs/scales.json)

## Replay and fork

From the repository root, recreate the published revision of mark 05 with one command. The control uses the full load. The revised study keeps it.

```sh
D=outputs/paint-physics/evidence/lift-inputs
python3 paint.py taper "$D/baseline.json" lift.json --at 2 --widths 2 --from-pressure .85
python3 paint.py render lift.json lift.png
```

The command caps the original pressure along the last contact run by remaining path distance. It inserts a timed pose wherever the cap crosses the original command. Position, rotation, lean, timing, earlier contacts and later actions are preserved. A final positive endpoint becomes a release. A distance-based lift requires some travel. In a live session, send the proposed stroke with `{"op":"taper","stroke":…,"widths":2,"from_pressure":0.85}`, then append the returned stroke to the desired fork. Preparing the edit leaves the journal at its current revision. [Original gesture](evidence/lift-inputs/baseline.json) · [Revised gesture](evidence/lift-inputs/revised.json)

The regression also forks a wet crossing before revision 10, edits the receiver’s lift, then makes two clean prints and wipes. Retrying the final operation and reopening the resulting journal reproduce the single-pass edited image. The receipt includes both prints’ recovered donor masses, total mass error, compiler and decoded-pixel comparisons for the accepted swatches. [Regression receipt](evidence/lift-inputs/regression.json)

## Physical calibration

RealBrush supplies the painted spine. It does not record this artist’s handle trajectory, contact load, force or pose through lift-off. The simulation treats the spine as a handle path and uses a nominal 48.66-scan-pixel flat. The earlier lift is an explicit gesture choice. Its pressure schedule has yet to be measured on a real loaded flat.

Zingrebe and colleagues registered a robot’s trajectory separately from the brush footprint. Their worked example gives 5.21 mm of mark width and 11.36 mm of lag. These measurements concern their brush and writing setup. A corresponding oil test should record the ferrule path, loaded footprint, surface force, tip tracks and remaining brush mass on the same pull, with slow and quick releases repeated on the documented primed surface. That would separate bristle lag, loss of contact, thin deposition and paint exhaustion in the physical mark. [Physical footprint experiment, figures 8 and 10](https://graphics.uni-konstanz.de/publikationen/Zingrebe2023RoboticWriting/paper.pdf)

The 2× clean-print mass readout was corrected after this study. Each cell occupies one quarter of a material square unit. The original gesture left 3.226 and 2.890 µg of donor on its two coupons. The softer lift left 3.693 and 2.853 µg. The first receipt reported four times these masses. The rendered marks, native inventory and mass ledger were already correct. [Area-integrated weighing and the turned receiver](Ferrule-turn.md)
