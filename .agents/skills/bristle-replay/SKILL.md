---
name: bristle-replay
description: Choose passages, record brush contact, plan shots and export a Bristle Paint film with moving light and camera.
---

# Direct a Bristle film

Watch for the instant a mark changes what you think you’re looking at.
Try holding the camera still through that stroke. Give the viewer time to
see its consequence. Cut repetition freely when making an excerpt.

Keep the original journal, engine revision and recordings. Use new output
paths. Run these examples from the [checkout](../../../README.md#checks)
with the optional relief renderer.

## Find a passage

```sh
python3 -m examples.swifts
python3 paint.py relief-replay capture work/swifts.sqlite work/take \
  --every-ms 90 --detail 45 55 6 --detail 80 88 6
python3 paint.py relief-replay board work/take work/board.png
```

The unlit sheet labels journal revisions, including gaps for loads and wipes.
Look closer with `--after 45 --at 55 --crop 0 42 232 145`. Note revisions
while painting with `p.revision`.

- **Brush** · Keep the painted durations. Changing them can change the paint.
- **Recording** · `--detail 45 55 6` samples every 6 ms after 45 through 55.
  Use it where motion matters. For large takes, `--codec zstd-shuffle`
  needs Python’s optional `zstandard`.
- **Screen** · Reuse the take for every edit. A slow shot can only show
  motion the recording contains.

## Cut and watch

Start with a JSON list like [these four shots](../../../examples/swifts.shots.json).
Each shot has `seconds`, **including** its final `hold`. It opens on `after`
(default start) and ends on `at` (default finish). Set both equal for a still.

```sh
python3 paint.py relief-replay edit work/take examples/swifts.shots.json
python3 paint.py relief-replay edit work/take examples/swifts.shots.json \
  work/detail.mp4 --shot 3 --long-edge 320
python3 paint.py relief-replay edit work/take examples/swifts.shots.json \
  work/film.mp4 --long-edge 576 --cues > work/film.json
```

Omit the MP4 to check timing. Watch `without_motion` for unsampled strokes
and `skipped_endings` for compressed passages. Spend more seconds on a
passage or recapture its motion as appropriate. Preview at delivery fps
(default 60). Each shot’s cues give global frame numbers, starting at zero.

For a close-up, compare the tightest crop to the delivery size. If the
paint looks soft, [record on a finer grid](../../../README.md#plan-a-close-up)
or pull back. `--detail` only changes how often the brush is sampled.

The first crop sets the film shape. Use `[left, top, width, height]` in
captured pixels. Match its proportions for predictable framing. Ease from
`crop`, `tilt` or `light` to their `_to` values. `move_last` confines motion
to the closing seconds. Try a low `light` [azimuth, elevation] in degrees
with `softbox` for ridges. Compare skin, whites and darks at phone size.
`groove_shadows` can deepen crevices. `recorded_roughness` confirms a saved
sheen channel. Check the encoded cuts and leave space for the last image.

For every stroke ending, use `relief-replay render work/take work/all.mp4`
with `--speed`. For the painter’s own light without the 3D renderer, use
`python3 paint.py render work/swifts.sqlite work/simple.mp4 --speed 3`
with FFmpeg and libx264.
