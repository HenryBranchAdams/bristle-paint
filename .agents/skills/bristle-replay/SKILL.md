---
name: bristle-replay
description: Replay a Bristle journal as an MP4 or record brush contact and direct a film with moving light and camera.
---

# Direct a Bristle film

Watch for the instant a mark changes what you think you’re looking at.
Try holding the camera still through that stroke. Give the viewer time to
see its consequence. Cut repetition freely when making an excerpt.

Keep the original journal, engine revision and recordings. Use fresh
output paths. Run `python3 -m examples.swifts` once from the checkout.

For a simple replay in the painter’s light, Bristle uses FFmpeg with libx264.

```sh
python3 paint.py render work/swifts.sqlite work/simple.mp4 --speed 3
```

## Record brush contact

For a moving camera or light, use the [native relief renderer](../../../README.md#checks).

```sh
python3 paint.py relief-replay capture work/swifts.sqlite work/take \
  --every-ms 90 --detail 41 82 20 --detail 82 88 6
python3 paint.py relief-replay board work/take work/board.png
```

The unlit sheet labels journal revisions, including gaps for loads and wipes.
Look closer with `--after 45 --at 55 --crop 0 42 232 145`. Note revisions
while painting with `p.revision`.

- **Brush** · Keep the painted durations. Changing them can change the paint.
- **Recording** · Sample every 20 ms after revision 41 through 82, then
  every 6 ms through 88. This catches motion inside all 47 Swifts strokes.
  For smaller takes, install `zstandard` and add `--codec zstd-shuffle`.
- **Screen** · Reuse the take for every edit. A slow shot can only show
  motion the recording contains.

## Cut and watch

Start with a JSON list like [these four shots](../../../examples/swifts.shots.json).
Each shot has `seconds`, **including** its final `hold`. It opens on `after`
(default start) and ends on `at` (default finish). Set both equal for a still.

```sh
python3 paint.py relief-replay edit work/take examples/swifts.shots.json --cues
python3 paint.py relief-replay edit work/take examples/swifts.shots.json \
  work/detail.mp4 --shot 2 --long-edge 320
python3 paint.py relief-replay edit work/take examples/swifts.shots.json \
  work/film.mp4 --long-edge 576 --cues > work/film.json
```

Omit the MP4 to check timing. Preview Near wing at delivery fps (default 60).
Each shot’s cues give global frame numbers, starting at zero.

- `without_motion` counts strokes with no intermediate sample in the take.
  Recapture those passages more often.
- `skipped_endings` counts endings lost in the cut. Even with both counts
  at zero, a quick stroke can show only its ending. Look for `stroke` cues
  between endings and give the shot more seconds if needed.
- To show every ending in order, use
  `python3 paint.py relief-replay render work/take work/all.mp4 --speed 3`.

For a close-up, compare the tightest crop to the delivery size. If the
paint looks soft, pull back or reduce the export size. `--detail` changes
only the sampling interval. [Regridding](../../../README.md#plan-a-close-up)
can change paint deposits. Compare with the original before using a finer grid.

The first crop sets the film shape. Use `[left, top, width, height]` in
captured pixels. Match its proportions for predictable framing. Ease from
`crop`, `tilt` or `light` to their `_to` values. `move_last` confines motion
to the closing seconds. Try a low `light` [azimuth, elevation] in degrees
with `softbox` for ridges. Compare skin, whites and darks at phone size.
`groove_shadows` can deepen crevices. `recorded_roughness` confirms a saved
sheen channel. Check the encoded cuts and leave space for the last image.
