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

with create("work/first.sqlite", 336, 180, brushes={"tip": (24, "round-v3")}) as p:
    p.stroke((36, 128), (116, 58), (214, 49), (300, 112), color="#164961")
    p.stroke((254, 139), (175, 102), (94, 118), pressure=(.1, .5, .05))
    p.render("work/first.png")
```

Open `work/first.png`. Inside the block, try
`p.render("work/detail.png", crop=(144, 54, 80, 60), light_turn=180)`
to see the ridges lit from the other side. The crop gives left, top,
width and height in pixels. The light turns in degrees for that print only.

The second mark uses blue left on the brush. Pass `amount=.4` with a color
for a partial load. Brush widths are in pixels. A width alone gives a flat,
so a kit might be `{"flat": 48, "tip": (8, "round-v3")}`. Use `brush="tip"`
for the round. The default brush is the one named `flat`, or the first
brush in case-sensitive name order if there’s no `flat`.

For a flat that widens gradually as you press, use `{"flat": (48, "oil-flat-v4")}`.
Its beveled edge lets you turn a corner without suddenly fanning out.

Try `brush="flat", turn=(0, 90)` to go from a broad face to a narrow edge
in one pull. Add `lean=(-.5, .5)` to shift the weight from one side to
the other. Pressure, turn and lean each take one value or a sequence spaced
evenly along the curve. Turn works on flats, fans and wet tools. Rounds,
filberts, rakes and mops follow the path. A liner holds its angle.

Try `color=("#ffb83d", "#ae2036")` for a sunlit edge and a shadow in one pull.
On a flat moving right, the gold runs along the top. The two colors meet
in the middle. The journal saves a wipe, two loads and one stroke together.

## Mix wet paint

Look at the second mark. The brush travels through the air between strokes.
Only the wet stripe leaves yellow on it.

| Across fresh yellow | Across dry yellow |
| --- | --- |
| ![Yellow carried across a gap on the loaded brush](examples/wet.png) | ![Only the remaining blue reaches the second mark](examples/dry.png) |

Run `python3 -m examples.paintbox`. The [same two pulls](examples/paintbox.py)
produce both prints. The first loads the brush with `color={"blue": 1}`
and `amount=.22`. The second leaves out `color` to carry the mixture.
Look at `work/side.png` to see the wet ridges under a turned lamp.

Use parts by weight of [five measured oils](https://www.aic-publishing.org/ojs/index.php/JAIC/article/view/277)
for every load on this panel. Try `color={"yellow": 3, "blue": 1}`,
then add `white`, `red` or `umber`. The measurements estimate the color
of an opaque mixture in daylight. Paper and glazes still use hex colors.

New Winton panels pass light through each coat in order at 31 wavelengths. Thin yellow
over blue can look green even when the blue is dry and stays in place.
The absorption and scattering are relative. The thickness scale and
the spectra of hex colors are estimates.

New panels use real seconds. Time moves when you paint or call `p.wait(seconds)`.
After `p.wait(172800)`, a thin umber stroke resists pickup while white can
still move. As the surface stiffens it resists the brush and shields softer
paint below. Lift the movable umber and the residue keeps setting overnight.
The lifted paint keeps its age. When you lay it down again, only the
thickness you transferred covers the new surface. A ridge pushed ahead
of the brush stays on top of the setting paint. You can lift the ridge
or let it dry in place. A deep scrape can reveal the first color.
Call `p.dry()` to set the panel in one step and free the wet stacks.
Saved paintings keep their own clocks.

The studio pairs the oil clock with `oil-relief-v2`. Try the same mark
immediately, after five minutes and after five days. A fresh layer on
a dry ridge catches the light, then its reflection broadens while the
paint still moves. This follows the trend in [measured paint reflections](https://cave.cs.columbia.edu/Statics/publications/pdfs/Sun_EUROGRAPHICS06.pdf#page=6).
The timescale, surface depth and finish are estimates. A saved lamp
retains its original lighting.

For a broader reflection, try Window light (`oil-relief-v3`). It brings out
the cotton in thin passages and lets thicker paint cover the weave. Short
ridges scatter the highlight along the brush marks. It uses the oil clock
and a mapped ground, both included on new panels.

```sh
python3 -m examples.window_light
python3 paint.py render work/amber.sqlite work/side.png --window-light --light-turn 135
```

Compare `work/amber-studio.png` and `work/amber-window.png` from the same
[six gestures](examples/window_light.py). For a single print, use
`p.render("work/window.png", window_light=True)`. To keep the window as
the lamp on a new panel, pass `window_light=True` to `create`. The light
changes the print while leaving the pigment and brushwork intact.

The [Winton drying groups](https://www.winsornewton.com/en-ca/blogs/guides/understanding-drying-times-for-oil-colour)
guide the thin-film estimates. Umber takes two days, blue and white five.
The model uses seven days for the slower red and yellow, five for hex colors.
Mixtures blend rates by volume. Deeper films take longer, following the
trend in [oil film experiments](https://publikationen.bibliothek.kit.edu/1000162025/151394380#page=132).
When a thick undercoat sets, it stops slowing the paint above it, even
partway through a wait. The engine estimates partial coverage below two micrometres,
roughly [one pigment grain](https://publikationen.bibliothek.kit.edu/1000162025/151394380#page=44).
These are estimates of brush access. They do not predict full chemical cure.

Try a wiped flat through a wet stripe, then repeat
with the flat loaded. The first spreads oil along the sides of the hairs.
The second feeds streaks of the old color through the loaded tips.

`create` and the blank studio use these settings together. To specify them
in a full study, use a measured ground, `"wet_exchange": "sliding_film"` and
`wet_rework` with `"buried_optics": "ordered"`, `"pickup_layers": "surface"`
and `"drying_clock": "oil"`. Omit `open_seconds`. With Winton, add
`"coat_extinction": "finite-oil-v1"`. Resting leveling (`--oil`) and the
alternate `oil_film_response` backing retain their earlier defaults.

For an ordinary panel, `from bristle_paint import mix` gives you
`color=mix(blue=1, yellow=1)` as a single hex color.

To soften the edge where two wet colors meet, put `"soft": (24, "mop-v1")`
in your kit. Draw along the join with `brush="soft"` and no color. Light
pressure blends the surface. Press harder to bring up color from a wet
coat below. A dry edge stays sharp. A loaded mop paints like a round.

For a broad plane of color, put `"edge": (36, "knife")` alongside a brush.
Use `brush="edge", color="#c9c39d", pressure=.9` to spread paint with the
flexible face. To pick some up, wipe the knife and draw through wet paint
with `lean=1` and no color. Lay it flat again to leave a trace elsewhere.
A rigid `(36, "card")` catches more of the cotton weave.

For broken highlights, add `"dab": (28, "sponge")` alongside a brush.
Try `p.stroke((64, 72), (129, 60), brush="dab", color="#ffefc6")`.
Try pressing a wiped sponge across two wet colors. Turn it a quarter turn
and press again. On oil panels the colors turn with the sponge. Knives,
cards and pads remember where they picked up paint too.

For a clean cut through wet paint, use `"tip": (3, "pad")` with no color.
Call `p.wipe("tip")` to empty it between cuts.

## Come back to a painting

Each stroke saves immediately. `create` refuses to replace a file.
For a quick experiment, use `with p.fork() as study:`. The study starts
with the same clock, layers and loaded brushes. Only the prints you save
survive the block. To keep an editable copy, give it a path.

```python
from bristle_paint import resume

with resume("work/first.sqlite") as p:
    with p.fork("work/second.sqlite") as study:
        study.wait(65)
        study.stroke((58, 146), (145, 133), (224, 149), color="#cc6429", ms=320)
        study.render("work/second.png")
```

Calling `p.fork(path)` alone saves it for later. Keep `mark = p.revision` to return to a particular
moment with `p.fork(path, at=mark)`. Revisions count actions. A single-color
load and a stroke count as two. A stroke using leftover paint counts as one.

After ten seconds of painting, closing a panel can save a local shortcut
(a checkpoint, up to 512 MiB). Reopening the panel, rendering a still and
capturing a later passage can use it after checking the journal. Replay
only uses a checkpoint at or before the start of the passage, made by the
same native build. You can discard the checkpoint.
Editing a copy of a slow painting can give it its own shortcut.
The SQLite journal alone holds the painting.

## Lay a transparent wash

For a wash you can pick up and move, use an ordinary stroke with clear
medium. `amount` controls how full the brush is. `medium=.6` replaces 60%
of that volume with clear oil. The same load now makes a translucent mark.
A clean brush can draw it across the canvas until it sets.

```python
from bristle_paint import create

with create("work/wash.sqlite", 224, 152, brushes={"flat": 30}) as p:
    p.stroke((12, 64), (198, 52), color="#1b416a", medium=.6)
    p.wipe("flat")
    p.stroke((110, 48), (156, 130), pressure=.4)
    p.render("work/wash.png")
```

New panels support medium from 0 to 1 with either palette. It travels with
the pigment and dries at the middle oil rate. This models dilution at the
same handling consistency. It does not simulate solvent evaporation.

For an even tint that stays in place under the brush, use `glaze`. Let
the glaze set before bringing back a light.

```python
with resume("work/second.sqlite") as p:
    p.glaze((30, 130), (114, 81), (220, 47), width=60, color="#563353", opacity=.18)
    p.render("work/shadow.png")
    p.dry()
    p.stroke((80, 94), (123, 69), (162, 56), color="#fff7d4", pressure=(.05, .48, .01))
    p.render("work/highlight.png")
```

One pass coats each spot once. A second pass deepens the color. Use `dry()`
to set the whole panel before adding a highlight. On the oil clock a thin
glaze also sets after five days, or later if the paint beneath is still wet.
Its color stays in the dry paint as the surface loses its gloss.

## Replay

```sh
python3 paint.py render work/first.sqlite work/arc.png --at 2
python3 paint.py render work/first.sqlite work/first.mp4
```

Add `--window-light` to relight an oil panel for a PNG or MP4 without
editing its journal. Add `--light-turn 180` to see the ridges from the other side. A PNG shows
the new light. An MP4 sweeps the lamp over the finished painting at 90°
per second and ends on that print.

Each stroke finishes on screen. Drying advances the paint without a long
pause. MP4 needs FFmpeg with libx264 and a new filename. Try `--speed 3`
to slow down the default 10× playback.

### Direct a film

The [eight-second example](.agents/skills/bristle-replay/SKILL.md) uses one
recording and [four shots](examples/swifts.shots.json). Use the optional
[3D renderer](#checks) to see brush contact, follow a gesture and relight
the ridges. Keep the brush clock in the journal.

1. `relief-replay capture` records motion. In Swifts, use `--every-ms 90`
   with `--detail 41 82 20 --detail 82 88 6` for short strokes in the
   wing and finer timing on the last three marks.
2. `relief-replay board` makes a contact sheet labeled by revision.
3. `relief-replay edit` checks the shot list. Supply an MP4 path to export.
   Each shot fits its screen time, skipping stroke endings if necessary.
   Use `--cues` to inspect which samples reach the screen and `--shot 2`
   to preview just the second shot.

### Paint from the artist’s viewpoint

With the [3D renderer](#checks), try the whole journal or a single passage.
If you haven’t made `work/swifts.sqlite` yet, run `python3 -m examples.swifts`
once. Use a new output name for each export.

```sh
python3 paint.py relief-replay render work/swifts.sqlite work/easel.mp4 \
  --artist-view --long-edge 1280 --fps 60
python3 paint.py relief-replay still work/swifts.sqlite work/tip.png \
  --artist-view --at 52 --long-edge 1280
```

The brush rolls with the stroke. Watch the hairs spread against the
raised paint and carry streaks of color into the next mark. The native
engine records contact positions and pigment on up to 96 individual hairs
when the tool supplies them. The renderer builds the rest of the tuft
around those guides. It also models the handle, shadows, easel, camera
and lifts between strokes. The canvas holds its last recorded state
during a lift. Knives and other tools leave their marks without a brush
standing in for them.

Close shots with the default finish show the weave through thin paint and
catch the light on wet ridges. At high magnification the renderer can
subdivide the visible surface once. It smooths the shape between recorded
heights and models fine threads in the exposed ground. Pigment stays on
the original grid. For finer paint detail, [regrid a copy](#plan-a-close-up)
before recording. This can change how much paint the hairs pick up.

Use `--left-handed` with `--artist-view` to bring the brush in from the
left and move the eye to that side of the easel. The marks and the
colors across the tip stay in place. In a shot list, set
`"left_handed": true` on an artist shot. An explicit `--camera-azimuth`
or `camera_azimuth` keeps the same camera angle for either hand. At angles
where the handle would hide the tip, the grip moves to the side.

Artist view starts at 1× speed. Use `--after 48 --at 54` to watch just the
near wing, or `--crop 0 42 232 145` to frame it yourself and turn off the
subtle camera follow. The default timing keeps every stroke ending, gives
quick accents up to a fifth of a second at 1× when samples allow, and
shortens drying waits. Use `--timing native` to keep the waits and omit
extra travel and accent time. Check the journal for long waits first.

For a softer swing between strokes, add `--motion-blur` to an artist
`render` or set `"motion_blur": true` in an artist shot. FFrames samples
fast lifts at up to seven instants per frame on the GPU or three on the
CPU. The extra samples cost render time. Contact frames stay sharp and
the paint, frame count and stroke cues are unchanged. Leave this off for
the fastest previews or to inspect the brush in the air.

An export from a journal or JSON study records the motion in a temporary
folder beside the output. For a long painting, start with a short passage.
For several edits, record the brush once with `--record-brush`. It samples
every 12 ms by default and more often for short strokes. Set `--every-ms`
for a fixed interval. Add `"artist_view": true` to individual shots, or
use `--artist-view` with `render` or `still` on that recording.

During a large capture the engine can paint the next sample while a
single writer compresses the previous one. The recording keeps the same
order and fields. Reuse it to change the camera, lighting, hand or frame
rate without painting the earlier strokes again.

Takes with an earlier brush track still play. Where individual positions
or colors are missing, the renderer uses the recorded bundles. Takes
without a brush track still play in the usual view. To show the brush or
recover more detail, capture again from the journal or study.

Look for `artist-studio-v2` in `environment_model` in the export receipt
or in each artist shot. The `brush_recording` counts describe the selected
samples before fitting them to the frame rate. `guided_poses` have
individual positions and `individual_paint_poses` also have per-hair
paint. Use `--cues` to see which samples made it into the film.

For a short [wet paint study](examples/paintbox.artist.shots.json),
start with the journal from [Paintbox](examples/paintbox.py). Follow the
blue filbert through yellow, across the gap and onto bare ground. The
second stroke uses only the paint still on the brush.

```sh
python3 -m examples.paintbox  # skip if work/paintbox.sqlite already exists
python3 paint.py relief-replay capture work/paintbox.sqlite work/transfer \
  --record-brush --every-ms 12 --detail 4 7 1.6
python3 paint.py relief-replay edit work/transfer examples/paintbox.artist.shots.json \
  work/transfer.mp4 --long-edge 1920 --fps 60 --cues
```

### Plan a close-up

Compare the smallest crop with the finished frame. A 216 × 189 crop
filling 576 × 504 needs 2.67 times as many samples across each axis.
In [Swifts](.agents/skills/bristle-replay/SKILL.md), going from 1 to 3
pixels per unit covers that shot. Scale all four crop values too.
The wing at `0 24 216 189` becomes `0 72 648 567`.

```sh
python3 paint.py regrid work/swifts.sqlite work/fine.json.gz --pixels-per-unit 3
python3 paint.py relief-replay capture work/fine.json.gz work/wing \
  --after 48 --at 54 --crop 0 72 648 567 --every-ms 6
printf '%s\n' '[{"seconds":3.6,"hold":0.65,"light":[225,38]}]' > work/wing.json
python3 paint.py relief-replay edit work/wing work/wing.json work/wing.mp4 --long-edge 576
```

`regrid` stores the same timed gestures at a new density. The physical
brush size stays fixed, but deposits can change when you render. Keep the
original. For a fixed recording, widen the shot or reduce the export size.

For the [16-second artist’s view](examples/swifts.artist.shots.json), use
the same 3× study and keep the full canvas in the recording. The camera
moves in for the wing and pulls back to show both birds.

```sh
python3 paint.py relief-replay capture work/fine.json.gz work/artist \
  --record-brush --every-ms 10 --detail 10 14 4 --detail 48 54 1.2 --detail 84 88 1.5
python3 paint.py relief-replay edit work/artist examples/swifts.artist.shots.json \
  work/artist.mp4 --long-edge 1920 --fps 60 --cues
```

A capture crop saves space. The full panel still has to fit within
4,096 pixels per side, 8,388,608 pixels total and 8 pixels per unit.
Python `create` starts at 1 pixel per unit. A blank `paint.py serve` panel
starts at 4.

### Keep working

- Inspect gestures with `python3 paint.py capabilities work/first.sqlite`. For
  interactive edits, `python3 paint.py serve work/first.sqlite --context`
  accepts one JSON object per line. Reuse an edit ID only for retries.
- Export the gestures with `python3 paint.py export work/first.sqlite work/first.json.gz`.
  For exact replay keep the journal and its engine build.

### Studio MCP

Local painting and replay work offline. If a user asks to save a project
through a connected Bristle Paint Studio MCP, `bristle_studio_create`
saves a draft brief. To save actual paint, `bristle_studio_publish_surface`
needs a complete, committed [BRSL v1 snapshot](bristle_paint/native_surface.py)
with paired color and physical height. A PNG can serve as a preview after
the surface is saved. Keep the editable journal and its engine build.

## Install

Run `python3 -m pip install .` to import `bristle_paint` or use the
`bristle-paint` command outside the checkout. The installed engine still
needs a compiler. Use the checkout for the browser or FFrames.

`make build-native` prebuilds the kernel under `bristle_paint/bin`.
Set `CXX` to choose the compiler.

### Standalone video

For a separate FFrames production, `make setup-fframes-video` fetches
the pinned submodule and installs `cargo-fframes`. Read the upstream guide
at `integrations/fframes-upstream/skills/fframes-video/SKILL.md` after setup.
Both journal playback and the [native relief renderer](#checks) work
without that setup.

## Checks

```sh
python3 -m pip install -r requirements-test.txt
make check-artifacts check-engine
```

With `ruff` and `ty` installed, run `make check-static` for Python lint and type checks.
Run `npm ci` in `integrations/web-viewer` before `make check-browser`.
For the native replay renderer and its checks, use `make check-fframes`.
For smaller archives, pass `--codec zstd-shuffle` to `relief-replay capture`.
It uses Python’s `compression.zstd` when available or the optional
`zstandard` package. Temporary artist exports choose it automatically
when available. Both codecs preserve the recorded fields.
To use it outside the checkout, run `cargo install --path integrations/fframes --locked`
here and put `bristle-relief` on your `PATH`.

Run `python3 scripts/benchmark_paint.py` to time 240 fine marks on a
1920 × 1080 panel. Use `python3 scripts/benchmark_paint.py --case dense`
for six broad bands of wet Winton oil crossed by six filbert strokes,
or pass a study or journal path to time its gestures. The benchmark
reports median setup, painting and lit rendering times after a warm-up.
When comparing builds on the same machine, check both the image and
material digests. They include the paint left on the brushes.

The [source for studies 85–97](https://github.com/HenryBranchAdams/bristle-paint/tree/f8d35ee628a18737e69e9151006a114a3375b8e8)
includes their reference planner, portrait film tools and original tests.
