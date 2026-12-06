# Texture-relief overview

Select `createViewer(host, { reliefGeometry: 'texture' })` or append
`relief=texture` to the live viewer's existing query string. The standard
displaced mesh remains the default for silhouette, shadow and macro work.

The overview draws two triangles. Its material uses four neighboring
native heights to shade each fragment; the height field honors the chosen
finish and registered ground. Patch updates change only the affected CPU
height rows. The height texture is uploaded as one image per rendered batch
(Three's partial upload path requires RGBA). The overview intentionally does
not displace geometry or cast relief shadows. It is not pixel-identical to
the displaced mesh.

This changes geometry allocation, not the BRSL wire format or limits. The
default texture budget is 1,048,576 sites, and BRSL is currently capped at
4,194,304 sites, below 4K UHD's 8,294,400 sites. No 4K/60 fps claim is made.

Build with `npm run build`, then run `npm test` and
`npm run test:browser` (set `CHROMIUM` if necessary).
