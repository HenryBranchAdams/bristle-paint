# Paint color and viewing resolution

Keep the native unlit RGB plane and the paired height field when comparing renderers or export settings. Color is stored as RGB8 sRGB. The free surface includes the ground and uses the archived pitch and datum. Canvas color and relief stay on the same native pixel centers.

| Path | Color, sampling and encoding |
| --- | --- |
| Native PNG and preview | The engine can read unlit or render native light. Downsampled previews decode RGB to linear, average the covered native block, then encode to sRGB. The historical PNG writer leaves the sRGB interpretation implicit. Its existing pixel and container behavior is preserved. |
| Browser | The viewer uploads the unlit plane as an sRGB texture, uses linear magnification and trilinear mip minification, shades in linear light and presents sRGB. Neutral turns off lighting and tone mapping while retaining view filtering. Captured Chrome PNGs in the chart had no explicit color chunk. |
| FFrames relit still | Registered albedo, native mesh and normals use the frozen sample. Lighting and exposure are set by the appearance profile. Relit output has antialiasing and sRGB code values. `legacy-v1` preserves the prior PNG. `srgb-still-v1` writes the same decoded RGBA with an explicit sRGB chunk. |
| FFrames native proof | `native-grid-v1` writes the unlit native RGB tiles directly, with an sRGB chunk. It uses the original grid and rectangle. Use a separate raking image to inspect relief. |
| FFrames short video | H.264 4:2:0 with limited-range BT.709 matrix, primaries and transfer in the checked files. Chroma subsampling and quantization can change color near narrow saturated edges. The video is an appearance preview. Keep the native files for registered measurements. |

Still receipts record output profile settings and hash, appearance, actual output dimensions, and registration. With a known capture origin they also report the crop in source canvas pixels. A 1200 px image from the 600 px test simulates the same material at the same pitch.

## Known color and tile controls

On the 600 × 300 synthetic chart, all ten gray patches matched at their centers in the neutral browser view and in the FFrames 300, 600 and 1200 px stills. Each FFrames view held a monotone transition across the neighboring sharp step. At 600 px, the two intermediate gray values were 105 and 239 on a 0-to-255 edge. A trial with antialiasing disabled in the software rasterizer left an uncovered pixel. That path was discarded. Direct native proof matches all 180,000 color pixels exactly, including a separate offset crop crossing both tile boundaries. The tagged relit still changed container bytes and held every decoded color pixel. [Chart and profile receipt](evidence/output-fidelity/receipt.json)

The [fixed-painting studio comparison](Studio-lighting.md) exercises neutral, relief and camera movement with the same bases. Its fine FFrames close-up still shows the prepared-ground mottling under the experimental studio lighting. Keep `current-v1` for ordinary export. Exercise production close-ups and GPU timing separately before making stronger claims about stability or cost across backends.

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
