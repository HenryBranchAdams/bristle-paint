# Studio lighting on a fixed paint surface

The FFrames results below used the original panorama adapter. A later test on the four studio commissions traced the pale bands on nearly level paint to the panorama’s pole. FFrames now evaluates the panel illumination analytically. The new comparison includes the old and corrected studio views on the same four surfaces. [Compare the paintings](../../paintings/studio-commissions/replay/README.md)

Keep `current-v1` as the normal viewing and export profile. `studio-v2` is available for comparison in the browser and FFrames. It softens some of the hard reflections in the browser close-up while leaving the main color masses clear. In FFrames the stronger environment first made the quiet water and sky mottled. Reducing its gain from 0.75 to 0.18 softened that pattern, and at close range it still competes with the painted ridges. Keep the original FFrames light for a quiet surface. These are engineering observations from two native states. Independent visual judgments are pending.

![Matched browser and FFrames lighting profiles](evidence/studio-lighting/profiles.jpg)

## One source and named views

The visual runner captured *Cutbank at Dusk* at revision 51 and the brush–knife–pad coupon at revision 4, with paint still in place. The browser scene reads the existing wire snapshot. FFrames reads a one-sample tiled archive made directly from the same bytes. Both preserve native unlit RGB, physical surface height, pitch and datum. The coupon uses 100 µm pitch and the painting uses 50 µm. The highest site in the painting measured 739.49 µm above datum, with 682.02 µm from the underlying ground at that same site. The shader leaves that peak at its saved height. [Native hashes and results](evidence/studio-lighting/receipt.json)

| Profile | Use |
| --- | --- |
| `current-v1` | Existing browser and FFrames settings. A CPU still from the retained relief case matched the previous PNG byte for byte. |
| `studio-v2` | A broad neutral environment, softer key and weaker relief shadows. Browser and FFrames use the same versioned procedural radiance recipe with different prefilters and gain. |
| `motion-v1` | Current lighting with wider clearcoat highlights for moving close-ups. [Motion test](Output-fidelity.md#soft-highlights-in-moving-close-ups) |
| `neutral-v1` | Unlit albedo viewed through the renderer. A separate light direction changed zero pixels in both scenes and both renderers. |
| `raking-v1` | A low directional key that makes relief easier to see. The flat control, with the same lighting and color, changed 222,127 and 144,806 close-up pixels in the browser. The respective FFrames values were 115,575 and 84,308. |

The analytic panorama contains two broad white sources over a dim neutral room. The catalog defines the sources and their gain and is retained by hash. The dielectric paint settings stay fixed. The browser uses Three.js prefiltered environment lighting and a 512 px PCF key shadow for studio. FFrames uses its equirectangular environment and a 1024 px soft key shadow. The camera's perspective field of view and world directions agree. Framing, ambient response, environment filtering, shadows and rasterization differ. `studio-v1` retains the stronger initial environment for reproducing the comparison.

## Motion, cost and color fidelity

The browser compared five views with coordinated 8° to 16° tilt and changing key direction. Three cycles of snapshot replacement and neutral-to-original profile changes restored identical pixels. Each measured studio cycle retained 9 geometries, 7 textures and 5 shader programs. Current retained 1 geometry, 2 textures and 2 programs. The Soft highlights profile has the same resource counts as Current across three replacement cycles. Switching back to Current restores its exact rendered pixels. On this SwiftShader run the warm render-call timings were close to the browser timer's resolution. They do not establish a throughput difference. The FFrames CPU detail stills used about 0.7–0.9 s per public CLI call, including startup and PNG writing.

Both FFrames sweeps decoded all 12 frames. The H.264 stream reported 4:2:0 and limited-range BT.709. The relight test establishes light independence. In a top-down 1:1 flat neutral still, rendered RGB differed from the direct native plane by a mean 0.52 code values on the painting and 1.80 on the coupon. Maximum channel differences were 64 and 79 at sharp transitions. The preview still goes through texture sampling and antialiasing. Issue [#26](https://github.com/HenryBranchAdams/bristle-paint/issues/26) should test the sample footprint and registration with known color steps, then check scale and video encoding separately.

## Reproduce

From the repository root, use the [visual evaluation dependencies](../../evaluation/VISUAL.md) and the [FFrames adapter prerequisites](../../integrations/fframes/README.md). The paired experiment also uses FFmpeg and ffprobe for the decoded sweep check.

```sh
python evaluation/evaluate.py run work/lighting-native visual-corpus
python evaluation/studio_lighting.py work/lighting-native work/lighting-study
```

Use `--browser-only` for the browser receipt on a host without FFrames. The output holds the original native overview and close-up, paired render views, source and profile hashes, control deltas, and the short FFrames motion tests. Render with `paint.py relief-replay still CAPTURE IMAGE --profile studio-v2` or select **Studio** in the browser. [Profile catalog](../../integrations/web-viewer/src/render-profiles.json)
