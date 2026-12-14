---
name: bristle-replay
description: Film a Bristle Paint journal with its saved light or direct a 3D replay with moving light, camera and frame cues.
---

# Bristle Paint replay

Keep the original journal. Run in the checkout with fresh output paths.

## Keep the painter’s light

For the bundled example, use FFmpeg with libx264.

```sh
python3 -m examples.swifts
python3 paint.py render work/swifts.sqlite work/swifts.mp4 --speed 3
```

Add `--light-turn 180` for a final sweep. Compare the last frame with a PNG
rendered at the same angle.

## Show the relief

Capture a mapped ground once for the [3D renderer](../../../README.md#checks).
For exported study JSON, omit `--journal`.

```sh
python3 paint.py relief-replay capture work/swifts.sqlite work/take --journal --every-ms 25
python3 paint.py relief-replay render work/take work/preview.mp4 \
  --fps 60 --long-edge 480 --speed 2 --cues > work/preview.json
```

Preview at delivery fps. Default timing keeps stroke endings and shortens
waits. Sum `frames` by `revision` in `cues`. If a key stroke flashes by,
reduce `--speed`. For missing contact samples, capture at a shorter
`--every-ms` interval.

## Try a reveal

Hold through the last strokes. Pull back as light crosses the ridges.
Match crop proportions inside the captured view. `--after` counts actions,
including loads and waits. These coordinates fit *Swifts*.

```sh
python3 paint.py relief-replay render work/take work/reveal.mp4 \
  --after 80 --fps 60 --speed 1 --hold 2.5 \
  --crop 64 40 192 120 --crop-to 0 0 384 240 --tilt 24 --tilt-to 0 \
  --softbox --light 120 22 --light-to 255 38 --move-last 2 --cues > work/reveal.json
```

`recorded_roughness` in the JSON confirms the changing sheen captured
with `oil-relief-v2`. Depth alone cannot tell wet paint from dry. At phone
size, compare the softbox with the default light. For a close-up, try
`--groove-shadows` on the same capture. It dims the light between ridges
and can darken the whole painting. Keep the version that holds the color.
