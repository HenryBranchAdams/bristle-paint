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
python evaluation/evaluate.py run work/paint-comparison/native visual-corpus
python evaluation/paint_comparison.py work/paint-comparison/native work/paint-comparison/packet
```

Open the packet's `report.md` and `comparison.json`. The existing v1 receipt is the source for execution and artifact identity. The packet verifies files and native registration, references BRSL and measurement ZIPs, records input actions and renderer identity, and adds overview, 1:1 detail and raking views. The relight case also includes neutral and two additional raking azimuths on the same native state. Numerical height matching is disabled for commercial evidence. Bristle includes backing in unlit appearance and ground in its height, while Rebelle bump excludes paper texture. Subtraction of Bristle's colocated ground yields paint-only thickness in µm. Cross-render only if those fields, orientation, units and datum can be independently reconciled. Performance and physical validation belong to their existing receipts.

## Optional Motion IO fixture

The exporter covers only the development pressure-ramp specimen. It schedules commands on a 5 ms timeline and retains the seed, pitch, path and source identity. It uses `NEW_ARTWORK`, `SET_RANDOM_SEED`, `SET_BRUSH`, `POINTER_PRESS/MOVE/RELEASE`, `SAVE` and `BOOKMARK`. Frame offsets describe fixture timing. Actual wall-clock timing and oil response are pending validation. Motion IO is a separate application. Its frame JSON and stdout completion protocol differ from Pro WebSocket messages. WebSocket file events require 8.3 or later and 8.4 uses loopback and restricts file paths. `rotate_multi_color_brush` is documented as Motion IO only. `show_wet` is WebSocket only. The documented fluid `SIMULATION` event applies to watercolor, inks and water. [JSON events](https://www.escapemotions.com/products/rebelle/motionio_doc/reference/json_events_reference/) · [Pro WebSocket manual](https://www.escapemotions.com/products/rebelle/manual/8.4/starting-painting/websocket/)

Offline validation can use an explicitly illustrative preset string. For execution use an authorized Motion IO 8.2+ installation, substitute its actual version and existing oil preset path, and create a fresh empty absolute output directory on that host. Prefer a preset whose visible mark width can be reproduced. The version gate checks the supplied version and supported fixture shape offline.

```sh
python evaluation/rebelle_events.py export work/paint-comparison/rebelle \
  --version 8.4 --preset 'Example/Replace with installed oil preset' \
  --size-px 40 --vendor-output /absolute/empty/vendor-output
python evaluation/rebelle_events.py validate work/paint-comparison/rebelle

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
python evaluation/rebelle_events.py capture-check \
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
