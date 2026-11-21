# Bristle Paint

Bristle Paint is a standalone headless flat-brush engine. Give it a load and a timed hand motion. It returns the painted image, the paint remaining in each brush, and the color picked up on the outside of its hairs. Sessions retain the brush through a lift, so an agent can look at a stroke before deciding where to land next.

Luis Bizarro’s *Brushes* is the reference for the marks. His WebGPU experiment models individual bristles, paper grain, depletion and wet-color drag for opaque gouache. This implementation uses an original C++17 CPU kernel and a Python standard-library interface. It runs locally and offline. [Artist’s demo](https://brushes.bizar.ro/) · [Artist’s technique notes](https://brushes.bizar.ro/llms.txt)

[Watch the 23-second replay](Painting-replay.mp4) · [Compare against filmed oil brushes](Brush-tests.png) · [Compare against the published Brushes renderer](Reference-marks.png) · [View the 138-stroke poppy study](Poppies.png)

## Paint one stroke at a time

The archive includes a native kernel for Apple Silicon macOS. Use Python 3.9 or newer. From the extracted folder, this command draws the wet crossing from a blank sheet.

```sh
python3 paint.py render studies/wet-crossing.json wet.png
```

To give an agent the brush, start a worker with a saved session. A new session uses the supplied study. An existing session reopens at its latest revision. The initial JSON response includes the current image path, revision number and revision ID.

```sh
python3 paint.py serve studio.sqlite --study studies/blank.json
```

Send one JSON object per line on stdin and read one response from stdout. This sequence loads a flat, presses it wide, turns it, lifts, then inspects the part of the sheet where it landed.

```jsonl
{"op":"load","id":"blue-1","if_revision":0,"brush":"flat","color":"#324e72","amount":0.85}
{"op":"stroke","id":"pull-1","if_revision":1,"brush":"flat","points":[[0,74,150,0,90],[85,91,150,0.88,90],[380,190,140,0.82,104],[650,278,125,0.48,145],[790,320,119,0,171]]}
{"op":"observe","crop":[55,89,290,110]}
{"op":"quit"}
```

Each point is `[milliseconds, x, y, pressure, angle_degrees, optional_lean]`. Time starts at zero for each stroke. Positions are pixels from the upper left. Pressure runs from zero, in the air, to one. The angle describes the long axis of the tuft. On a stroke moving to the right, 90° presents the broad face and 0° uses the edge. Lean runs from −1 to 1 and shifts contact toward one side. A stroke ends in a lift and the brush retains its paint. Give the final points declining pressure to feather that lift.

| Action | Behavior |
| --- | --- |
| `load` | Select a named brush, a hex color and a charge from 0 to 1. `range:[0,0.4]` loads part of the tuft. `feather:0.1` softens the boundary. The default `mode:"replace"` replaces the selected load. `"topup"` fills available internal capacity. |
| `stroke` | Sweep the individual hairs along the poses. The response contains an immediately readable full PNG, updated brush readings, and gross paint deposited and picked up. |
| `wipe` | Remove a `fraction` of paint from the chosen brush, including its externally carried coat. The default fraction is 1. |
| `wait` | Advance the modeled surface clock by `seconds`. Brush gestures also advance the clock. Time spent reading a preview leaves the state fixed. |
| `observe` | Get a full image or a native crop `[x,y,width,height]` with current brush readings. |
| `quit` | Close the worker. The SQLite session and previews remain on disk. |

Every edit takes a request `id`. Repeating the same request returns its original revision and stroke image. `if_revision` guards the expected local revision number. `if_revision_id` can guard the exact history across branches. The ID hashes the engine, starting canvas and ordered actions. SQLite transactions serialize concurrent decisions.

To try feedback such as “turn sooner,” fork immediately before the stroke. The shared history has the same revision ID on both copies. Edit the new copy with the same `serve` command. Export any chosen revision as a portable gesture document.

```sh
python3 paint.py fork studio.sqlite 1 alternate.sqlite
python3 paint.py serve alternate.sqlite
python3 paint.py export studio.sqlite chosen.json --at 2
```

## What produces the mark

Each hair has a location across and through the flat tip, a reach, a bending response, and separate amounts of pigment in its belly, working tip and outer coat. Nearby hairs vary together in small tufts. Pressure, rotation and lean determine which hairs touch. The solver follows their paths tightly enough to cover translation and rotation between supplied poses.

On bare paper, each hair draws on its own finite supply. As the tip empties, the raised fibers catch paint and gaps open between tracks. When a nearly empty brush rubs the paper lightly, its deposit spreads thinly over a wider area of paper fibers. This happens at contact, so the surrounding painting keeps its original edges. On wet paint, the hair can acquire a colored surface coat while its belly is still full of the original color. It can lay that coat down after an airborne move.

The sheet keeps the paper color, the bound deposit, the exposed mobile paint and the paint being laid in the current contact. Optical density mixes the three color channels of transported paint. The amount deposited controls coverage. A small amount of directional shading comes from the local height of that deposit. The surface clock progressively binds mobile paint. Brush loads use relative volume units. Open time and optical mixing are empirical controls for an opaque, gouache-like medium. They have no calibration in grams, real oil-curing time or measured pigment spectra.

## What the tests show

| Test | Result on this build |
| --- | --- |
| Run dry under steady pressure | In three equal regions following the stroke, painted coverage was 99.5%, 82.1% and 14.5%. All three use the same 0.83 pressure. |
| Wipe, then rub a clean patch | After five wipes, the same three passes deposited 1.75% as much paint as a freshly loaded brush. The rubbed trace’s median local contrast was 25% in the engine and 22% in Becker’s footage. Its darker passages still overshoot the film, with 90th-percentile contrast of 34% and 24% respectively. |
| Turn a split-loaded flat | The fitted gesture produced a tip 31% as wide as the body. The filmed leaf also measured 31%. Holding the model face-on along the same path and lift gave 88%. The filmed leaf has softer color transitions. |
| Pull across a wet stripe | Beyond the stripe, 2,703 of 8,625 pixels differed by at least 20 of 255 levels in one channel between wet and dried versions. The dried stripe and missing stripe produced identical pixels there. |
| Lift and land elsewhere | With wet yellow under the first pass, 3,363 of 12,212 pixels in the landing region differed from the dried control at the same threshold. The airborne gap stayed clear. Wiping the brush before it landed left the landing blank. |
| Change direction, seed and brush width | Three additional diagonal landings with 27, 39 and 56 px brushes also carried color. The dried and absent donor controls matched on each landing. |
| Save a decision and reopen it | An exported revision reproduced its PNG byte for byte in a new process. Retrying an older request returned its historical image. Two simultaneous requests for the same parent produced one accepted edit. |

For runout, a pixel counts as painted if its largest RGB-channel difference from the same bare paper reaches 32. For the leaf, the envelope is the outer width of the visible mark at a column, using a difference of 20. The ratio divides median width 10–25% from the point by the median at 55–75%. I adjusted the gesture using that filmed leaf. For the dry rub, each row’s three darkest samples are compared with neighboring paper in that row. These are appearance measurements across different cameras and surfaces. Force, starting load and true brush angles in the footage are unknown. [Becker wiping the flat](https://www.youtube.com/watch?v=QsxPlXGykn8&t=39s) · [Becker on clean paper](https://www.youtube.com/watch?v=QsxPlXGykn8&t=47s) · [Anoop turning a leaf](https://www.youtube.com/watch?v=EQDH02whCQo&t=257s) · [MoMA’s wet crossing](https://www.youtube.com/watch?v=r7sJ_WNiSrs&t=535s)

I also ran the published Brushes renderer on the dry pull and wet crossing. I matched centerline, pressure, nominal width and timing, rounded to its 60 Hz input. Its dry rate was set to 0.55 and spread to 0.8. It chooses orientation from travel. The two renderers have different load scales and grounds. In these comparisons, the reference frays earlier and the new engine keeps a fuller stroke. The new brush still makes more regular parallel tracks than the filmed oil flat. The transferred film and paper response are the next places I would tune. [Matched renderings](Reference-marks.png) · [Input, source frames and reference renderer identity](references.json)

## Reproduce or extend it

The kernel is in [bristle.cpp](src/bristle.cpp). The bindings, gesture validation, RGB export and PNG encoder are in [engine.py](engine.py). On another macOS or Linux development machine, a local C++17 compiler can build the kernel. Automatic builds use a temporary cache keyed by the source. Run `python3 paint.py build` to put a local build in `bin`. Apple Silicon macOS was the tested platform.

```sh
python3 verify.py --report measured.json --views comparison-images
python3 paint.py render studies/wet-crossing.json crossing.png --motion motion --fps 24
python3 paint.py render studies/poppies.json poppies.png --frames completed-strokes
```

The motion export observes the solver during real contact and records timestamps in `timeline.json`. Capturing frames leaves the final pixels and brush state identical to a normal render. The completed-stroke export writes one image per gesture. The agent API checks include crop consistency, zero-pressure contact, paint-volume balance against the actual pixel inventory, exact replay, branching and concurrent writers. The report records median and 95th-percentile worker timings for twelve 720 × 480 strokes, including PNG publication. [Recorded check results](checks.json)
