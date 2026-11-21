# Bristle Paint 3

A headless flat brush that paints one gesture at a time. A loaded brush can spread, pick up a wet underlayer, release a thin film from between its hairs and carry color into the next stroke. The engine returns the canvas and brush inventory after each action.

[Watch the four-way wet lift](Wet-lift-replay.mp4) · [View the full-size comparison](Wet-lift-comparison.png) · [Read the measurements and remaining differences](Lift-study.md)

## Replay the crossing

From the extracted folder, run the following with Python 3.9 or newer. The painting engine uses the Python standard library and a C++17 kernel. An Apple Silicon macOS build is included. On another macOS or Linux target, `python3 paint.py build` uses the local C++ compiler.

```sh
python3 paint.py render studies/wet-crossing-canvas.json crossing.png
python3 paint.py render studies/wet-crossing-canvas.json crossing.png --motion crossing-frames --fps 60
```

The study contains two yellow passes and one indigo crossing on primed canvas. For the same gesture on paper, use `studies/wet-crossing.json`. The archive contains both versions of both marks. [Before on paper](evidence/before-paper.png) · [After on paper](evidence/after-paper.png)

## Paint stroke by stroke

```sh
python3 paint.py serve studio.sqlite --study studies/blank.json
```

Send one JSON object per line on stdin. The initial reply and each observation contain the current image path. An edit can include an expected revision and must have a unique request ID. Retrying the same request returns its original receipt.

```jsonl
{"op":"load","id":"load-1","if_revision":0,"brush":"flat","color":"#30274f","amount":1}
{"op":"stroke","id":"pull-1","if_revision":1,"brush":"flat","points":[[0,75,141,0,92],[100,96,139,0.95,94],[500,238,110,0.98,80],[800,345,84,0.93,72],[980,398,84,0.83,56],[1110,415,97,0.57,39],[1185,424,111,0,32]]}
{"op":"observe","crop":[296,24,181,117]}
{"op":"quit"}
```

Each pose gives time in milliseconds, x, y, pressure, ferrule angle in degrees and optional lean. Coordinates are canvas pixels from the upper left. At 90° the long edge spans a rightward stroke. Pressure ranges from zero in the air to one. For a moving lift, give the brush a few poses with falling pressure as it turns. `wipe` takes a fraction of the brush load and `wait` advances the surface clock in seconds.

`last_stroke.deposited` is the total volume delivered. `lift_film_deposited` is the part laid down by peeling wet hairs. `interhair_film_deposited` is the portion of that film printed between neighboring tips. All three use the same model units. The brush state also records picked-up pigment and paint retained between the hairs.

## Revisit an agent decision

```sh
python3 paint.py fork studio.sqlite 1 alternative.sqlite
python3 paint.py serve alternative.sqlite
python3 paint.py export studio.sqlite gesture.json --at 2
```

To replay an older saved session in this build, export its gestures and start a new session with `python3 paint.py serve revised.sqlite --study gesture.json`. The new session replays the actions with the revised material model.

## Verify the build

```sh
python3 verify.py --report checks-local.json
python3 analysis/trace_lift.py --label after --out tips-local.json
python3 analysis/measure_lift.py --report measurements-local.json
```

The contact trace requires a local C++17 compiler. The optional image measurement uses Pillow and NumPy. The traces record individual tip positions during the original gesture. [Kernel source](src/bristle.cpp) · [Material and session checks](checks.json) · [Contact and image measurements](lift-measurements.json)
