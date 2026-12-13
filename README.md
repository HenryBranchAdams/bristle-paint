# Bristle Paint

Paint in oil one gesture at a time. The journal keeps the brush loads, paths
and drying time. Open it again to keep painting or replay any earlier state.

[![Two swifts banking in an apricot sky](examples/swifts.png)](examples/swifts.py)

Paint [*Swifts*](examples/swifts.py) from the checkout with
`python3 -m examples.swifts`. Two brushes and 47 strokes make
`work/swifts.png` and its editable journal, `work/swifts.sqlite`.

## Make a mark

Use Python 3.10+ in the checkout or after installation. A C++17 compiler
builds the engine on first use.

```python
from bristle_paint import create

with create("work/first.sqlite", 336, 180, brushes={"tip": (24, "round-v2")}) as p:
    p.stroke((36, 128), (116, 58), (214, 49), (300, 112), color="#164961")
    p.stroke((254, 139), (175, 102), (94, 118), pressure=(.1, .5, .05))
    p.render("work/first.png")
```

Open `work/first.png`. Inside the block, try
`p.render("work/detail.png", crop=(144, 54, 80, 60), light_turn=180)`
to see the ridges lit from the other side. The crop gives left, top,
width and height in pixels. The light turns in degrees for that print only.

The second mark uses blue left on the brush. Pass
`amount=.4` with a color for a partial load. Pressure values follow the curve
at equal intervals. Brush widths are in pixels. A width alone gives a flat,
so a kit might be `{"flat": 48, "tip": (8, "round-v2")}`. Select with `brush="tip"`.
For head names and brush controls, run `from bristle_paint import BRUSH_HEADS, Panel`,
then `print(BRUSH_HEADS)` and `help(Panel.stroke)`.

Try `color=("#ffb83d", "#ae2036")` for a sunlit edge and a shadow in one pull.
On a flat moving right, the gold runs along the top. The two colors meet
in the middle. The journal saves a wipe, two loads and one stroke together.

For a green mixed from equal weights of blue and yellow, use
`from bristle_paint import mix` and set `color=mix(blue=1, yellow=1)`.
Try adding `white=1`. The palette uses [five measured Winton oils](https://www.aic-publishing.org/ojs/index.php/JAIC/article/view/277)
called `umber`, `red`, `yellow`, `blue` and `white`. It estimates an opaque
color in daylight. The journal stores that color. Paint on the canvas
continues to blend as before.

To soften the edge where two wet colors meet, put `"soft": (24, "mop-v1")`
in your kit. Draw along the join with `brush="soft"` and no color. Pressure
controls the mixing. A loaded mop paints like a round.

For broken highlights, add `"dab": (28, "sponge")` alongside a brush.
Try `p.stroke((64, 72), (129, 60), brush="dab", color="#ffefc6")`.
After `p.wipe("dab")`, pass the sponge over wet paint to pick up a trace
of color for the next stroke.
For a clean cut through wet paint, use `"tip": (3, "pad")` with no color.
Call `p.wipe("tip")` to empty it between cuts.

## Come back to a painting

Each stroke saves immediately. `create` refuses to replace a file. To try
something at the current revision, paint on a copy.

```python
from bristle_paint import resume

with resume("work/first.sqlite") as p:
    with p.fork("work/second.sqlite") as study:
        study.wait(65)
        study.stroke((58, 146), (145, 133), (224, 149), color="#cc6429", ms=320)
        study.render("work/second.png")
```

The copy can start with the paint already in memory. Calling `p.fork(path)`
alone saves it for later. Keep `mark = p.revision` to return to a particular
moment with `p.fork(path, at=mark)`. Revisions count actions. A single-color
load and a stroke count as two. A stroke using leftover paint counts as one.

After ten seconds of painting, closing a panel can save a local shortcut
(a checkpoint, up to 512 MiB). Reopening the panel and rendering a still
can both use it after checking the journal. You can discard the checkpoint.
Editing a copy of a slow painting can give it its own shortcut.
The SQLite journal alone holds the painting.

## Glaze a shadow

To deepen a shadow without moving the ridges underneath it, finish the
painting with a soft strip of transparent color.

```python
with resume("work/second.sqlite") as p:
    p.glaze((30, 130), (114, 81), (220, 47), width=60, color="#563353", opacity=.18)
    p.render("work/shadow.png")
```

One pass coats each spot once. A second pass deepens the color. This
finish stays above later paint, so use it at the end.

## Replay

```sh
python3 paint.py render work/first.sqlite work/arc.png --at 2
python3 paint.py render work/first.sqlite work/first.mp4
```

Add `--light-turn 180` to see the ridges from the other side. A PNG shows
the new light. An MP4 sweeps the lamp over the finished painting at 90°
per second and ends on that print. For a moving camera, use [3D replay](.agents/skills/bristle-replay/SKILL.md).

Each stroke finishes on screen. Drying advances the paint without a long
pause. MP4 needs FFmpeg with libx264 and a new filename. Try `--speed 3`
to slow down the default 10× playback.

- Inspect gestures with `python3 paint.py capabilities work/first.sqlite`. For
  interactive edits, `python3 paint.py serve work/first.sqlite --context`
  accepts one JSON object per line. Reuse an edit ID only for retries.
- Export the gestures with `python3 paint.py export work/first.sqlite work/first.json.gz`.
  For exact replay keep the journal and its engine build.

## Install

Run `python3 -m pip install .` to import `bristle_paint` or use the
`bristle-paint` command outside the checkout. The installed engine still
needs a compiler. Use the checkout for the browser or FFrames.

`make build-native` prebuilds the kernel under `bristle_paint/bin`.
Set `CXX` to choose the compiler.

## Checks

```sh
python3 -m pip install -r requirements-test.txt
make check-artifacts check-engine
```

With `ruff` and `ty` installed, run `make check-static` for Python lint and type checks.
Run `npm ci` in `integrations/web-viewer` before `make check-browser`.
For the native replay renderer and its checks, use `make check-fframes`.

The [source for studies 85–97](https://github.com/HenryBranchAdams/bristle-paint/tree/f8d35ee628a18737e69e9151006a114a3375b8e8)
includes their reference planner, portrait film tools and original tests.
