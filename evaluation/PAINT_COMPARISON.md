# Controlled paint behavior

[Protocol v1](paint_comparison.v1.json) is a development aid for issue #27. It fixes six specimen operations and one local painting passage. The existing visual corpus supplies selected Bristle checkpoints. Preserve visual-return and visual-sound as holdouts. Real paint specimens with measured conditions remain the physical reference. Commercial application documentation describes controls and conventions.

1. Use the protocol's operation, intended technique and common motion sample. Keep the full canvas and a registered 1:1 detail rectangle. Record input path, pressure and time, brush and preset, approximate load/wipe, source colors, elapsed wet time, seed, physical pitch or unknown, ground and backing. Preserve before states where available.
2. Measure visible mark width perpendicular to the travel direction across three locations on the body at constant pressure. Use the median and record the positions and visibility criterion before inspecting the tail. Match canvas extent and physical pitch where known. Width tolerance is 15% and scale tolerance is 5%. Treat input commands as commands. Force, viscosity, charge mass and deposition are engine-specific.
3. Keep the default-preset pass with only geometry/size adjusted for width matching. Allow up to three separately logged tuned attempts per app/operation. Record intentional setting changes and why the selected attempt was chosen. Preserve the default pass and label unavailable controls, substitutes and unknowns.
4. Export unlit or least-shaded color, a blank backing where possible, and separate native relief. Record channel encoding, orientation, units, datum and conversion assumptions. Save a neutral and raking view from the same geometry and fixed camera. For the sweep retain three registered azimuths. Review using the existing marks, material, edges, defects and painting composition rubric. Record the specific location, view, differences and uncertainty. Distinguish preference, native invariants and timing.
5. For Painter use a named Thick Paint preset and record media controls, load convention, layer setup and reduction/drying behavior. For Fresco record the Live Oil brush and persistent-wet behavior. Manual tracing with unavailable pressure/timing is a partial match. Use the same framing and capture steps, record unsupported operations, and keep input files, app versions, rights, exports and checksums with the capture. [Painter Thick Paint controls](https://product.corel.com/help/Painter/540111162/Corel-Painter-en/Corel-Painter-Thick-Paint-Media-controls.html) · [Fresco oil workflow](https://www.adobe.com/learn/fresco/web/realistic-oil-painting)

## Bristle packet

Use the dependencies in [Matched visual review](VISUAL.md). All paths should be fresh. Retain the run and packet together so their relative links resolve.

```sh
npm ci --prefix integrations/web-viewer
export BRISTLE_CHROMIUM="$(command -v chromium)"
python3 evaluation/evaluate.py run work/paint-comparison/native visual-corpus
python3 evaluation/paint_comparison.py work/paint-comparison/native work/paint-comparison/packet
```

Open the packet's `report.md` and `comparison.json`. The existing v1 receipt is the source for execution and artifact identity. The packet verifies files and native registration, references BRSL and measurement ZIPs, records input actions and renderer identity, and adds overview, 1:1 detail and raking views. The relight case also includes neutral and two additional raking azimuths on the same native state. Numerical height matching is disabled for commercial evidence. Bristle includes backing in unlit appearance and ground in its height, while Rebelle bump excludes paper texture. Subtraction of Bristle's colocated ground yields paint-only thickness in µm. Cross-render only if those fields, orientation, units and datum can be independently reconciled. Performance and physical validation belong to their existing receipts.

## Controlled Bristle pairs in v2

[Protocol v2](paint_comparison.v2.json) pins the four opt-in study documents and the v1 parent hash. The shared run receipt remains version 1. The default command above still builds v1 packets from existing visual receipts. Motion IO still uses its v1 depletion fixture and verification command.

```sh
BRISTLE_CHROMIUM=/usr/bin/chromium python3 evaluation/paint_comparison.py \
  work/paint-comparison/native-v2 work/paint-comparison/packet-v2 --protocol-version 2 --capture
```

To render from that retained native receipt with another viewer checkout, omit `--capture` and use a fresh packet directory with `--viewer`. The run keeps each checkpoint's BRSL and measurement ZIP. The packet links both arms and both checkpoints with native unlit overviews, registered 1:1 crops and matched raking views. The comparison JSON retains input actions, archive and image hashes, camera/lighting, physical pitch, timing and regional field measurements.

- **Smooth/prepared.** 140 × 120 px at 100 µm/px, detail `[16, 39, 110, 42]` in top-left native pixels. Both arms use the same primed-canvas backing, 1 mm sample grid, 26 px brush, seed, 0.5184 mg charge and 430 ms gesture. The synthetic smooth control has a zero-height mapped plane. The synthetic prepared proxy uses the ±7 µm analytical cosine relief from `bench/brush_profiles.py:study`, sampled on a 14 × 12 grid. The blank checkpoint follows loading and precedes contact. These are representative supported settings. The real-ground investigation is tracked in [#23](https://github.com/HenryBranchAdams/bristle-paint/issues/23).
- **Layer order.** Same planar ground and resolution, detail `[44, 37, 52, 46]`. Reverse the horizontal red 0.5184 mg and vertical blue 0.2784 mg passes, each 430 ms with the same per-pass pressure commands and geometry across arms. Wipe the brush and wait 105 simulated seconds between passes. The archived base is model-set under the same age rule. The top coat is fresh. The packet checks ordered paint-only thickness on the intersection of the saved base footprints and separately records age-weighted mobility. Color, thickness and orientation stay attached to each pass. One color pair and waiting interval give no general layer-order or physical-curing claim.

Native height summaries subtract each specimen's colocated ground. Mobility is the ratio of the model's age-weighted mobile depth to stored amount in the crop. These descriptive measurements are separate from visual preference, commercial matching and performance.

## Optional Motion IO fixture

The exporter covers only the development pressure-ramp specimen. It schedules commands on a 5 ms timeline and retains the seed, pitch, path and source identity. It uses `NEW_ARTWORK`, `SET_RANDOM_SEED`, `SET_BRUSH`, `POINTER_PRESS/MOVE/RELEASE`, `SAVE` and `BOOKMARK`. Frame offsets describe fixture timing. Actual wall-clock timing and oil response are pending validation. Motion IO is a separate application. Its frame JSON and stdout completion protocol differ from Pro WebSocket messages. WebSocket file events require 8.3 or later and 8.4 uses loopback and restricts file paths. `rotate_multi_color_brush` is documented as Motion IO only. `show_wet` is WebSocket only. The documented fluid `SIMULATION` event applies to watercolor, inks and water. [JSON events](https://www.escapemotions.com/products/rebelle/motionio_doc/reference/json_events_reference/) · [Pro WebSocket manual](https://www.escapemotions.com/products/rebelle/manual/8.4/starting-painting/websocket/)

Offline validation can use an explicitly illustrative preset string. For execution use an authorized Motion IO 8.2+ installation, substitute its actual version and existing oil preset path, and create a fresh empty absolute output directory on that host. Prefer a preset whose visible mark width can be reproduced. The version gate checks the supplied version and supported fixture shape offline.

```sh
python3 evaluation/rebelle_events.py export work/paint-comparison/rebelle \
  --version 8.4 --preset 'Example/Replace with installed oil preset' \
  --size-px 40 --vendor-output /absolute/empty/vendor-output
python3 evaluation/rebelle_events.py validate work/paint-comparison/rebelle

# On the authorized Motion IO host, using the native executable and paths.
"/path/to/Motion IO executable" -batch-json "/absolute/path/to/events.json" \
  > /absolute/empty/vendor-output/stdout.log 2> /absolute/empty/vendor-output/stderr.log
```

Retain the process exit code and the final `BOOKMARK` line. Inspect stderr and open the two raw EXRs and rendered PNG. Check EXR channels, full-canvas data window, orientation, color encoding and any clipping or blank exports. The automated check verifies the EXR signature and artifact hashes. Prefer raw RGBA and bump over a screenshot for color and field provenance. In Pro the manual Heightmap Export produces 16-bit EXR depth without color. Retain the aligned least-shaded color separately and record appearance settings. [Batch arguments](https://www.escapemotions.com/products/rebelle/motionio_doc/reference/command_line_arguments/) · [Import/export fields](https://www.escapemotions.com/products/rebelle/motionio_doc/reference/import_export_data/) · [Heightmap Export](https://www.escapemotions.com/products/rebelle/manual/8.4/creating-opening-saving/)

Place `capture.json` beside the exports on the authorized host or in a local copy. Its v1 fields are:

- `version` (1), `application` (`Rebelle Motion IO`), `application_version` (exact declared fixture version), `events_sha256` (from fixture manifest), `exit_code`.
- Nonempty strings `operator`, `asset_rights`, `technique`, `loading`, `ground`, `lighting`, `export_settings`, and `material_limits`. Include preset identity, EXR inspection, measured sample coordinates and any unsupported feature or timing uncertainty.
- `preset_mode` (`default` or `tuned`), `attempts` (0 for default or 1–3 for tuned), `visible_width_px` (Bristle and external values in that order), and `pitch_mm` (observed pitch in mm/px or null).
- `artifacts` mapping each of `stdout.log`, `paint-color.exr`, `paint-relief.exr` and `rendered.png` to its SHA-256 hex digest.

```sh
python3 evaluation/rebelle_events.py capture-check \
  /absolute/vendor-output work/paint-comparison/rebelle work/paint-comparison/packet
```

The check emits a v1 partial-match receipt with width and scale results, source linkage and field limitations. A completed export by itself leaves appearance judgments pending. Rebelle, Painter and Fresco execution is pending an authorized installation. Ordinary Bristle evaluation runs independently.

## First Bristle run

All eight shared visual captures passed. The packet uses five checkpoints from four development cases and retains 18 PNG views. The native receipt was captured at `0776158cd26b8f47b36fd63c10981fb78631b256`. The packet uses the registered detail crops and the viewer from `58f495caebfc31b777ecb8db816b26416279d6a1`, Chromium 156.0.8078.79 and ANGLE SwiftShader. Each paired field stays linked to its native revision and digest. Review was local and unblinded. Separate smooth-ground and layer-order pairs are pending.

| Companion | Observed in Bristle | Next experiment |
| --- | --- | --- |
| [#24](https://github.com/HenryBranchAdams/bristle-paint/issues/24) | The pressure-ramp overview (`visual-profile-2`) shows faint early contact, separated filaments between x≈85 and 210, and a localized terminal mark around x≈260. Pressure changes and release overlap with depletion. | Hold pressure through the body and trace charge and contact through release before changing deposition. |
| [#25](https://github.com/HenryBranchAdams/bristle-paint/issues/25) | The `visual-sponge-30` overview shows a light broken print inside the lower teal donor rectangle and a broken teal print beyond its right edge. Those locations separate removal and redeposition visually. | Retain before, pickup, receiver and wiped control crops as individual checkpoints, with a donor-tracer ledger alongside them. |
| [#26](https://github.com/HenryBranchAdams/bristle-paint/issues/26) | On frozen `visual-cross-8`, changing the rake azimuth from 315° to 270° or 0° changed 85,058 and 84,479 of 230,400 rendered pixels. The unlit overview and detail still come from the same BRSL bytes. | Check the fine crossing striations at 1:1 and at matched minified framing with identical unlit input. Localize differences to relief presentation or filtering before tuning color. |

Native result SHA-256 is `5fb76b46c1c96916ba677f90e9481cab4976445f6714e674570402ca2dfa128e`. Packet comparison SHA-256 is `f40d17c85d33803612f69d47cfd206744bbe895ab7b9272ddbcf4514ab33469e`. External fixture events validated offline. Commercial evidence and matched review remain pending.

## Verified v2 capture

The clean run at `f0449d80560b7df62d81c581a563dd71bd226e78` passed all eight shared receipt cases. The packet contains 42 PNG views, including 24 views of the four new arms. The earlier v1 receipt also regenerated as a v1 packet. The commercial arm remains unrun.

- On the smooth and prepared specimens, respectively, 2,577 and 2,559 crop sites held paint. Crop-average paint thicknesses were 6.48 and 6.51 µm. The unlit details preserve the same broad break-up pattern with local differences in individual strands. Raking views also show the synthetic substrate.
- Across the 408 sites shared by the isolated layer footprints, the thick and thin bases averaged 9.67 and 1.54 µm, respectively. Both bases had 0% age-weighted mobile amount in the crop before overlap. The final details show a localized change where the vertical blue and horizontal red strands cross. The measured base ordering does not depend on classifying the final color.

Native receipt SHA-256 is `97d6eecb6e8aa2d8bb097db2cedc4b981aa21449227997da149bb9919580499e`. Packet manifest SHA-256 is `007c72ee260067bc489220c32303b985be0600f5d49d5af190ae61e559848bae`. The workspace evidence archive keeps the run and packet together with intact relative links.
