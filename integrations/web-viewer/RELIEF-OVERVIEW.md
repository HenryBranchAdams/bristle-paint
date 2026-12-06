# Texture-relief overview

Select `createViewer(host, { reliefGeometry: 'texture' })` or append
`relief=texture` to the live viewer's existing query string. The standard
displaced mesh remains the default for silhouette, shadow and macro work.

The overview draws two triangles. Its material uses four neighboring
native heights to shade each fragment; the height field honors the chosen
finish and registered ground. Patch updates change only the affected CPU
height rows. The standard profile uploads the height texture as one image per rendered
batch. The overview intentionally does
not displace geometry or cast relief shadows. It is not pixel-identical to
the displaced mesh.

This changes geometry allocation, not the BRSL wire format or limits. The
default texture budget is 1,048,576 sites, and BRSL is currently capped at
4,194,304 sites, below 4K UHD's 8,294,400 sites. No 4K/60 fps claim is made.

Build with `npm run build`, then run `npm test` and
`npm run test:browser` (set `CHROMIUM` if necessary).

## Provisioned 4K live capture

Pass `--live-uhd` alongside `--live-assets` and open the printed URL. The
server validates at most 8,294,400 native sites including the crop halo, and
the viewer selects texture relief automatically. For example, on a 3840 ×
2160 journal: `python3 paint.py serve painting.sqlite --context --live-assets
integrations/web-viewer/dist --live-uhd --live-metrics` (one command). Standard
transport, vertex and default texture budgets are unchanged. This reuses
BRSL v1/v2 byte layout; older readers still reject oversized captures, so
rebuild the viewer assets from the matching checkout. This profile increases
capture resolution, not the viewport's display pixel budget or canvas-axis
limits.

Run the native-engine-to-Chromium smoke with `BRISTLE_TEST_UHD=1 npm run
test:browser` after `npm run build`. On one Mac run the new fixture rendered
its initial 3840 × 2160 native capture and a 129,494-byte stroke patch. The
prepared first response was 91,238,759 bytes (87.0 MiB) without restored ground.
One run measured 1.77 GiB maximum RSS for the Python/native server (1.84 GiB
peak footprint); Chrome is additional. Browser backing arrays alone are
roughly 182 MiB at this size (87 MiB committed planes plus 95 MiB for three
texture source planes), before incoming buffers and GPU texture storage;
restored ground and resynchronization raise the peak. These are single-session
measurements on a synthetic journal, not general-purpose hardware minimums.
The server encodes a full fallback only when a client misses the patch
baseline, sharing one immutable cached full per revision across requests.
Initial and full-only publications are still encoded eagerly. On one Mac run,
the same 129,494-byte stroke patch encoding stage went from 632 ms with an
eager fallback to 1.6 ms without it; native extraction and comparison still
took 375 ms and 123 ms in that run, respectively. The test verifies a
prepared-v2 recovery returns the same visual result. On the UHD profile, tile updates accepted between draws share a capture-local
bounding rectangle. Each resident paint texture receives one rectangular
upload, and each mipmapped texture regenerates its mipmaps once. The viewer
uses a full upload for a new or globally invalidated texture, or when the
rectangle covers over a quarter of the capture or over four times the total
accepted tile area. Empty updates require no texture transfer. After WebGL
context restoration the viewer rebuilds its textures and studio environment
from retained state. This test does not demonstrate 60 fps.
