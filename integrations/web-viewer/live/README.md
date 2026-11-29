# Live paint surface

The optional bridge publishes the current native paint surface from the same
session process that accepts JSON-line actions. It uses [the native surface
contract](../SURFACE.md) and Python's standard library. The browser controls
camera and lighting locally.

## Build and start

From a checkout with both the browser renderer and the live bridge:

```sh
cd integrations/web-viewer
npm ci
npm run build
cd ../..

python3 paint.py serve /tmp/live-paint.sqlite --oil --context \
  --live-assets integrations/web-viewer/dist --live-crop 12 40 110 40
```

Use a crop that covers the area you plan to paint. Without a crop the bridge
captures the whole canvas, subject to the wire capture limit and the renderer's
geometry budget. With an existing journal, pass its path and omit `--oil`.
Use a physically mapped ground. An unmapped ground or an oversized capture
produces an explicit startup error. Serve a dedicated viewer build directory.

Open the `http://127.0.0.1:PORT/?live=1` address printed to stderr. The same build opens the recorded fixture when the live query is omitted. Connect with the
address as printed. The port defaults to an available local port and can be
set with `--live-port`. The command keeps JSON-line responses on stdout and
accepts ordinary actions on stdin. Use the existing artist client, enter
actions one line at a time, or run the automated sequence below. Send
`{"op":"quit"}` or close stdin to stop. Closing the page cancels its fetch and
disposes the viewer. The session can continue painting with the page closed.

Omit `--live-assets` for ordinary serving.
While a live viewer is attached, send edits through the session that started it.
Other sessions can read the journal. An edit through another session is
rejected until the live owner closes.

## Transport and recovery

- `GET /surface` returns the latest complete binary frame. The viewer requests `Accept: application/vnd.bristle.surface.v2` for a registered ground on full snapshots. Clients without this media type receive the v1 wire format. Supply
  `?after=<epoch>.<sequence>` for a confirmed displayed base. The server offers
  its retained patch if that exact base matches, returns HTTP 204 if the
  displayed state is current, and otherwise serves a complete frame.
- `connectLiveSurface({apply, status})` polls sequentially at a 200 ms interval
  by default. `apply(ArrayBuffer)` atomically applies a complete wire message
  and returns the displayed `{epoch, sequence, revision}`. The endpoint's full
  frames can select a new epoch. An application or connection error preserves
  the displayed frame and triggers a fresh full request. The status callback
  receives the connection state and the last displayed stamp. The returned
  cleanup function cancels the sole fetch and its retry timer.
- Capture runs on the session owner after a successful commit. Encoding runs
  on a worker with one replaceable pending capture and one in flight. The
  server retains the latest full frame and at most one patch. Four handler
  slots and a bounded listen backlog limit concurrent connections. A blocked
  socket cannot hold the session's capture or publication lock. Shutdown
  closes active sockets before joining the workers.
- Reconnect starts with a full frame. Session startup, changes to identity or
  layout, and history replacement start a new epoch. A skipped base recovers
  with a full frame. Duplicate or failed journal edits do not publish a
  committed update. A successful commit can publish a zero-tile patch to
  advance the stamp when both fields are unchanged.
- The server binds IPv4 loopback and exposes the configured viewer build and
  surface. It has no browser action endpoint. This is a local integration for
  committed actions, including wait/settling. Preview cadence and frame size
  depend on the capture and client. GPU, mobile, and non-Chromium behavior were
  outside the measured browser run.

## Reproduce the acceptance run

Run from the repository root. Python tests exercise the real native session,
including direct field equality, settling, failed actions, encoder coalescing,
stale patches, skipped-base recovery, generation change, transport bounds,
and shutdown. The Node test exercises browser recovery and cancellation with a
transport stub.

```sh
python3 -m unittest discover -s integrations/web-viewer/live -v
node --test integrations/web-viewer/live/test_client.mjs
```

The browser receipt uses the viewer package’s Playwright dependency.
`CHROMIUM` defaults to `/usr/bin/chromium` and accepts a local Chrome or
Chromium executable. Build the receipt assets and pass them with an output directory.

```sh
npm --prefix integrations/web-viewer run build -- --mode receipt --outDir dist-receipt
CHROMIUM=/usr/bin/chromium \
  node integrations/web-viewer/live/browser-receipt.mjs \
  integrations/web-viewer/dist-receipt /tmp/bristle-live-receipt
```

The runner starts a temporary blank native session using the shared study with
leveling enabled. It sends load, brush, knife, pad, and a 100 ms wait through
the session's normal JSON-line interface. It waits for the displayed revision
after each commit, moves the camera and light at the final revision, reloads
to check full-snapshot reconnection, and checks that shutdown leaves the last
complete surface visible. `--live-metrics` logs extraction, comparison and
encoding, and socket writes on stderr. The runner separately measures
`Engine.apply`, browser request timing, and synchronous browser application. It
compares the viewer’s accepted RGB and height planes after patch application
and after recovery with direct native fields from the same journal revision.
Browser application timing includes frame decoding and CPU-side viewer work.
The PNGs capture the resulting render.

## Measured Linux desktop run

This archived run used the cloud branch’s standalone test page before the fixture and live demos shared one entry point.

Live source `6adc4386861e4062fcda2527589e1c27d6f88963` and renderer
`c4840f47307f5be4c9da5c102671d379a86b02fa`. Headless Chromium
156.0.8078.79 on x86-64 Debian 13, Intel Xeon Platinum 8573C, ANGLE SwiftShader
WebGL2. The browser viewport was 1200 × 760 at device pixel ratio 1. The
native canvas was 160 × 150 with view `[12,40,110,40]`, capture
`[11,39,112,42]`, 100 µm pitch, and 20 µm ground datum.

Overview used tilt 14°, azimuth 90°, zoom 1, aimed at the crop center.
Grazing used tilt 72°, azimuth 90°, zoom 2.6, with the same aim. The
directional light used azimuth 240.4°, elevation 46°, intensity 2.2 and
fill 0.75. The alternate grazing capture used light azimuth 110°.

| State | Revision | Simulation ms | Extract ms | Encode ms¹ | Sent bytes | Browser apply ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ground | 0 | — | 10.080² | 0.420 | 33,286 | 15.7 |
| Load | 1 | 0.159 | 0.900 | 0.459 | 378 | 0.6 |
| Brush | 2 | 12.348 | 0.746 | 0.774 | 21,889 | 2.3 |
| Knife | 3 | 18.682 | 0.951 | 0.826 | 21,889 | 6.0 |
| Pad | 4 | 11.873 | 0.767 | 0.673 | 25,475 | 1.5 |
| Wait | 5 | 1.341 | 0.943 | 0.661 | 21,890 | 0.7 |
| Reconnect | 5 | — | — | — | 33,289 | 9.4 |

¹ Full frame and optional patch encoding together, with tile comparison
separately measured at 0.226–0.252 ms for action revisions.
² Initial extraction includes lazy native engine initialization.

Server body writes took 0.013–0.138 ms. Chromium recorded 1.965–4.151 ms
from request start to last byte on loopback. Those figures exclude the time
spent waiting for the next poll. Browser apply timings exclude GPU completion.
A software-rendered desktop run leaves mobile, hardware GPU, and other browser
performance unmeasured. The Vite build reported a 524 kB JavaScript chunk
(135 kB gzip).

The leveling control set `capillary_rate=0.003`, `yield_threshold=0` on a
temporary copy of the shared study. The wait changed physical height relative
to the pad revision. The native test compares the recovered wait frame's
color and float32 height bytes directly to the same committed engine. The
browser run also detected a changed image after the wait. Camera and light
actions changed the screenshot while revision 5 and the session inventory
remained fixed.

[Ground overview](evidence/ground-overview.png) ·
[Brush overview](evidence/revision-2-overview.png) ·
[Knife overview](evidence/revision-3-overview.png) ·
[Pad overview](evidence/revision-4-overview.png) ·
[Wait overview](evidence/revision-5-overview.png) ·
[Wait grazing](evidence/rest-grazing.png) ·
[Wait with light moved](evidence/rest-grazing-light-110.png) ·
[Raw measurements and journal digests](evidence/receipt.json)


## Combined build on Apple Silicon

The unified production page ran the brush, knife, pad and 100 ms settling
wait on Chrome 157 through Apple Metal. The browser advanced through
revision 5, reloaded to a full snapshot, and retained the last complete
surface when the bridge closed. The final browser payload SHA-256 was
`91c138dbe95393b460a0d470f73f5224e5726fa9d1931ec5d664101d8c1e930a`.
It matched a direct paired native read from the same committed revision.
When rendering the fixture, the browser applied action updates in
0.2–0.7 ms of CPU work. The 33,289-byte recovery snapshot took 2.6 ms.
Loopback requests reached their last byte in 0.73–1.07 ms. The 200 ms
poll interval remains separate. [Receipt](evidence/apple-metal.json) ·
[Settled native relief](evidence/apple-metal-settled.png)

In a full-canvas run, the bridge restored the 600 × 300 *Cutbank at Dusk*
journal at the original revision 51. Replaying the saved history on cold
start took 16.7 seconds. After that one restore, paired extraction
took about 5 ms, encoding about 13 ms, and browser application about
17 ms for the 1.26 MB snapshot. Camera and light updates stayed local.
[Full-size browser view](../evidence/apple-metal/cutbank.png)
