# FFrames relief replay

Bristle Paint captures evolving pigment color and surface height from a saved painting. FFrames renders the paired fields as a lit 3D surface and writes an H.264 MP4 or a PNG. It can reframe and relight a capture without running the brush again.

Movies and relief stills default to freshly laid oil in soft Studio light (`fresh-oil-v2` with `studio-v2`). The rendered surface includes the full deposited paint thickness and 4% of the prepared ground height. A verified replacement scan supplies that ground for registered legacy canvas. Thickness and oil roughness come from the original recorded paint and ground. A capture containing only combined height retains its recorded shape and receives a uniform oil finish. [Historical fresh-oil film and material comparisons](../../outputs/paint-physics/Fresh-oil-replay.md)

## Build

Capture uses the usual Python and C++17 engine. A rendering workstation can use an installed `bristle-relief` executable on `PATH` with its runtime libraries. To build it, install Rust 1.98, the system x264 development library and the FFrames FFmpeg prerequisites, including pkg-config, clang and nasm. The pinned Linux x86-64 FFmpeg archive needs x264 ABI 163, available in Ubuntu 22.04 as `libx264-dev`. From `integrations/fframes`, run `cargo install --path . --locked`. Add `--no-default-features` for a software-only build.

The public command first honors an existing `fframes-cargo` wrapper, then checks an installed renderer for protocol compatibility. With plain Cargo it builds the locked adapter in the checkout. Passing `--cpu` uses the software renderer and skips the GPU build dependencies on the plain Cargo path.

## Capture a painting

Run these commands from the repository root. The first example uses the saved flat-brush study. Pass `--journal` for SQLite.

```sh
python3 paint.py relief-replay capture studies/artist-flat.json work/flat-surface
python3 paint.py relief-replay capture painting.sqlite work/paint-surface --journal
python3 paint.py relief-replay render work/flat-surface work/flat-replay.mp4
python3 paint.py relief-replay still work/flat-surface work/flat-surface.png
```

The capture starts at the beginning and exercises the full journal by default. Use `--after` and `--at` to select a passage. It replays the earlier actions so the opening state includes the correct paint and brush load. Capture crops use native canvas coordinates. Paint still moves on the complete simulation surface. Journals are read in a consistent snapshot and their revision chain is verified. The capture records the saved history identity and the engine and kernel used to replay it. When a historical painting needs its exact original solver, use the matching build or its saved native fields.

New captures require a mapped ground with a pitch and height datum. Each sample pairs the unlit native RGB with the ground-inclusive `free_surface_um`. `manifest.json` records the source, native clock, extent and tile index. `fields.bin` stores the losslessly compressed RGB and little-endian float32 heights in tiles. Identical tiles are reused across frames. A crop has neighboring samples for normals at its edges. Whole-painting captures report revision progress, sample count, packed tile size and elapsed time on stderr. Increase `--every-ms` or capture a smaller passage for a quick pass. A shorter interval records more real deposits during motion, which helps when a large mark otherwise appears all at once.

### Reuse a capture across edits

Capture `--crop` uses coordinates on the original canvas. Render and still `--crop` use coordinates relative to the capture’s visible rectangle, excluding its halo. In this example the still takes its bounds from the capture and exports the entire detail as an exact native-color proof.

```sh
python3 paint.py relief-replay capture studies/artist-flat.json work/flat-detail --crop 165 55 160 90
python3 paint.py relief-replay still work/flat-detail work/flat-detail-proof.png --profile neutral-v1 --output-profile native-grid-v1
```

A sample number belongs to one capture. The observer can omit a `stroke-start` if the paint fields in its capture are unchanged, so a macro and a full view can assign different numbers to the same stroke ending. For a cue at completion, use the journal revision and `stroke-end`. For contact within a stroke, keep the revision, phase and action-local time (`local_ms`), then resolve them against the target manifest, preserving order at time ties. If a featured contact needs a finer sample than the archive contains, recapture that passage with a shorter `--every-ms`.

Record each cue’s sample and first output frame in the edit. The render receipt gives the total frame count. To locate one cue in a stock shot, render from the same starting sample through the cue with `--to-sample N --hold 0`, keeping the shot’s fps, speed and timing mode. The last sample then occupies one frame, so the prefix receipt’s `frames - 1` is the cue’s zero-based frame within the shot. This includes shortened waits, rounding and tied samples. A custom compositor can save this mapping as it schedules the frames. Retain the native fields for future renders and use the stock H.264 MP4 as a viewing copy.

## Compose a close-up

```sh
python3 paint.py relief-replay render work/paint-surface work/detail.mp4 \
  --crop 240 160 448 260 --long-edge 1920 --fps 60 --speed 2 --hold 2.7 \
  --tilt 7 --tilt-to 13 --light 217 43.3 --light-to 240.4 46 --move-last 5.5
```

The crop here is relative to the visible capture. Fit it to the passage you want to see. The default view is top-down at native size. `--long-edge` preserves the crop's aspect ratio, with even dimensions for video. An angled shot uses a perspective camera at a fixed distance fitted to the entire move. The 7°–13° tilt and gently moving key above come from the forge detail in *Where the Scale Breaks*. Omit `--light-to` to let the camera move under a fixed light. Zero degrees of light or camera azimuth points toward the right of the painting, and 90° points toward the bottom.

Every captured state is shown in order, including states at the same timestamp and every completed stroke. The default `--timing painting` gives a drying wait with no intermediate samples up to a quarter second of screen time, subject to frame rounding. A wait with recorded leveling plays at the requested speed. Use `--timing native` to play all waits on the original clock at that speed. Each state gets at least one frame. The receipt reports both durations, any shortened waits and the extra frames needed to show every sample. `--hold` keeps the final surface on screen and the camera can keep moving during that hold.

To see one artist's mark from an existing full capture, open on the preceding journal revision and finish on the stroke’s revision. A load or wipe can share its most recent visible state. For individual native samples, use the inclusive, zero-based `--from-sample` and `--to-sample` or `still --sample`.

```sh
python3 paint.py relief-replay render work/paint-surface work/one-stroke.mp4 --after 35 --at 36
python3 paint.py relief-replay still work/paint-surface work/after-stroke.png --at 36
```

```sh
python3 paint.py relief-replay still work/paint-surface work/detail.png \
  --crop 240 160 448 260 --tilt 13 --light 240.4 46
python3 paint.py relief-replay still work/paint-surface work/flat-control.png \
  --crop 240 160 448 260 --tilt 13 --light 240.4 46 --flat
```

For a hard moving-light inspection, add `--finish fresh-oil-v2 --profile raking-v1 --light 195 24 --light-to 290 26` to the movie command. For the earlier Studio finish with full ground relief, use `--finish fresh-oil-v1`. For the original material and light, use `--finish profile --profile current-v1`. A named `--profile` alone reproduces its original material and recorded ground. `neutral-v1` shows unlit pigment. `--light` overrides the named direction. Still and video receipts carry the profile, panel model and catalog hash. Relit PNGs carry an sRGB tag by default. `--output-profile legacy-v1` reproduces the earlier PNG encoding. Pair `--output-profile native-grid-v1` with `--profile neutral-v1` for an exact unlit crop at native size. [Color and output contract](../../outputs/paint-physics/Output-fidelity.md) · [Four painting replays](../../paintings/studio-commissions/replay/README.md)

`--flat` keeps the captured color and lighting setup while removing surface relief for comparison. The dielectric material and light intensities are rendering choices. They can help show ridges, pits and broken tracks.

### Vertical delivery

Keep the aspect ratio and frame rate specified in the brief. For a 9:16 film without specified pixel dimensions, a 1440 × 2560 delivery uses a 9:16 view and `--long-edge 2560`. When the brief leaves the frame rate open, use `--fps 60` as a starting point. Capture enough native samples to show the pressure, travel and release at the intended speed. Before committing to a long render, time an 8–12 second segment at delivery settings on the machine you will use. Watch it at phone size and normal speed. Hold the camera through contact, then move when the move reveals another part of the painting.

## Existing captures and other FFrames projects

`render` and `still` accept the public `texture-replay` ZIP, an extracted ZIP, or a tiled archive such as the one from *What the Wall Kept*. The early *Where the Scale Breaks* amount-field detail can also be rendered from its saved `native/` directory. That archive supplies its original display calibration for converting paint amount to height. Current mapped exports supply height directly in micrometres.

For a custom FFrames composition, use `bristle-relief` as a path dependency and match the locked registry FFrames release. Open the tiled capture with `bristle_relief::Replay::open`. Its scenes use the fresh-oil material by default. For a historical composition call `replay.set_finish(bristle_relief::Finish::Profile)`. `samples()` provides the native time and revision for each state, and `view()` identifies the visible crop. Prepare a `Scene` with `scene(sample_index, false)` and add your camera and lamps. World coordinates are in metres, with row direction along positive Z. Color uses canvas-aligned mip grids and actual neighboring color at tile edges. The adapter reuses mesh and texture data across samples. Use `scene_for_footprint(sample_index, false, max_native_sites_per_output_pixel)` for a very small view so wider filters can use a shared mip chain. Prepare requested scenes before a parallel FFrames frame callback and keep those batches small.

## Verify

```sh
python3 tests/test_relief_replay.py
cd integrations/fframes
fframes-cargo test --release --locked
```

The capture test rebuilds color and height across tile seams and checks them against the native replay export at every sample. It also checks study/journal equality, an instantaneous dab after a wait and rejection of a broken journal. The Rust tests check timing and render a sharp edge across two tile placements. Comparing each placement with a shared-texture control isolates filtering differences from rasterization variation between views.

On Apple Silicon, the reference close-up rendered all 186 states and 33 strokes of the original *Where the Scale Breaks* passage at 1920 × 1112 and 60 fps. After the color-filtering fix, the complete *What the Wall Kept* replay rendered 5,799 states and all 5,080 strokes at 1080p30 in 280 seconds, with about 0.93 GiB peak resident memory. [Capture hashes, settings and replay benchmark](What-the-Wall-Kept-replay.md)
