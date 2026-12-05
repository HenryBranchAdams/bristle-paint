---
name: bristle-replay
description: Render and review native paint relief replays from a Bristle Paint journal, then hand the footage to FFrames for finishing.
---

# Bristle paint replay

Capture the journal’s native color and relief, then render the capture. Run these commands from the Bristle Paint checkout with your journal path and delivery frame rate:

```sh
python3 paint.py relief-replay capture "$journal" work/relief --journal
python3 paint.py relief-replay render work/relief work/pacing.mp4 --fps "$fps" --long-edge 480
```

Keep the delivery FPS in reduced-resolution pacing renders. For a stroke check, choose a short revision window with `--after` and `--at` and hold the camera fixed through contact and release. For a moving reveal, review the entire shot with its planned camera motion. Render the approved shot at delivery resolution.

Hand the native MP4 to a standalone FFrames project for optional edits, captions and finishing. Use the [official fframes-video skill](https://github.com/dmtrKovalenko/fframes/tree/v1.4.2/skills/fframes-video) for that work.
