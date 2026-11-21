# Bristle Paint 4

Bristle Paint is a headless flat oil brush. An agent can load individual parts of the brush, turn it on the canvas, pick up wet paint and carry that color into a later stroke. On a slow rolling lift, neighboring wet bristles can now feed a small ridge at their last contact with the canvas. A fast pass can leave a fading edge. [Four-way film comparison](Release-edge-replay.mp4) · [Close-ups](Release-edge-comparison.png) · [Measurements](Release-study.md)

## Copper Water

An original 9:16 painting of a great egret in a copper-lit marsh. Fourteen sizes of flat brush lay down 2,813 strokes on a 2160 × 3840 primed canvas. The terminal film opens on the finished painting for one second. A live counter follows each actual gesture, and a phosphor-green display types a fictional artist’s notes. The original song *A Little Light* accompanies the 2:54 film. [4K terminal film](art/Copper-Water-Terminal.mp4) · [Full-resolution painting](art/Copper-Water.png) · [ElevenLabs song](art/A-Little-Light.mp3) · [Original lyrics and song credits](art/song.json)

The native replay shows the brushwork edge to edge, with chapters for the underpainting, water, bird, rushes and finishing marks. Its input contains every load, pause and timed pose. [Clean 4K replay](art/Copper-Water-replay.mp4) · [Editable painting](studies/copper-water.json) · [Native render receipt](art/painting-receipt.json)

The following commands run from the extracted folder. The still renderer uses Python 3.9+ and a C++17 kernel. An Apple Silicon macOS build is included. On another macOS or Linux target, run `python3 paint.py build` with a local C++17 compiler. The optional MP4 writer uses NumPy and FFmpeg with libx264.

```sh
python3 paint.py render studies/copper-water.json egret.png
python3 analysis/render_replay.py studies/copper-water.json egret.mp4 --chapters art/Copper-Water-chapters.json --compare-still egret.png --title "Copper Water"
```

The video writer samples the running solver, checks its canvas at chapter boundaries and streams frames directly to the encoder. Each stroke receives at least one frame. Longer gestures receive intermediate frames, and the chapter file controls playback speed. The comparison option checks the final uncompressed image against the independently rendered PNG before publishing the movie.

## Replay a brush gesture

```sh
python3 paint.py render studies/wet-crossing-canvas.json turning.png
python3 paint.py render studies/quick-crossing-canvas.json quick.png
python3 paint.py render studies/wet-crossing-canvas.json turning.png --motion turning-frames --fps 60
```

Both crossings start with two yellow passes. An indigo-loaded brush crosses the fresh paint, picks it up and rolls or flicks away. The package also includes a dry pull, an edge turn, a wipe, a lift-and-carry study and the same turning gesture on paper. [Before on paper](evidence/before-paper.png) · [After on paper](evidence/after-paper.png)

## Paint stroke by stroke

```sh
python3 paint.py serve studio.sqlite --study studies/blank.json
```

Send one JSON object per line on stdin. The initial reply and each observation give the current image path. An edit takes a unique request ID and can include an expected revision. Retrying the same request returns its original receipt. A crop uses canvas pixels in the order x, y, width, height.

```jsonl
{"op":"load","id":"load-1","if_revision":0,"brush":"flat","color":"#30274f","amount":1}
{"op":"stroke","id":"pull-1","if_revision":1,"brush":"flat","points":[[0,75,141,0,92],[100,96,139,0.95,94],[500,238,110,0.98,80],[800,345,84,0.93,72],[980,398,84,0.83,56],[1110,415,97,0.57,39],[1185,424,111,0,32]]}
{"op":"observe","crop":[296,24,181,117]}
{"op":"quit"}
```

A pose gives time in milliseconds, x, y, pressure, ferrule angle in degrees and optional lean. Coordinates start at the upper left. At 90°, the long edge spans a rightward stroke. Pressure ranges from zero in the air to one. Use falling pressure over several poses for a moving lift. To dwell, give two successive poses with the same position, angle and pressure and a later time. `wipe` removes a fraction of a brush’s load and `wait` advances the surface clock in seconds.

`last_stroke.deposited` records gross paint delivered in model volume units. `lift_film_deposited` is its thin-film component and includes `interhair_film_deposited`. `release_bead_deposited` is a separate part of gross delivery that collects at a departing wet contact. `picked_up` records paint drawn back off the canvas. The observation also reports the pigment retained on each brush and between the hairs.

## Revisit a decision

```sh
python3 paint.py fork studio.sqlite 1 alternative.sqlite
python3 paint.py serve alternative.sqlite
python3 paint.py export studio.sqlite gesture.json --at 2
```

To replay an older engine’s session, export its gestures, then run `python3 paint.py serve revised.sqlite --study gesture.json`. The revised session applies the new material model to the original actions.

## Verify the engine

```sh
python3 verify.py --report checks-local.json
python3 analysis/trace_lift.py --label after --out tips-local.json
python3 analysis/measure_lift.py --report film-local.json
python3 analysis/measure_edge.py --report edge-local.json
```

The tip trace uses a local C++17 compiler. The image measurements use Pillow and NumPy. [Kernel source](src/bristle.cpp) · [Material and agent session checks](checks.json) · [Per-section edge readings](edge-measurements.json)
