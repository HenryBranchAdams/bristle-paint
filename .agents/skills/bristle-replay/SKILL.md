---
name: bristle-replay
description: Render a relief still or a stroke-by-stroke movie from a Bristle painting.
---

# Render a painting

The artist's specific brief overrides these production defaults. They are not mandatory renderer flags or quality guarantees.

Export the ordinary movie with `python3 paint.py relief-replay render CAPTURE MOVIE.mp4`. It uses freshly laid, unvarnished oil under soft Studio light. Watch a thin drag, a loaded ridge and the brush lift in the encoded movie. For inspection use the same capture with `--finish fresh-oil-v1 --profile raking-v1 --light 195 24 --light-to 290 26`. Use `--finish profile --profile current-v1` for the former appearance. Preserve the original recorded paint. Only a registered ground can be replaced beneath it.

Use the checkout’s `python3 paint.py relief-replay` adapter. Start with the painting’s saved engine and journal, study, or existing paired color and height capture. Keep the original ZIP or tiled directory, including its manifest. For a still or a camera move over finished paint, send `{"op":"capture-relief","output":"work/my-surface"}` in the live painting session. For a stroke replay, use `relief-replay capture` on the history.

Choose local or cloud execution by actual readiness and a timed pilot. Python and a C++17 compiler can capture native fields; rendering needs a compatible `bristle-relief` executable with its runtime libraries or the locked FFrames build tools. FFmpeg alone does not establish relief-rendering readiness. Use the same complete capture when moving between machines. [Commands, formats and renderer requirements](../../../integrations/fframes/README.md)

Before editing, name the viewing question and hero passage. Start close when detail rewards a reveal, as in *One Bent Reed*; use a wider chronological view when the whole composition is the subject, as in *Sun Under Stone*. Inspect the early composition, major value masses and an essential contact before polishing the replay. Purposeful procedural native marks are fine.

For a known close-up, capture its native rectangle and leave room for the entire camera move. Capture the full canvas when the cut pulls out to the finished painting or future framing is open. Relight or reframe from those fields. For captions or score, reuse the rendered shot and record its cue frames in the edit. Anchor cues to the journal revision and action phase so they survive a change of crop. [Capture coordinates and cue timing](../../../integrations/fframes/README.md#reuse-a-capture-across-edits)

Aim for 60 fps and at least 1440 × 2560 for vertical 9:16 finals (2K-class); 4K is optional. In the current CLI, `--fps 60` sets the output frame rate and `--long-edge 2560` preserves the view's aspect ratio, so choose a 9:16 view for that size. Preserve real changes within each featured stroke: choose capture `--every-ms` for the intended playback speed and inspect the native samples. Duplicating sparse frames does not restore missing brush motion.

Before a full render, prove one 8–12 second native-relief segment at the intended framing and delivery settings. Watch the encoded file at phone size and normal playback speed. Hold the camera while the featured stroke lands, then deliberately tilt, pan or pull back to reveal new information. Use a custom FFrames composition for moves the CLI cannot express; see the replay guide.

To check crop coordinates, compare a top-down, native-size detail made with `--profile neutral-v1 --output-profile native-grid-v1` against the same rectangle in the full native RGB at that state. To see what the surface contributes, compare the same lit sample and camera with and without `--flat`. If a highlight flashes, inspect the recorded ground and paint thickness at that location under moving light. [Matched fresh-oil film](../../../outputs/paint-physics/Fresh-oil-replay.md)

Show pressure through the actual visible contact and width, deposit, ridge and tapered release when present. Use a suitable crop, raking light and a natural continuous gesture. Do not fake a brush, add pressure overlays by default or imply force the render does not show. Keep lighting honest: weave and glare should not dominate the paint.

For a full replay, budget at least one delivery frame per selected native sample, including samples tied in time. The default `--timing painting` shortens unsampled waits. Choose `--timing native` when the recorded wait matters. Group completions only for a requested short edit. Give the finished painting room to be read. The painted-caption presentation is optional. Check the decoded frame count against the render receipt, watch the finished movie, and deliver it with the source revision or range, actual resolution/fps and any renderer or resource fallback.
