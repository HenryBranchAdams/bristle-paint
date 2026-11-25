# Paint color and viewing resolution

Keep the native unlit RGB plane and the paired height field when comparing renderers or export settings. Color is stored as RGB8 sRGB. The free surface includes the ground and uses the archived pitch and datum. Canvas color and relief stay on the same native pixel centers.

| Path | Color, sampling and encoding |
| --- | --- |
| Native PNG and preview | The engine can read unlit or render native light. Downsampled previews decode RGB to linear, average the covered native block, then encode to sRGB. The historical PNG writer leaves the sRGB interpretation implicit. Its existing pixel and container behavior is preserved. |
| Browser | The viewer uploads the unlit plane as an sRGB texture, uses linear magnification and trilinear mip minification, shades in linear light and presents sRGB. Neutral turns off lighting and tone mapping while retaining view filtering. Captured Chrome PNGs in the chart had no explicit color chunk. |
| FFrames relit still | Registered albedo, native mesh and normals use the frozen sample. Lighting and exposure are set by the appearance profile. The default `srgb-still-v1` writes antialiased RGBA with an explicit sRGB chunk. `legacy-v1` writes the same pixels with the historical encoder. |
| FFrames native proof | `native-grid-v1` writes the unlit native RGB tiles directly, with an sRGB chunk. It uses the original grid and rectangle. Use a separate raking image to inspect relief. |
| FFrames short video | H.264 4:2:0 with limited range, BT.709 primaries and matrix, and the sRGB transfer function. Earlier exports declared a BT.709 transfer. Color-managed playback darkened midtones. Chroma subsampling and quantization still affect narrow saturated edges. [Four encoded painting checks](../../paintings/studio-commissions/replay/README.md) |

Still receipts record output profile settings and hash, appearance, actual output dimensions, and registration. With a known capture origin they also report the crop in source canvas pixels. A 1200 px image from the 600 px test simulates the same material at the same pitch.

## Known color and tile controls

On the 600 × 300 synthetic chart, all ten gray patches matched at their centers in the neutral browser view and in the FFrames 300, 600 and 1200 px stills. Each FFrames view held a monotone transition across the neighboring sharp step. At 600 px, the two intermediate gray values were 105 and 239 on a 0-to-255 edge. A trial with antialiasing disabled in the software rasterizer left an uncovered pixel. That path was discarded. Direct native proof matches all 180,000 color pixels exactly, including a separate offset crop crossing both tile boundaries. The tagged relit still changed container bytes and held every decoded color pixel. [Chart and profile receipt](evidence/output-fidelity/receipt.json)

The original fixed-painting studio comparison exercised neutral, relief and camera movement with the same bases. The four commission replays later isolated a pole artifact in FFrames' panorama lighting and tested the analytic panels against eight nearly level normals. [Original comparison](Studio-lighting.md) · [Panel correction and finished films](../../paintings/studio-commissions/replay/README.md)

## Reproduce

```sh
python evaluation/output_fidelity.py work/lighting-native/visual-cutbank/51.brsl work/output-fidelity
python paint.py relief-replay still CAPTURE PROOF.png --profile neutral-v1 --output-profile native-grid-v1
python paint.py relief-replay still CAPTURE RELIT.png --output-profile srgb-still-v1
```

See [visual eval prerequisites](../../evaluation/VISUAL.md) for Chrome and the [FFrames integration guide](../../integrations/fframes/README.md) for the encoder. The chart is a renderer control. The saved painting and its journal are independent inputs.

## Finished painting and tool detail across scales

The follow-up retained *Cutbank at Dusk*, the brush/knife/pad coupon, and the held-out *The Last Light on the Sound*. It used the same color, heights, physical pitch and appearance profile for the overview, native and magnified crops, and a short moving light and camera test. The exact unlit proof croppings matched the stored RGB byte for byte. On the antialiased neutral path, the mean per-channel difference between a separate crop and the corresponding rectangle in the full neutral view was 0.027 for *Cutbank*, 1.149 for the coupon, and 0.031 for *Last Light*. The coupon was the most sensitive to crop rasterization. Use the exact proof for registered pixel measurements.

![Fixed native paintings and tool coupon at overview, native crop, and fourfold output](evidence/output-fidelity/scene-scales.jpg)

The 4× painted detail made the taper and mottled prepared relief easier to see. On the held-out scene, a straight edge between the blue and warm passages was already present in the native color, at about x=291. It is distinct from the adjacent x=320 tile boundary. Whole-painting deliveries at 2160 × 1080 used the original 600 × 300 material samples and the same 50 µm pitch. [Raw counts and digests](evidence/output-fidelity/scene-scales.json)

Three repeated 4× stills were byte-stable for each case on each backend. CPU-to-Metal mean RGB differences ranged from 0.30 to 1.11 codes, with localized larger differences at steep or specular details. Median public-CLI times were 0.66–0.72 s on the CPU and 0.67–0.71 s with wgpu/Metal. The measurement includes process launch, cache use and writing a PNG, so it cannot determine steady-state GPU throughput. All three 12-frame sweeps decoded with the declared H.264/BT.709 settings. Human evaluation of highlight stability and visual preferences remains pending.

```sh
python evaluation/relief_scales.py work/lighting-native work/relief-scales
```

Use `--cpu-only` on a system without a supported GPU. The report records the actual selected backend for each still.

## Soft highlights in moving close-ups

The test separated light motion from camera motion on *The Last Light on the Sound* and the brush/knife/pad coupon. It used uncompressed stills of one saved revision across nine evenly spaced poses, matching the native crop, pitch and datum. At each alternating midpoint it measured the largest absolute channel deviation from the neighboring frames' mean. This locates sharp changes in time, including curved highlights and visible edges. It is an inspection measure.

On the painting, CPU rendering at twice the size followed by linear area reduction increased camera-only deviations of at least 16 codes from 27 to 76 sites in 345,600 comparisons. Neutral was exactly invariant to light, and flattening the geometry reduced the light-only peak deviation to one code. A separate controlled FFrames build that set clearcoat amount to zero largely eliminated the sharp deviations. The exposed highlight on existing relief was the stronger cause in this passage. In the neutral coupon, moving the camera still changes narrow color tracks at the sample scale.

**Soft highlights** (`motion-v1`) keeps the ordinary light, paint color, native geometry and clearcoat amount. It broadens the highlight by setting clearcoat roughness to 0.22, a rendering choice tested on these views. Light-only peak deviation fell from 29 to 1.5 codes on CPU and 30 to 1.5 on Metal. Camera-only deviations of at least 16 codes fell from 27 to zero on CPU and 85 to 11 on Metal. The remaining Metal excursions are localized. The coupon rendered nearly identically under both FFrames profiles. Keep `current-v1` as the default and select Soft highlights for animated close-ups where isolated flashes distract from the texture.

![Matched sweep moments under current and soft highlights](evidence/output-fidelity/paired-sweep.jpg)

Both clips use the same 8°–16° tilt, moving key and 120 × 80 native crop. Each decodes to 24 frames at 480 × 320 in limited-range BT.709 H.264. The ridge and painted edges remain visible. On the Mac, median Metal still CLI times in the camera sweep were 0.71 s for Current and 0.73 s for Soft highlights. One earlier Metal `studio-v2` still differed at 317 pixels by at most seven codes. Five repeats matched the original baseline. The tested Current stills were exact across the change. [Current clip](evidence/output-fidelity/current-v1.mp4) · [Soft highlights clip](evidence/output-fidelity/motion-v1.mp4) · [Stills and timing receipt](evidence/output-fidelity/relief-motion.json) · [Encoded output and isolated control](evidence/output-fidelity/motion-verification.json)

```sh
python evaluation/relief_motion.py work/lighting-native work/relief-motion
python paint.py relief-replay render CAPTURE work/soft-highlights.mp4 \
  --profile motion-v1 --crop 240 175 120 80 --long-edge 480 --camera-azimuth 318 \
  --tilt 8 --tilt-to 16 --light 225 39 --light-to 255 52 --fps 24 --hold 1
```

The motion diagnostic uses Metal when available. Use `--cpu-only` for the software comparison. The example crop is from the retained *Last Light* capture.
