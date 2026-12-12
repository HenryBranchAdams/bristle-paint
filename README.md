# Bristle Paint

Paint in oil, one gesture at a time. A journal saves the surface setup and
each action. Open it again to keep painting, render a still or replay the marks.

## Paint two strokes from one load

From a checkout with Python 3.10+ and a C++17 compiler, run this in a shell.
The first run compiles the native engine.

```sh
python3 paint.py serve work/first.sqlite --context --setup '{"canvas":{"width":336,"height":180},"brushes":{"flat":32}}' <<'PAINT'
{"op":"load","id":"blue","color":"#164961"}
{"op":"stroke","id":"arc","path":{"smooth":[[36,128],[116,58],[214,49],[300,112]],"duration_ms":420,"pressure":[[0,0],[0.32,0.8],[0.75,0.43],[1,0]]},"preview":false}
{"op":"stroke","id":"return","path":{"smooth":[[254,139],[175,102],[94,118]],"duration_ms":240,"pressure":[[0,0],[0.4,0.5],[1,0]]},"preview":false}
PAINT
python3 paint.py render work/first.sqlite work/first.png
```

Open `work/first.png`. The second stroke uses blue left on the brush.
To add paint without losing that color, load with `"mode":"topup"`.
An ordinary load replaces it. To continue, run
`python3 paint.py serve work/first.sqlite` and send one JSON object per line.
Give each new edit a fresh `id`. Repeating the same request is safe.
Use `{"op":"observe"}` to see the current paint and `{"op":"quit"}` to finish.

- Inspect the kit with `python3 paint.py capabilities work/first.sqlite`.
- Render an earlier revision with `--at`, or [make a replay](.agents/skills/bristle-replay/SKILL.md).
- For a portable copy, use `python3 paint.py export work/first.sqlite work/first.json.gz`.
  Export saves gestures. For exact replay, keep the original journal and the
  engine version shown as `history_engine` in the export receipt.

## Install the headless CLI

```sh
python3 -m pip install .
bristle-paint capabilities
```

The installed command replaces `python3 paint.py` and still needs a compiler.
Use a checkout for the browser viewer or FFrames. To prebuild the kernel
in `engine/bin`, run `make build-native`. Set `CXX` to choose the compiler.

## Checks

```sh
python3 -m pip install -r requirements-test.txt
make check-artifacts check-engine
```

With `ruff` and `ty` installed, run `make check-static` for Python lint and type checks.
Run `npm ci` in `integrations/web-viewer` before `make check-browser`.
For the native replay renderer and its checks, use `make check-fframes`.
