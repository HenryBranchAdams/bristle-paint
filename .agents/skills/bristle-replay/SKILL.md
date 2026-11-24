---
name: bristle-replay
description: Create a stroke-by-stroke video, short replay, or lit 3D surface still from a native Bristle Paint journal, study, or captured fields. Use for natural playback pacing, faithful paint relief, and replay verification. Use bristle-paint or bristle-finish when the painted marks themselves need creating or changing.
---

# Replay a Bristle painting

Run commands from the repository root. Read [FFrames relief replay](../../../integrations/fframes/README.md) for capture, render, prerequisites, and supported options. Use the current CLI help before constructing a command.

## Identify the native source

- Locate the journal, study, or existing native capture and record its source identity, saved revision, extent, and engine/kernel identity. Verify a journal with `python3 paint.py context JOURNAL`.
- Preserve the original. Use the matching historical solver or its saved fields when exact historical appearance matters. A successful replay on a newer build does not establish pixel identity with the original.
- Use paired contemporaneous pigment RGB and physical height. New captures require mapped ground, physical pitch, and a height datum. If only a PNG is available, seek the native source or explain that an authentic stroke/relief replay cannot be recovered from that image.
- Keep the complete capture together: `manifest.json` and `fields.bin`. Read the FFrames build prerequisites before attempting video output; use `--cpu` if the available renderer needs software rendering.

## Choose and capture the passage

Select a passage that visibly develops the painting. For a short clip, start partway through when that gives the strokes time to read; identify the result as an excerpt. Preserve every captured state and completed stroke inside the selected range.

```sh
python3 paint.py relief-replay capture painting.sqlite work/paint-surface --journal
python3 paint.py relief-replay render work/paint-surface work/replay.mp4 --speed 1 --hold 2
```

Use fresh capture directories. Omit `--journal` for a study. Capture `--after REVISION --at REVISION` to reconstruct a bounded passage, including its correct starting paint and brush charge. Capture crops use native canvas coordinates; render crops are relative to the captured view. Use a smaller `--every-ms` interval when deposits pop in too coarsely. Existing captures can use inclusive zero-based `--from-sample` / `--to-sample` bounds.

## Pace and present the actual paint

- Start near native playback speed, inspect a representative moving passage, and adjust to its gesture lengths. Set `--speed` explicitly; the renderer's default is accelerated. Change playback timing, not the original stroke timestamps or simulation.
- Check the renderer's duration report. Every captured state gets at least one output frame, so high speed can still exceed the requested duration. Shorten the selected passage when needed, reserve a final hold, and verify the encoded clip's actual duration.
- Choose crop, aspect ratio, output size, lighting, and restrained camera movement for this painting and the requested viewing size. Fit the whole stroke contact and release when showing a gesture. Preserve the physical height; do not invent relief from luminance or use a flat-image reveal as evidence of native strokes.
- Let the painting carry the sequence. Add text, music, easels, or other staging only when the brief calls for them. Use neutral or flat controls to diagnose presentation artifacts, not as substitutes for the requested relief.

## Verify and deliver

Watch the rendered opening, a representative moving passage, the last stroke, and the final hold at intended viewing size. Check gesture continuity, crop coverage, popping, lighting stability, and duration. Verify the selected revision/sample range against the capture and render receipts; do not claim the full painting was replayed for an excerpt.

Deliver the video or still with the preserved native source/capture and a short record of source identity, selected range, playback speed, duration, and presentation settings. If rendering prerequisites or native identity block completion, report the specific missing capability and retain the usable capture. Do not report a video as rendered from a successful capture alone.
