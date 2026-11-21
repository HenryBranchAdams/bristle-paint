# Paint delivery and the cost of a painting session

## How the field test changes development priorities

The independent field test made *The Last Cup of Light*, a 416-stroke still life, through 668 journal actions on runtime `4d6904f`. The tester exercised all 22 public commands, reported pickup on 390 strokes, and reproduced the finished image and final material statistics on byte-exact upstream source. Their default regression suite passed. Their strongest visual criticisms were repeated parallel tracks, similar end deposits, and light strokes that fade while the belly still holds paint. The report also distinguishes isolated highlight placement and the softness of a painted transition, both of which can depend on the artist's choices. These are findings from the supplied field report. The still-life journal was outside this checkpoint's inputs.

Keep form-following procedural planning in the artist's workflow. Use the resulting native actions to test mechanics with the paths frozen. At a painting milestone, inspect the completed image to choose a passage, then compare that passage and a simpler material control at the same brush and material scale. For opacity questions, compare film amount and backing contrast beside the rendered mark.

## Do individual bristles need to follow the ground?

The recommended flat applies a shared lateral response within a wet bundle. In this trial, a contacting hair can also see the slope across its own footprint. Four alternatives use a shared average of local slopes, each hair's local firm slope, its wet-surface slope, or a firm-slope response reduced where wet paint supports the tip. Each starts with the same path, charge, pressure, seed, support and optics. Two pulls continue from the same load. The smooth control and the mirrored relief distinguish slope effects from the shape of the gesture. These variants run only in the experiment harness.

![Fourth filmed oil flick and three replays. Native samples from the body are enlarged below each whole stroke.](evidence/local-relief/Filmed-lift.png)

On the prepared ground, steering from the local firm slope changed each contacting tip's path by 0.113 mm RMS after subtracting common tuft motion. Mirroring the ground gave 0.111 mm. The smooth control gave less than 0.001 mm. For pairs of adjacent tips that overlapped in both runs, the RMS change in lateral spacing was 0.047 mm. The path effect persisted with pressure transport sampled every 25 and 12.5 µm.

| First pull on prepared ground | Recommended | Individual firm slope | Individual wet slope |
| --- | ---: | ---: | ---: |
| Loaded body with strong blue color | 77.3% | 59.6% | 74.4% |
| Loaded, same hair dominant at sites 1 mm apart¹ | 79.2% | 64.6% | 69.4% |
| Wiped, same hair dominant at sites 1 mm apart¹ | 90.2% | 93.5% | 93.5% |
| Wiped deposit, native volume | 9.17 | 8.98 | 8.98 |
| Wiped paint left on brush, native volume | 531.24 | 531.43 | 531.43 |
| Blue delivered to two clean prints after a separate wet crossing | 20.70 / 7.43 | 17.66 / 6.01 | 19.33 / 6.74 |

¹ Paired sites in the central sample receiving more than 0.1 µm in direct tip deposits, weighted by the smaller deposit of the pair. Strong blue means a blue chroma change above 75% of the ground-to-paint difference. Each wiped body scored zero for this threshold. The table uses the shipping pressure integration.

In Nic Thurman's fourth filmed flick, roughly 10% of interior image-gradient energy runs across the dominant groove direction. Individual firm steering raised this measure from 2.0% to 5.9% at the shipping step. At 12.5 µm it moved from 0.43% to 1.04%. The whole-mark RMS contrast error changed from 0.331 to 0.332 at the shipping step. The wet-slope alternative retained more body and gave a small whole-mark improvement, but its visible tail changed from 26 to 21 rows under pressure refinement. The film is a repeatedly used development reference with unknown pressure, wet thickness and charge. These comparisons support a local effect on groove direction. They provide little support for changing the default brush. [Film source and registration](Filmed-paths.md) · [Gradient measurement](Groove-direction.md) · [Straight pulls and native details](evidence/local-relief/Pulls.png) · [Tip and inventory data](evidence/local-relief/pulls.json) · [Film measurements](evidence/local-relief/filmed.json) · [Wet crossing and two prints](evidence/local-relief/crossing.json)

![Wave detail outlined on the finished painting, its native crop, and the six isolated gestures on a fresh support.](evidence/local-relief/Squall-context.png)

Six contiguous strokes from *A Break in the Squall* put these controls in context. The shape at the right belongs to strokes 12,520–12,525 of the turning lip. The native crop in the middle includes the rest of the artist's painting. The six gestures were translated onto a blank 600 × 300 prepared ground at 50 µm pitch with the current oil settings. Their handle paths, brush widths, timing, pressure, loading actions and colors come from the painting. They establish the cost and appearance of an isolated part of a real composition. A full-canvas replay with its original underlayers would answer a different interaction question. [Six-gesture fixture and source digest](../../bench/fixtures/squall-turning-lip.json) · [Passage under five contact rules](evidence/local-relief/Squall-detail.png)

**Next delivery comparison.** Keep the recommended contact rule. Wipe one edge of a loaded flat and compare it with an even wipe at the same remaining charge. Follow three pulls from each charge. Measure the tip, exterior and belly inventories at the start of the body and lift, the strength and continuity of locally substantial tracks, and the terminal-to-body thickness and visible contrast. Compare the same handle motion before changing its release timing. Preserve a loaded control and a wet crossing with two receiver prints. This can discriminate between a limited supply to contacting hairs and a tendency to concentrate the available paint at release.

## Where resting leveling spends time

Pressure displacement moves paint as the brush presses and travels. Resting capillary flow advances the height field as simulation time passes, including during a stroke. The change here reduces copying inside the resting solver. It enumerates cells bordering nonzero flux after limiting, then updates only those cells in the original transport order. The pressure-driven ridge-pushing code is unchanged.

The table gives individual instrumented wall times on this host. Phases begin from their preceding saved simulation state. The dense case makes broadside, edge-on and turning strokes across one wet patch without reloading. Each longer wait follows an initial 0.25-second modeled pause. The compact and dispersed cases use the same loads, paths and orientation on a level support, with the last stroke translated horizontally.

| Workload | Previous resting solver | Revised resting solver |
| --- | ---: | ---: |
| Three compact pulls, 2 s modeled wait | 0.492 s | 0.473 s |
| Three dispersed pulls, 2 s modeled wait | 0.783 s | 0.613 s |
| Six Squall gestures, painting time | 1.502 s | 1.352 s |
| Dense wet patch, 60 s modeled wait | 21.122 s | 18.683 s |

The compact and dispersed waits each took 84 solver steps. Face and preparation passes still cover bounding boxes totaling 2.98 million versus 8.46 million cell visits in transport. Only about 2.24 million and 2.27 million cells respectively touched a flowing face, summed over the steps. The dense wait took 4,816 steps and still spent 14.12 seconds inside transport. Once work on active paint dominates, skipping empty space has less leverage. The preliminary sparse prototype's 16.5 s measurement preceded the final implementation that also handles caller-supplied face flux.

Across all 24 before/after phases, the native image, six material-field digests and complete engine statistics match. Both leveling modes were compared with their own baseline. Turning off resting flow changes the material result. The field tester measured 33.728 s with and 2.953 s without it on their own three-stroke fixture, and interrupted a different dense wait after 300 s. Those larger timings are independent observations on different paint geometry and hardware. [Three controls and passage, before](evidence/leveling-cost/before.json) · [After](evidence/leveling-cost/after.json) · [Dense before](evidence/leveling-cost/before-dense.json) · [Dense after](evidence/leveling-cost/after-dense.json)

Use `--oil-fast` to start a painting when you want wet pickup and pressure-driven ridges and do not need resting flow. Use `--oil` to include relaxation. The journal saves the choice. Across three uninstrumented runs, the six Squall gestures took a median 1.382 s with resting flow and 0.259 s without it. Their native 91 × 149 crop differed by 0.35 of 255 per channel on average, with a maximum difference of 93. The dense 60-second wait took 16.08–19.09 s with flow and about 0.003 s without it. These timings exclude journal I/O, previews and exports. [With resting flow](evidence/leveling-cost/Passage-resting.png) · [Without resting flow](evidence/leveling-cost/Passage-fast.png) [Authoring timings](evidence/leveling-cost/authoring.json) · [Operating guide](../../README.md#start-with-the-oil-flat)

## Current-state inspection

On the six-gesture Squall passage, a first live 200 × 100 preview with `paint_summary` took 3.8 ms. At the same revision a current material export took 19.6 ms. A detailed ordered-layer export took 1.49 s, produced 44,063 entries and occupied 820 kB. On the field tester's four-stroke crop of the same dimensions, the report counted 2,948,219 entries and a 39.2 MB ZIP. A crop bounds area, but history also grows with repeated contacts per cell. A 48 × 24 crop on our passage yielded 6,680 entries.

Use the live cropped preview with current film amount and mobile volume for routine decisions. On a mapped ground it also reports mean and peak thickness. A positive cell count includes films too thin to see. Reserve ordered layer exports for a named revision and a region where deposit order matters. The checks verified the image and journal identity before and after observation. [Live observation receipts](evidence/leveling-cost/observations.json)

The strict regression suite passed on Apple silicon. The loaded pull, dry tail and wet crossing matched the stored pixels exactly. A five-action journal created by the previous commit reopened with the same revision identity, uncached image and complete material statistics. [Regression receipt](evidence/leveling-cost/regression.json)

## Reproduction

Run from the repository root with Python, NumPy, Pillow and a C++17 compiler. The filmed comparison also uses ffmpeg and ffprobe. Use the source clip linked above for the filmed replay and the original 2560 × 1600 painting PNG for the optional location plate.

```sh
python3 bench/local_relief.py
python3 bench/local_relief.py --film /path/to/thurman.mp4
python3 bench/local_relief.py --crossing
python3 bench/local_relief.py --painting "/path/to/A Break in the Squall.png"
python3 bench/leveling_cost.py before
python3 bench/leveling_cost.py after
python3 bench/leveling_cost.py before --dense
python3 bench/leveling_cost.py after --dense
python3 bench/leveling_cost.py authoring
python3 bench/passage_observations.py
python3 paint.py regress --strict-reference
```
