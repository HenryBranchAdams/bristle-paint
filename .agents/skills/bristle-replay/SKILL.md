---
name: bristle-replay
description: Replay a Bristle Paint journal with its original light or move the camera and light over its relief.
---

# Bristle paint replay

For the view the painter saw, use `python3 paint.py render "$journal" work/painting.mp4` with FFmpeg and libx264. Each stroke ends on screen. Drying happens between frames. Add `--light-turn 180` for a half turn of the lamp over the finished surface. Compare the decoded last frame to a PNG with the same turn.

For 3D shots, capture the native color and height once. Use the checkout and set `fps` to the delivery frame rate.

```sh
python3 paint.py relief-replay capture "$journal" work/relief --journal
python3 paint.py relief-replay render work/relief work/pacing.mp4 --fps "$fps" --long-edge 480
```

Keep the delivery FPS in reduced-resolution pacing renders. For a stroke check, choose a short revision window with `--after` and `--at` and hold the camera fixed through contact and release. For a moving reveal, review the entire shot with its planned camera motion. Render the approved shot at delivery resolution.

Hand the native MP4 to a standalone FFrames project for optional edits, captions and finishing. Use the [official fframes-video skill](https://github.com/dmtrKovalenko/fframes/tree/v1.4.2/skills/fframes-video) for that work.
