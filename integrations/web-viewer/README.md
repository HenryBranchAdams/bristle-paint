# Bristle Paint web viewer

This Vite demo displays the checked-in native brush, knife and pad sequence.
Select a state, drag to orbit, scroll or pinch to zoom, and rotate the key light.
The close-up aims at the transition from knife ridges to the wiped passage.
Flat height and unlit color are independent controls.

```sh
cd integrations/web-viewer
npm ci
npm run dev
npm run typecheck
npm test
npm run build
```

Open the URL printed by Vite. The build emits the demo and five binary fixture
assets under `dist/`. Use Node 20.19+ or 22.12+ with npm. The browser requires
WebGL2. The static viewer builds and runs without Python. The same build can observe an existing paint session. [Live session setup](live/README.md)

## Viewer API

Import `createViewer` from `@bristle-paint/web-viewer` within a bundler that
handles TypeScript, or from `src/index.ts` in this integration. Supply an
element with a nonzero width and height. The viewer owns its canvas and renders
on changes, independently of fixture loading or a live connection.

```ts
import { createViewer } from '@bristle-paint/web-viewer'

const viewer = createViewer(host, {
  maxVertices: 600_000,
  maxTexels: 1_048_576,
  maxDisplayPixels: 2_073_600,
})
viewer.loadSnapshot(initialFrame)
const displayed = viewer.applyUpdate(nextFrame)
viewer.setCamera({ tilt: 14, azimuth: 90, zoom: 1 })
viewer.setLight({ azimuth: 240.4, elevation: 46 })
viewer.setDiagnostics({ flat: false, unlit: false })
viewer.setAppearance('raking-v1', 'fresh-oil-v2')
viewer.dispose()
```

Both frame methods take an `ArrayBuffer` or byte view containing exactly one
complete [BRSL frame](SURFACE.md). `loadSnapshot` requires a full frame.
`applyUpdate` accepts a full snapshot or a paired patch and returns
`{ epoch, sequence, revision, digest, nativeMs }` for the displayed state,
including when delivery is stale. Use the returned epoch and sequence as
the live poll cursor. A rejected frame leaves the last accepted state
displayed. On `ResyncRequired`, obtain a fresh full frame. Pass
`{ replaceEpoch: true }` as the second argument only when a full frame
comes from an authoritative selection or reconnect. Drop queued messages
from the previous stream when selecting a new epoch.

The viewer opens with **Fresh oil · Studio**. A BRSL v2 snapshot carries the registered ground for a thickness-dependent finish. A v1 snapshot receives a uniform unvarnished finish at its recorded height. Choose **Raking** to inspect the same paint under a hard light. For an archived appearance use its original profile, such as `setAppearance('current-v1')`. Pass `'fresh-oil-v2'` as the second argument for Fresh Oil under any named light. It keeps the full paint thickness and displays 4% of the registered ground relief, using the restored ground when available. The prior `'fresh-oil-v1'` finish keeps the full registered ground under the same light.
[Matched motion test](../../outputs/paint-physics/Output-fidelity.md#soft-highlights-in-moving-close-ups)

Camera tilt is in degrees away from top-down. Azimuth starts to the right and
runs toward the bottom of the canvas. The render camera keeps canvas north
up, including at oblique azimuths. `zoom` multiplies the fitted camera scale,
and `aim: [x, y]` sets its target in fractional native pixel coordinates
measured from the original canvas edges. Pass `aim: undefined` to center.
The light uses the same azimuth convention, with elevation above the surface.
`render()` draws immediately for readback or measurement. `metrics()` reports
raw Three.js counts, drawing-buffer dimensions, and the camera eye and target
in metres.

## Save and restore the interactive camera

`getCamera()` reads the live orbit, including mouse, wheel and pinch changes.
It returns a detached, JSON-serializable `CameraState` with `version: 1`,
`tilt`, `azimuth`, `zoom` and `aim`. Before the first snapshot it returns
`null`. Use `restoreCamera(saved)` before or after loading that snapshot.
Restoration accepts the full gesture range, including zoom and tilt beyond
the existing `setCamera()` authoring limits. An invalid payload or unknown
version throws `RangeError` without changing the view.

The camera is perspective with a north-up canvas and a target at world
elevation zero. Tilt is in degrees from above the canvas. Azimuth starts to
the right and turns toward the bottom, with values reported in [0°, 360°).
Zoom is the ratio of fitted distance to live eye–target distance. On viewport
resize or restoration onto another visible rectangle, the viewer recomputes
the fit from the visible dimensions, physical pitch and viewport aspect.
The relative zoom is clamped only if the new geometry reaches a dolly limit.
A null aim follows the center of the visible rectangle. An explicit aim keeps
its absolute, fractional coordinates from the original canvas edges,
including on cropped views. An accepted replacement epoch resets to the
default view. Apply a saved pose afterward if that replacement should use it.
Ordinary paint patches retain the view.

`onCameraChange(listener)` delivers the latest changed view at most once per
animation frame. It includes programmatic changes and gestures. A fit-only
resize with the same saved values is quiet. The listener receives no
immediate event on subscription. Subscribe before loading the first snapshot
to receive the initial view, or call `getCamera()` explicitly. Reapplying the
same snapshot is quiet. The returned unsubscribe is idempotent, and disposal
removes all listeners and queued delivery.

```ts
import { createViewer } from '@bristle-paint/web-viewer'
import type { CameraState } from '@bristle-paint/web-viewer'

const viewer = createViewer(host)
const stored = localStorage.getItem('paint-camera')
viewer.loadSnapshot(initialFrame)
if (stored) {
  try {
    viewer.restoreCamera(JSON.parse(stored) as CameraState)
  } catch (error) {
    if (!(error instanceof SyntaxError || error instanceof RangeError)) throw error
  }
}
const unsubscribe = viewer.onCameraChange(camera => updateCameraReadout(camera))

function closeViewer() {
  const latest = viewer.getCamera()
  if (latest) localStorage.setItem('paint-camera', JSON.stringify(latest))
  unsubscribe()
  viewer.dispose()
}
```

## Physical surface and budgets

World X points right, Z points down the canvas, and Y is elevation. World
X/Z zero is the center of the visible rectangle. Native centers sit half a
pitch inside the cells, with a half-cell edge extension at the perimeter.
The 100 µm fixture pitch and stored ground-inclusive elevations are converted
to metres. The 20 µm datum is provenance and is already reflected in the
stored elevations. Normals use physical differences from the captured halo
and one-sided differences at canvas edges.

A single sRGB texture covers the registered capture, including its halo.
One mip chain spans all patch rectangles, so patch boundaries cannot become
independent texture-filter boundaries. Geometry and normals stay numeric.
Updates refresh changed color and the affected neighborhoods of the
existing mesh. The implementation copies paired CPU planes and reuploads
the existing dynamic attributes and texture mip chain for nonempty patches.
This implementation uses one native mesh at every zoom level.

Geometry and captured texture budgets reject oversized snapshots before
allocating render resources. The texture axis limit also respects the
WebGL2 implementation. Drawing resolution is capped by the pixel budget,
device pixel ratio and the WebGL viewport limit. The supported render pitch
range is 0.000001–1,000,000,000 µm. Tune the budgets for the target device.

## Reproduce the browser checks

With the dev server running, use installed Chromium or install the
Playwright Chromium binary with `npx playwright-core install chromium`.
Omit `BRISTLE_CHROMIUM` when using Playwright's installed binary.

```sh
BRISTLE_CHROMIUM=/usr/bin/chromium BRISTLE_SWIFTSHADER=1 \
  npm run test:browser -- /tmp/bristle-browser-evidence
```

Omit `BRISTLE_SWIFTSHADER` to use the browser's default graphics backend.
The check captures the pad overview, grazing close-up, its flat-height
control, and a 12°/318° north-up view. It checks pointer orbit, independent
diagnostics, exact unlit sRGB readback, stale and replacement cursors, and
resource counts across repeated updates and releases. The camera check
exercises mouse orbit, wheel, two-finger pinch, resize, extent replacement,
callback cleanup and JSON restoration into a new viewer. At the same
viewport it requires eye and target agreement within 1 nm and a maximum
rendered difference of one channel code. Start Vite with `--mode receipt`
to also compare the captured viewer's native RGB and float32 heights. `npm test` verifies
wire errors, the final engine digest, registration, physical scale, halo
gradients, and exact patched positions and normals against full rebuilds.

## FFrames comparison

The browser source is the checked-in Linux engine fixture from `78398e1`,
painting `brush-knife-pad`, revision and sequence 4 at 970 ms. The canvas is
160 × 150. The visible native rectangle is `[12,40,110,40]` and measures
11 × 4 mm. The capture is `[11,39,112,42]`. The final RGB bytes followed by
the heights hash to
`c311a26e04ede1b12c9a69f95bacc904e7483c8eaddfe3de2cfb67f52accbe13`.

Run from the repository root to use the exact same captured bytes in
FFrames. The repacker uses the existing archive writer and does no engine
replay. This avoids float differences from building the native engine on
another platform. Sample 4 is the pad state.

```sh
python3 integrations/web-viewer/fixtures/fframes_reference.py /tmp/bristle-fframes-exact
python3 paint.py relief-replay still /tmp/bristle-fframes-exact /tmp/pad-fframes.png \
  --profile current-v1 --sample 4 --long-edge 1120 --tilt 12 --camera-azimuth 318 --light 240.4 46
```

The CLI fits its own camera to the crop. To reproduce the browser framing
exactly, use the FFrames custom scene API with the viewport and camera
vectors below. Use perspective FOV 26°, up vector `(0,0,-1)`, near
0.0000117047 m, far 0.128752 m, no height multiplier, and sample 4.
The symmetric fixture halo makes the origin of the FFrames raster
coincide with the browser view center. The custom FFrames scene also
draws the halo at the perimeter, so compare the common visible area. The 72° grazing view needs a custom scene because
the FFrames still command accepts tilts through 45°. Add `--flat` for the
CLI's flat-height control.

This historical comparison uses metalness 0, roughness 0.73, clearcoat 0.10, and a white
key at 240.4° azimuth and 46° elevation. The browser uses Three.js light
intensities of 2.2 directional and 0.75 ambient, with no tone mapping,
exposure scale of 1 and sRGB output. FFrames uses sun intensity 1.23 and
ambient 2.35 with linear tone mapping and a soft shadow map. RGB filtering uses a continuous GPU mip
chain in the browser and native-coordinate mip footprints in FFrames.
These profiles allow comparisons of registration and relief under a shared
light direction. The different BRDF, filtering, exposure and shadow paths
can change pixel brightness, highlight shape and crease visibility.

The comparison below used the same final payload and native scale, both at
12° tilt, 318° camera azimuth, and a 315° key at 32° elevation. The browser
shows the entire north-up panel with a dark margin. FFrames fits more
tightly to the crop. Both show the scraped tracks at left and the wiped
region at right. The browser's darker output reflects its exposure and
shading settings. [Chrome image](evidence/apple-metal/browser-rake.png) ·
[FFrames image](evidence/apple-metal/fframes-rake.png)

## Cloud browser receipt

Captured on Linux x86-64, Intel Xeon Platinum 8573C, with headless Chromium
156.0.8078.79, WebGL2 and ANGLE SwiftShader software rendering. Desktop
viewport was 1120 × 540 CSS pixels at DPR 1, with a 1120 × 438 drawing
buffer. The mobile layout and touch check used a 390 × 844 CSS pixel viewport
at DPR 2 with a 780 × 1328 drawing buffer and no horizontal overflow. It
used the same software backend. Physical mobile devices, other graphics
backends and larger native surfaces were outside this measurement.

| Pad view | Tilt / azimuth | Eye in metres | Aim in metres | Capture |
| --- | --- | --- | --- | --- |
| Overview | 14° / 90° | (0, 0.010666963, 0.002659573) | (0, 0, 0) | [PNG](evidence/pad-overview.png) |
| Grazing | 72° / 90° | (0.0007, 0.001306609, 0.004021330) | (0.0007, 0, 0) | [PNG](evidence/pad-grazing.png) |
| Grazing, flat height | 72° / 90° | (0.0007, 0.001306609, 0.004021330) | (0.0007, 0, 0) | [PNG](evidence/pad-grazing-flat.png) |
| North-up at oblique azimuth | 12° / 318° | (0.001698592, 0.010753283, −0.001529419) | (0, 0, 0) | [PNG](evidence/pad-north-up.png) |

Flat height retains the painted stripes and wiped area while removing the
specular relief and displaced profile. At 318° azimuth, the full panel
stays in view with canvas north up. The browser also verified pointer orbit
and reported no page or console errors.

These are 60 desktop samples per view after 10 warm-up frames, varying key
azimuth by ±8° with no arriving paint frames. Render time includes the
light update and `gl.finish()`. Animation interval is the time between
`requestAnimationFrame` callbacks in this headless environment and was
substantially longer than the measured render call.

| View | Render + finish median / p95 | Animation interval median / p95 |
| --- | ---: | ---: |
| Overview | 0.4 / 0.5 ms | 66.7 / 116.6 ms |
| Grazing | 0.5 / 1.1 ms | 66.6 / 83.4 ms |

The native mesh draws 9,102 triangles. Thirty cycles through an authorized
1 × 1 replacement and back through all fixture updates held at one
geometry and two counted textures. The second shader program appeared
when switching to unlit and was reused. After disposal the geometry and
program counts were zero. Three.js still reported one shared BRDF lookup
texture in its counters, and Chromium confirmed the disposed viewer's
WebGL context was lost. The replacement's unlit RGB read back within one
RGB8 code per channel, with background outside its new bounds.


## Apple Silicon acceptance

Chrome 157.0.8103.80 used WebGL2 through ANGLE Metal on Apple M1 Pro. The
automated browser test ran the 1120 × 540 desktop viewport and the 390 ×
844 emulated mobile viewport. It verified fixture navigation, pointer
orbit, local lighting, flat-height and unlit controls, same-patch normals,
and 30 full-replacement cycles. The geometry count stayed at one during
replacement. Disposal released the surface geometry and shader programs
and lost the viewer-owned context. The no-error browser checks included
page identity, a rendered canvas and the fixture revision selector.

The 9,102-triangle fixture on the 1120 × 440 drawing buffer had a 0.10 ms
median and 0.20 ms p95 overview render plus `gl.finish()`. The grazing
view measured 0.30 ms median and 0.70 ms p95. The headless animation callback
interval was 16.7 ms median in both views. These values describe the fixture
and machine tested. Actual mobile hardware remains unmeasured.
[Browser receipt](evidence/apple-metal/browser.json) · [Narrow viewport](evidence/apple-metal/mobile.png)

The browser also opened the full 600 × 300 *Cutbank at Dusk* journal at
revision 51. Its largest observed height was 739 µm above the datum at
site (87,119). The saved ground already measured 682 µm at that site.
The grazing view makes this and other narrow features visible in the
actual material relief. [Full painting in the viewer](evidence/apple-metal/cutbank.png) ·
[Grazing close-up](evidence/apple-metal/cutbank-grazing.png)
