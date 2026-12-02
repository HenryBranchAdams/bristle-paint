# Controlled paint behavior

[Protocol v1](paint_comparison.v1.json) is a development aid for issue #27. It fixes six specimen operations and one local painting passage. The existing visual corpus supplies selected Bristle checkpoints. Preserve visual-return and visual-sound as holdouts. Real paint specimens with measured conditions remain the physical reference. Commercial application documentation describes controls and conventions.

1. Use the protocol's operation, intended technique and common motion sample. Keep the full canvas and a registered 1:1 detail rectangle. Record input path, pressure and time, brush and preset, approximate load/wipe, source colors, elapsed wet time, seed, physical pitch or unknown, ground and backing. Preserve before states where available.
2. Measure visible mark width perpendicular to the travel direction across three locations on the body at constant pressure. Use the median and record the positions and visibility criterion before inspecting the tail. Match canvas extent and physical pitch where known. Width tolerance is 15% and scale tolerance is 5%. Treat input commands as commands. Force, viscosity, charge mass and deposition are engine-specific.
3. Keep the default-preset pass with only geometry/size adjusted for width matching. Allow up to three separately logged tuned attempts per app/operation. Record intentional setting changes and why the selected attempt was chosen. Preserve the default pass and label unavailable controls, substitutes and unknowns.
4. Export unlit or least-shaded color, a blank backing where possible, and separate native relief. Record channel encoding, orientation, units, datum and conversion assumptions. Save a neutral and raking view from the same geometry and fixed camera. For the sweep retain three registered azimuths. Review using the existing marks, material, edges, defects and painting composition rubric. Record the specific location, view, differences and uncertainty. Distinguish preference, native invariants and timing.
5. For Painter use a named Thick Paint preset and record media controls, load convention, layer setup and reduction/drying behavior. For Fresco record the Live Oil brush and persistent-wet behavior. Manual tracing with unavailable pressure/timing is a partial match. Use the same framing and capture steps, record unsupported operations, and keep input files, app versions, rights, exports and checksums with the capture. [Painter Thick Paint controls](https://product.corel.com/help/Painter/540111162/Corel-Painter-en/Corel-Painter-Thick-Paint-Media-controls.html) · [Fresco oil workflow](https://www.adobe.com/learn/fresco/web/realistic-oil-painting)

## Score the registered horizontal oil-flat stroke

Use the two independent, full-canvas native reference exports and a Bristle journal. The registered stroke uses a flat white 320 × 260 canvas at 254 dpi, a 40 px flat, one load of #425D62 and a seven-event, 555 ms horizontal pressure ramp. Each reference directory supplies `blank.png`, `finished.png` and the unlit `layer-color.png`. Preserve the corresponding native bump and event logs with each capture. Freeze the Bristle candidate before inspecting the reserved run.

```sh
python evaluation/score_oil_flat.py verify-journal work/reference-1 work/reference-2 work/stroke.sqlite work/replayed-flat
```

This command uses the current native engine and a read-only journal snapshot. It checks physical pixel pitch, canvas extent, white native blank, zero native ground and paint height, flat head, nominal brush size, full-width single-color load, pressure displacement, seed 2026 and recorded pressure ramp. The new output directory contains the untouched blank, native finish, unlit RGB, paint-only float height in µm, the journal revision and hashes for the exported fields and six reference images in `replay.json`, and all scores in `scores.json`. Confirm the intended flat preset in the journal and the reference app's preset, ground, size, load convention and event log separately. Use a Python environment with NumPy and Pillow and the usual native build prerequisites.

The footprint earns up to 40 points for intersection over union at 12% of the unlit white-to-pigment projection. Finished appearance earns 40 points from the signed RGB changes against each engine's own blank. Texture earns 20 points from mean absolute changes in that blank-subtracted luma at vertical spacings of 1, 2 and 4 px. Both endpoints must fall inside the reference mask. Appearance and texture use one minus the sum of absolute differences divided by the sum of both magnitudes. Two zero inputs earn full credit. All calculations use native 8-bit sRGB codes.

For discovery with existing Bristle exports, run `python evaluation/score_oil_flat.py score work/reference-1 work/candidate`. The candidate directory supplies `blank.png`, `finished.png` and `unlit.png`. Use `repeat REF1 REF2` to measure repeatability and `verify REF1 REF2 CANDIDATE` to check frozen fields. The second capture supplies the held-out texture mask. Each component must reach its measured repeat points minus 2, 2 or 1 point respectively, before rounding. The verification commands exit 0 when all three pass, 1 for a measured miss and 2 for invalid input. This benchmark applies to the registered horizontal pull.

### Experimental flat and film response

The 40 px pressure-ramp candidate uses `"brush_heads": {"flat": "oil-flat-v3"}` and the separate study-level `"oil_film_response": "layered-coverage-v1"`. The head seats over 32.5 ms under increasing pressure. The film setting converts local effective paint thickness to optical coverage and obtains pigment from the deposited wet and cured layers. Its physical thickness scale comes from the mapped ground or charge calibration. Reloading a brush leaves previously deposited colors in place. The registered finish uses `oil-relief-v1` at 225° azimuth, 10.5° elevation, ambient 0.296875, slope gain 1 and wet depth 16.5 µm.

| Archived second capture | Released oil-flat-v2 | Both experimental settings | Components passing on candidate |
|---|---:|---:|---|
| Original 555 ms pressure ramp | 90.932 | 95.259 | Footprint, appearance, texture |
| Light straight | 91.496 | 96.398 | Footprint, appearance, texture |
| Long release | 87.640 | 90.493 | None |
| Reverse | 90.647 | 94.470 | Footprint |
| Curve | 84.657 | 85.024 | None |
| 44° reverse at 67% pressure | 80.747 | 79.408 | None |
| 44° reverse at 74% pressure | 82.204 | 80.061 | None |

The optical fit used only the original first capture. All seven second captures had previously been seen in other studies. The original candidate's component scores are 38.2474/40, 38.0165/40 and 18.9952/20 against repeat-adjusted minima of 38.0000, 37.9717 and 18.9773. The released column uses its registered default finish. Four gestures have a measured footprint deficit even at the best possible optical cutoff for their frozen deposit. A matched wet two-color factory Flat crossing also still differs in the strength of the second pigment. These limits keep the candidate experimental. Use the registered journal verifier above for the original ramp.

The stationary-pressure and directional knife studies use separate registered gestures. Both experimental tools can be selected when creating a journal. [Native evidence and reproduction](evidence/rebelle-oil-tools/README.md)

The wet Blend comparison isolates the pigment moved by a receiver stroke. The experimental barrel-oriented contact was scored on four independently repeated angle-and-pressure combinations. [Native Blend fields and reproduction](evidence/rebelle-blend/README.md)

### Relight a saved oil deposit

Render the [eight-pass Flat study](../studies/oil-cast-shadow.json) with `python3 paint.py render studies/oil-cast-shadow.json shadow.png`. At 254 dpi the tallest deposit is 688 µm. Its shadow changes 7,493 bare-paper pixels against the same local relief light with casting disabled.

Current studies use oil relief and cast shadows in their default finished view. For a matched comparison, record the lamp used for each capture. Use the same revision, free-surface height, unlit RGB and physical pixel pitch for both observations. The following `observe` request works on a journal with a mapped ground. For the control, omit `cast_shadow` from the light and keep the rest of the request identical.

```json
{"op":"observe","light":{"model":"oil-relief-v1","azimuth_deg":225,"elevation_deg":10.5,"ambient":0.296875,"slope_gain":1,"wet_depth_um":16.5,"cast_shadow":{"azimuth_deg":230,"azimuth_halfwidth_deg":0,"elevation_low_deg":2.2,"elevation_high_deg":11,"direct_fraction":0.63}}}
```

The cast light reads the full height field, including raised ground and paint outside the requested crop. Azimuth points toward the source. The elevation interval controls the soft edge, and `direct_fraction` controls how much linear light can be blocked. Save the light in `canvas.light` to reproduce it on journal export and rendering. This example was fitted to shadow-on and shadow-off renders of one Flat and one Round oil deposit. Compare the shadow on bare paper separately from reflection changes within the paint.

### Physical reference for the canvas finish

The everyday oil light uses 4% of the ground's relief for shading and the full deposited paint thickness. That fraction is an artistic setting. To calibrate it, start with actual primed cotton and a smooth panel coated with the same primer. Mark registration points and record both supports before painting. Pull one flat across each with the same oil, brush load, speed and force. Rotate a second piece of cloth 90° before painting it, keeping the brush direction fixed. The weave then changes direction independently of the bristle grooves. Repeat on fresh samples. Include bare support, a thin passage and a loaded ridge. Record the age of the wet paint at capture.

Use a fixed camera, RAW exposure, color and scale references, and measured light directions. Capture parallel- and cross-polarized views for gloss and diffuse color. Register a noncontact height scan before and after deposition. Reserve one fresh pull and a light direction before fitting. Compare weave contrast along warp and weft, ridge height in micrometres, and the highlight position and width under the reserved light. Set tolerances from repeated physical pulls and instrument uncertainty before looking at the reserve. Inspect at actual painting size first, then at native resolution. Rebelle's repeat captures answer the separate question of application parity. [Delft color, height and gloss acquisition](https://doi.org/10.1145/3317949)

## Steady-pressure Round

Replay one registered `round-relief-02` journal and both native Rebelle 8 Pro 8.4.1 capture packets at the same pressure. Use a new output directory.

```sh
python evaluation/score_oil_flat.py verify-round-journal --pressure 65 work/round-65/run-1 work/round-65/run-2 work/round-65.sqlite work/replayed-round-65
```

The principal series uses 25, 52, 65, 67 and 79 percent. A new whole-percent level can use the same protocol and independent capture receipts. The ten recorded poses follow y130 from x50 to x250 in 500 ms and release at x265 at 538 ms. The seeded 40 px brush uses journal identifier `flat` with head `round-v1`. Use the registered single load on flat white 320 × 260 at 254 dpi. The reference directories supply the original `capture.json`, `events.json`, opaque blank and finished PNGs, `blank-layer.png`, `layer-color.png`, `blank-height.exr` and `paint-height.exr`. The verifier checks the two run identities, vendor event stream, source fingerprints, empty paint layers, ground, preset, stored loading, dimensions and pointer timing. The acquisition receipts record the Pro greeting and build. The actual paper-only PNG must also be opaque white. Qualifying repeats require nonempty, interior paint alpha and nonnegative bump, at least .95 support intersection over union for each field, and a maximum two-pixel difference in each bounding-box edge. Account entitlement and live brush-load readback were unavailable.

The command retains the current engine’s white blank, unlit pigment, native finish and paint height, alongside the journal and capture fingerprints. It accepts compatible public journals and the registered, instrumented finite-belly baseline. Other experimental kernels require their matching replay programs. In `scores.json`, `verification` holds the three visual gates described above. `round_pressure` reports median painted span, mean filled fraction, visible pigment projection and all 260 height samples across eleven-column sections centered at x95, x135, x175 and x215. The body measurement sums each height column over all rows and averages columns x90–220 inclusive.

For the pressure response, the frozen 52% discovery body anchors are 22,198.93702290076 encoded bump units per column for Rebelle and 1,320.326717674271 summed µm per column for the finite-belly Bristle Round. These same divisors apply to every pressure. They preserve relative growth without assuming a physical unit for Rebelle bump. The bulk gate compares the normalized Bristle and reserve results using the absolute reference-repeat difference plus 0.05. Exit 0 requires the bulk gate and all three visual gates. Exit 1 retains measurements for a missed gate. Invalid input exits 2.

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
