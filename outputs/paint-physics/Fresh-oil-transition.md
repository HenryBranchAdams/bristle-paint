# Fresh oil across thin and loaded paint

The experiment tests one finish knob on registered, frozen paint fields. The diagnostic extends the transition from primer to loaded oil from 80 µm to 120 µm. It keeps the smoothstep shape, primer roughness 0.85, loaded slope alpha 0.1033, clearcoat, geometry and lighting fixed. The 120 µm value is a sensitivity test. Selecting a transition for the renderer requires a wet specimen with registered depth and a repeated lamp angle. [Fresh Oil settings](../../integrations/web-viewer/src/fresh-oil.json) · [Original finish and its limits](Fresh-oil-replay.md)

## Physical reference search

The local captures and public studies provide several parts of the comparison. None supplies a fresh, same-paint thin drag and loaded ridge adjacent to bare prepared cloth with spatial and exposure calibration at two measured lamp angles and a repeat. The owner's physical sample and photographs were unavailable in the cloud run. The measured example behind the existing oil endpoint remains the smooth-board Burnt Sienna lobe. [Existing physical evidence inventory](Physical-validation.md) · [Board and canvas comparison](Surface-light.md#the-same-oil-on-a-board-and-on-canvas)

| Reference | What the available data establish | What the fit needs from that specimen |
| --- | --- | --- |
| [Nic Thurman footage](Flick-registration.md) | Same working session with visible cloth and rich versus sparse marks. | Lamp geometry, controlled exposure, repeat frames of the same surface and local wet depth. |
| [RealRTI canvas captures](Surface-light.md#can-this-light-predict-how-a-photographed-canvas-changes) | Multiple light directions and photographs of finished paintings. | A known fresh oil specimen and primer, independent height and scale, and photometric calibration and repeats. |
| [Nishi and Tominaga, Figures 9–12](https://dl.ndl.go.jp/view/prepareDownload?contentNo=1&itemId=info%3Andljp%2Fpid%2F10749056) | Goniometry at multiple incidence angles on applicator films. The nominal 100 and 225 µm thickness comparison uses colored test cards. | Registered brush-drag and ridge widths on the same primed fabric, local wet height and repeat scatter. |
| [Grillini et al. mockup](https://doi.org/10.1371/journal.pone.0303018) · [Raw hyperspectral images](https://zenodo.org/records/10814944) | Unvarnished oil on gesso-primed cotton. The four acquisitions rotate the camera filter under the same illumination, so they constrain polarization. | A second lamp direction and a corresponding repeated, registered wet sample. |
| [Ashbaugh et al. panels, thesis sections 4.1–4.2](https://repository.rit.edu/theses/4571/) | Calibrated angular imaging and 38 mm samples on primed linen and cotton. Oil contains 10:1 oil to Galkyd by weight and was left to set for several weeks. The original data host could not be reached in this search. | Wet same-paint results without the alkyd and drying changes. |
| [Yang and Lin paper](https://doi.org/10.1111/cgf.70295) · [Author's scanner description](https://zemtice.github.io/project/2025/03/06/oil-painting-project.html) | Five LEDs and a calibrated camera produce derived normal, color, gloss and roughness maps. The public project page provides a demo rendered from those maps. | Original, calibrated repeat frames and a specimen ledger showing fresh paint, local depth and exposed primer. |
| [Golden thickness and sheen panels](https://justpaint.org/oiling-out-of-dead-colors-in-oil-paintings-3/) | Raw Umber and Phthalo Green can change sheen in different directions with thickness on polyester film. | Known lamp directions, wet depth and repeat calibration on one prepared cloth. |

## Rind and cloth under the moving key

The rind has 146 µm median paint thickness and the cloth has 34 µm. The longer transition raises the cloth's median roughness byte from 176 to 197. Both recipes assign the same roughness byte to all 29,523 native sites with at least 120 µm of paint. The registered bare control returns identical renders for each lamp angle with both recipes. The FFrames native-grid proof matches the recorded pigment at every site. The WebGL snapshots preserve the recorded pigment, free-surface and ground hashes. [Native fields at the inspected crop](../../evaluation/evidence/finish-transition/native-planes.png) · [Bare primer under both keys](../../evaluation/evidence/finish-transition/bare-primer.png)

Reversing the key from 38° to 218° azimuth at 32° elevation gives the following RMS changes in displayed 8-bit luminance. Repeating the 38° render yields zero changed pixels in both backends. [Measurement receipt](../../evaluation/evidence/finish-transition/result.json)

| Renderer | Rind 80 µm | Rind 120 µm | Cloth 80 µm | Cloth 120 µm |
| --- | ---: | ---: | ---: | ---: |
| FFrames CPU | 13.022 | 13.045 | 2.112 | 2.023 |
| WebGL on SwiftShader | 22.056 | 22.031 | 3.789 | 3.411 |

At 960 × 480 the candidate changes the painting by a mean of 0.61 RGB codes in FFrames and 1.50 in WebGL. Across the 2.5-second sweep, the bright strip on the blue cloth becomes quieter with the 120 µm transition. Reflections still move across the yellow ridges in both finishes. The paired movies put the 80 µm finish on the left and the 120 µm trial on the right. [Delivery-size comparison](../../evaluation/evidence/finish-transition/studio-delivery.jpg) · [Native-scale detail](../../evaluation/evidence/finish-transition/native-scale.png) · [FFrames movie](../../evaluation/evidence/finish-transition/fframes-motion.mp4) · [WebGL movie](../../evaluation/evidence/finish-transition/web-motion.mp4)

## Revision 106 asphalt control

Over 81 frames, the fleck count uses the historical 170 × 130 image crop anchored at (4, 4). A site counts when its Rec. 709 luminance in 8-bit codes exceeds the local 5 × 5 median by more than 30, with a two-pixel boundary excluded. The WebGL projection shows a sliver of background at the left. All counted flecks have 5 × 5 neighborhoods clear of that margin. The FFrames candidate has six more pixel-frames above threshold than the current finish. The maximum per frame for either fresh finish is one. [Decoded frames at the old finish's peak count](../../evaluation/evidence/finish-transition/asphalt.jpg) · [Historical rule](evidence/fresh-oil-replay/measurements.json)

| Renderer | Earlier profile | Current 80 µm | Candidate 120 µm |
| --- | ---: | ---: | ---: |
| FFrames CPU | 367 | 12 | 18 |
| WebGL on SwiftShader | 239 | 0 | 0 |

Keep the 80 µm transition. The diagnostic shows that the cloth response is sensitive to the transition, and the physical highlight width and contrast remain unmeasured for this specimen. The relevant held comparison is a second measured lamp position on the same wet paint. These captures cover software rendering. Hardware WebGL and an independent visual ballot are pending.

## Photograph the missing specimen

1. Rigidly mount primed cloth and record the primer, paint and elapsed wet age. Leave exposed ground next to a dragged film and a loaded ridge from one unmixed batch. Put fiducials and a scale in the canvas plane and acquire registered bare and wet height across the planned measurement transects. Record the actual wet paint thickness above the original ground.
2. Lock the camera, focus, aperture, shutter, gain and color handling. Record camera and lamp positions relative to the cloth, lamp emitter dimensions and distance, and keep a matte gray witness in the frame. Capture linear raw frames at lamp position A, position B, then A again. Move the same lamp on the same radius without moving the cloth or camera. Repeat B if the wet window permits. Record time for each exposure and check clipping and gray-witness drift.
3. Select fixed, scale-registered transects through each region before comparing candidates. Use matched parallel- and cross-polarized images when available to separate the highlight from diffuse pigment and geometric shading. Otherwise estimate the local off-specular baseline on the same transect. Record peak-minus-baseline contrast in gray-normalized linear luminance and the connected highlight width between interpolated half-maximum crossings in µm. Keep repeats, all valid transects, and measurement failures. A clipped peak, unresolved crossing, or high diffuse-baseline uncertainty leaves that width or contrast unscored.
4. Match the rendered shape, camera and one-lamp setup to the coupon for the numerical fit. Use A and the A repeat to fit transition depth with the original endpoint roughnesses fixed. Freeze that candidate and use B to compare its absolute errors with those of the 80 µm transition. Require a decrease in both width and contrast error beyond the measured repeat and registration uncertainty. Review the paired Studio painting and asphalt control before changing the shared default. [Registered height capture](Registered-capture.md) · [Matched visual review](../../evaluation/VISUAL.md)

## Reproduce the renderer diagnostic

Install the pinned viewer packages, the FFrames CPU build dependencies, NumPy and Pillow. FFmpeg with libx264 encodes the WebGL frame sequence and decodes both movies for the asphalt count. The Vite capture driver serves the local viewer to Chromium on loopback. [FFrames build](../../integrations/fframes/README.md#build) · [WebGL capture prerequisites](../../evaluation/VISUAL.md#capture-and-compare)

```sh
npm ci --prefix integrations/web-viewer
BRISTLE_CHROMIUM="$(command -v chromium)" python3 evaluation/finish_transition.py work/finish-transition
```

The runner compiles two temporary copies of the same FFrames adapter and uses two temporary copies of the same Web viewer. The copies differ only in `loaded_depth_um`. The runner rebuilds the adapter for each recipe and uses a private Cargo target and separate Vite caches. Pass `--cargo-seed /path/to/a/built/target` to reuse built dependencies via a copy. The revision and source digests are recorded at the start. The runner checks both the sources and frozen inputs before writing the results. Each pair uses fixed camera and lamp settings within its renderer. The backends have different projection and Studio light implementations, so the image differences are taken within each backend. [Script](../../evaluation/finish_transition.py) · [Pinned captures](../../evaluation/evidence/finish-transition/native/)

The run directory preserves the full-size PNGs, two opposed keys at native scale, a registered detail crop, display maps of the native fields and the original clips and WebGL frames. The receipts record the recipes, field hashes, cameras, lights, software backends and image and movie measurements. The archived run used `467dbc6`. Its two recipes produced distinct executables while the ordinary FFrames executable and eight ordinary Vite cache files kept their hashes through both captures. [FFrames current](../../evaluation/evidence/finish-transition/receipts/fframes-current.json) · [FFrames candidate](../../evaluation/evidence/finish-transition/receipts/fframes-candidate.json) · [WebGL current](../../evaluation/evidence/finish-transition/receipts/web-current.json) · [WebGL candidate](../../evaluation/evidence/finish-transition/receipts/web-candidate.json) · [Verification receipt](../../evaluation/evidence/finish-transition/receipts/verification.json)

The paired viewing clips signal sRGB transfer and BT.709 color. The current runner also writes those tags in separate WebGL clips. Re-encoding all five archived WebGL sequences with the tags preserved every decoded pixel. The archived receipt retains its original encoded file hashes.

*Lemon in Blue* is the integrated replay's revision 154 on the 600 × 300 prepared support, sampled at 50 µm. The cloth region has thin paint throughout. The bare comparison comes from revision 0 of the same oil setup and uses the exact registered ground beneath that cloth crop. The loaded rind and thinner blue passage use the archived study rectangles. The asphalt uses the original journal at revision 106 with the one-site halo around its 152 × 95 view. The recovered RGB and ground match the historical capture, and the recovered free-surface hash differs. The fixture comes from the `70b2db2` replay and its field bytes matched the integrated `3e42b32` replay of the same crop. The earlier capture had 22 native states. Here each sweep holds a single endpoint and uses the same fleck rule. [Lemon journal actions](../../paintings/lemon-in-blue/gestures.jsonl) · [Street journal](../../paintings/studio-commissions/README.md) · [Historical asphalt rule and hashes](evidence/fresh-oil-replay/measurements.json)
