# Bristle Paint 2

A headless flat brush for painting one gesture at a time. It stores a finite amount of paint in each hair and returns the canvas image and brush state after each stroke. The C++17 CPU engine and Python standard-library interface run offline. The archive includes a native build for Apple Silicon macOS.

[Read the comparison with real oil](Results.md) · [Inspect the before, after and Bizarro](Brush-comparison.png) · [Watch the three-way replay](Stroke-replay.mp4) · [See all five gestures](Five-gestures.png)

## Render a gesture

Run these commands from the extracted folder with Python 3.9 or newer.

```sh
python3 paint.py render studies/wet-crossing.json wet.png
python3 paint.py render studies/wet-crossing-canvas.json woven.png
python3 paint.py render studies/wiped-brush.json wiped.png
```

The first two studies use the same actions, starting pigment and seed. The second selects a primed woven ground. To use that ground in another study, set `"support":"primed_canvas"` within `canvas`. The default is `"paper"`. The existing `paper` color field sets the ground color on both supports.

## Give an agent the brush

```sh
python3 paint.py serve studio.sqlite --study studies/blank.json
```

The worker reads one JSON object per line from stdin and writes one JSON response per line to stdout. The initial response includes the session revision and the latest image path. These edits load a flat, press it broad, roll it toward the edge, lift and inspect a crop.

```jsonl
{"op":"load","id":"blue-1","if_revision":0,"brush":"flat","color":"#324e72","amount":0.85}
{"op":"stroke","id":"pull-1","if_revision":1,"brush":"flat","points":[[0,74,150,0,90],[85,91,150,0.88,90],[380,190,140,0.82,104],[650,278,125,0.48,145],[790,320,119,0,171]]}
{"op":"observe","crop":[55,89,290,110]}
{"op":"quit"}
```

Each pose is `[milliseconds,x,y,pressure,angle_degrees,optional_lean]`. Positions use pixels from the upper left. Pressure ranges from zero in the air to one. The angle describes the long axis of the flat. On a stroke moving right, 90° presents the broad face and 0° turns to the edge. Lean ranges from −1 to 1 across the ferrule. Each stroke ends with a lift. Paint on and between the hairs can travel to the next landing.

| Action | What it does |
| --- | --- |
| `load` | Set the brush, hex color and fractional charge. Optional `range` and `feather` support split loads. Use `mode:"topup"` to fill spare internal capacity. |
| `stroke` | Apply timed poses and receive the image, material transfer and updated brush readings. |
| `wipe` | Remove the specified `fraction` of the brush’s inventory, including paint between hairs. The default is a full wipe. |
| `wait` | Advance the surface clock in seconds. The simulated layer sets with time. |
| `observe` | Read the current image or a crop given as `[x,y,width,height]`. |
| `quit` | Close the worker and retain the session on disk. |

`brushes[name].picked_up_coat` reports externally acquired pigment. `between_hairs` is the part of that total sitting in inter-hair pockets. `last_stroke` reports gross deposition and uptake. `on_paper` is the total paint on the selected ground, including woven canvas. Quantities use model volume units. The engine checks them against the actual paint on the surface.

Every edit takes a request ID. Repeating a request returns its original revision and image. `if_revision` or `if_revision_id` can guard edits against stale state. To compare two responses to feedback, fork before the stroke and paint the alternative in the new session.

```sh
python3 paint.py fork studio.sqlite 1 alternate.sqlite
python3 paint.py serve alternate.sqlite
python3 paint.py export studio.sqlite chosen.json --at 2
```

Sessions are bound to the engine version that painted them. To reuse a version 1 session, export its gesture document and open a new version 2 session from that document. The new session has its own revision history.

## How the revised mark forms

The brush samples neighboring hair spacing, flex and liquid fill. A wet bridge can form, survive stretching and then break. Joined hairs pull toward a common center while relief beneath the tuft deflects it. The outer film exchanges pigment between adjacent hairs. Some oil collects in the gap and feeds the working surface as the tuft opens. Hair, brush and surface inventories balance through those exchanges. Experiments with flexible model brushes provide the physical basis for bundling. [Bico et al., Nature](https://www.nature.com/articles/432690a)

A lightly pressed, depleted brush deposits on the exposed crowns of the support. As a crown fills, the next hair transfers less there and carries the balance forward. The primed-canvas setting uses interlaced warp and weft, variation along individual yarns and relief under the ground. The same height field affects both dry contact and the motion of a wet tuft. Colors are mixed by approximate optical density. The calibration examples and their limits are in the comparison report. [Results and methods](Results.md)

## Reproduce the checks

```sh
python3 verify.py --report measured.json --views verification-images
python3 paint.py render studies/wet-crossing.json crossing.png --motion motion --fps 30
python3 paint.py render studies/poppies.json poppies.png --frames completed-strokes
```

The optional evidence analysis uses NumPy and Pillow. With those installed, run `python3 measure.py --report appearance.json` to measure the saved native images and filmed crops. Add `--live` to paint the candidate paper and woven-canvas images again before comparing them. For another macOS or Linux development machine, `python3 paint.py build` builds the kernel with a local C++17 compiler. Apple Silicon macOS is the tested target. [Kernel source](src/bristle.cpp) · [Material and session checks](checks.json) · [Appearance readings](measurements.json) · [138-stroke poppy replay result](Poppies.png)
