# Seeing the surface beneath an opaque color

A flat area of color can cover every thread and still show the weave under a side light. The engine can now illuminate the actual upper surface at each sample, including the ground, set paint and mobile paint. An agent can move the lamp between observations of the same wet stroke. The default artist setup retains its previous lighting. The directional view is available for inspection.

## What the lamp reveals

![Three opaque fill controls and four prepared-canvas strokes under conventional depth shading, uniform fill and two opposite directional lamps](evidence/surface-light/Surface-light.png)

The first three rows contain the same volume of opaque paint over two crossing waves in the ground. The upper surface follows the ground, fills half the valleys, then fills them level. The unlit pigment color is identical at every sample in all three. With the lamp 25° above the surface and 40% uniform fill, the standard deviation of the green channel falls from 3.65 to 1.91 to 0.00 code values. Reversing the lamp reverses the lit sides of the ridges. The previous depth shading gave 0.00 on the conforming coat and 0.38 on the level fill. It could show relief at the wrong interface. The native incline test also checks slopes at three material pitches, the canvas boundary, single-pixel crops and near-horizontal light. [Native controls](../../tests/wet_rework.cpp) · [Height, material hashes and lighting measurements](evidence/surface-light/coupons.json)

The remaining rows replay a loaded pull, a lightly loaded pull, and the same pull over wet or set paint. Each was also run on a smooth support. All four views agreed exactly in material and bristle-state fingerprints within each of the eight strokes. The body of the loaded pull contained paint throughout on both supports. Its final 5th-to-95th-percentile height span was 29.4 µm on smooth and 59.9 µm on the prepared proxy. The new light makes the irregularities in the prepared ground visible around and through the stroke. The ridged, parallel brush tracks remain visible in the loaded passage. The physical depth scale and primer tooth are assumptions for this setup. [Matched surface benchmark](../../bench/surface_light.py) · [Independent coverage and backing-contrast measurements](Loaded-body.md)

## Can this light predict how a photographed canvas changes?

The RealRTI collection includes a handheld acquisition of a canvas painting labeled *Fattori* and a dome acquisition labeled *Marina*. We used the source JPEGs and their supplied light directions. The authors identify these as paintings on canvas. Their media, preparation, paint age, physical pixel pitch and per-lamp irradiance are unverified here. The Rijksmuseum's visible and raking views of *The Night Watch* give a separate oil example where textured underpaint also affects where a later brushstroke lands. [RealRTI specimen metadata](https://github.com/Univr-RTI/RealRTI/blob/6f0eb851691ff660316b6fe4ed762ad816e6fd04/info.txt) · [Acquisition study](https://link.springer.com/article/10.1007/s00371-020-01910-9) · [Rijksmuseum study, Figure 2d/e/j](https://www.nature.com/articles/s40494-025-01874-w)

For each specimen we reserved every fifth light direction in file order, starting with image 00. From the other 39 or 38 views, we estimated surface slopes from luminance and integrated them to a single height map. The height is relative to the lateral pixel scale. Each physical model fitted its own color from the training views. The lamp directions and measured colors of the reserved images stayed out of the fits. The native renderer then lit the same reconstructed patch from each reserved direction. The central 160 × 160 source crop retained native JPEG sampling. Scores use its inner 144 × 144 pixels. This tests illumination on an inferred surface. It provides no stroke, deposit volume or measured height for the mark.

| Mean absolute RGB error on ten reserved lights each, 0–255 | Constant training image | Flat surface with directional light | Inferred relief with directional light |
| --- | ---: | ---: | ---: |
| Fattori, handheld | 21.13 | 17.01 | 16.93 |
| Marina, dome | 19.18 | 10.68 | 10.41 |

The inferred relief improved six directions on Fattori and four on Marina against the flat prediction. At Marina's lowest reserved elevation (9.8°) it increased error from 16.92 to 22.28. The plate shows the lowest and middle reserved elevations on each canvas. Predictions use fixed exposure throughout. [All light directions, per-image scores and crop coordinates](evidence/surface-light/photographed-lamps.json)

![Reserved photographs at low and middle lamp elevations on two canvas paintings, with flat and reconstructed-relief predictions](evidence/surface-light/Photographed-lamps.png)

A separate diagnostic used brightness on the eight-pixel border of each reserved photograph to estimate a single exposure multiplier. With that extra observation, flat and relief errors on the unseen interior fell to 9.25 and 8.91 on Fattori and 3.04 and 2.70 on Marina. A constant training image with the same adjustment scored 8.65 and 3.04. This establishes sensitivity to intensity normalization. Surface gloss, spatially uneven illumination, occlusion, inferred geometry and camera response can also affect the residual. A physical test should capture a matte gray reference beside the wet stroke under both lamps, register measured height to the photographs and repeat after the paint sets. A cross-polarized view would help isolate the diffuse component. [Photo comparison code](../../bench/canvas_relighting.py)

## Agent and replay

To inspect the current material from another direction, send this observation to the headless session. It reads the current revision and returns a separate preview.

```json
{"op":"observe","light":{"azimuth_deg":180,"elevation_deg":25,"ambient":0.4}}
```

Azimuth points toward the lamp, measured from image right toward image down. Elevation is measured above the canvas plane. Ambient is the uniform fraction of the incident light. Use 1 for unshaded pigment color. To save a lighting choice with the painting, put the same three-field object in `canvas.light` in the study. The ground map supplies physical height and lateral sample spacing. The renderer estimates the free-surface normal at each material cell, applies diffuse cosine lighting in linear RGB and then resolves the requested preview size. Gloss, cast shadows and interreflection remain open. The finite-film pigment renderer shares the same lamp, and the two-backing measurement uses uniform light for opacity. [Public command and journal tests](../../bench/regression.py) · [Replay and material verification](evidence/surface-light/verification.json) · [Previous artist journal, paired backings and independent pigment projection](evidence/surface-light/view-checks.json)

To reproduce the comparison:

```sh
python3 bench/surface_light.py
python3 bench/canvas_relighting.py /path/to/RealRTI
python3 paint.py regress --strict-reference
```

The photograph benchmark needs NumPy, Pillow and the authors' original `item5` and `item6` directories. The engine itself uses its existing Python and C++17 runtime.

The bounded replay benchmark exports each native color frame and the free-surface height sampled at that same instant. It saves the height plane in micrometres with an aligned directional preview. The final wiped pass painted 13,398 crop sites whose unlit RGB remained unchanged. The directional preview also changed by less than two RGB codes at those sites. A 370 ms wet rest changed the height at almost 30,000 sites. These controls keep relief, lighting and visible pigment independently measurable. [Bench and reproduction](../../bench/native_texture_replay.py) · [Replay verification](evidence/surface-light/native-replay.json)

## Export a textured passage

`texture-replay` reads a gesture study or the verified action chain from a journal. `--after` selects the painting state for the opening frame. `--at` selects the last action to replay. The complete canvas and history contribute to the material state. Only the requested rectangle is written. The lamp defaults to the saved canvas light when present. Pass azimuth, elevation and ambient to `--light` to relight the passage without changing its paint. The older standalone benchmark and its archive format remain available above.

```sh
python3 paint.py texture-replay painting.sqlite passage.zip --journal \
  --after 40 --at 48 --crop 120 160 320 240 --every-ms 40 --light 180 25 .55
```

Each numbered frame contains native `albedo.png`, `directional.png` and `free_surface_um.npy`. The height plane records the upper surface in micrometres on `height_xywh`, with one neighboring cell on each available side of the color rectangle. The root `ground_um.npy` uses the same rectangle. Manifest timing uses the actual motion samples and a separate starting action-clock time. Timed actions record their finalized state at the action boundary. If a stroke changes the surface at touchdown, the archive includes that native frame at local time zero, after the preceding state at the same timestamp. Resting waits record interior frames when leveling is active. At most 240 frames and 128,000 color sites per frame are supported. Select a shorter passage, use a smaller crop, or increase `--every-ms` for larger sequences.

The 50 µm Counterweight region replayed 466 actions before capturing the seven closing marks on accumulated paint. Its 450 × 260 crop produced 78 frames over 2.778 seconds of modeled motion, including all seven touchdowns. Recomputing the lighting from each stored height plane and its color gave identical RGB in all 78 frames. Using the final height for an earlier frame instead changed at least one channel by five or more codes at 2,261 sites, with a maximum difference of 36. The retained regional boundary affects paint near its edges throughout replay. Re-exporting the saved regional journal gave an identical 69 MiB archive. The repeat took 126.9 s including rebuilding the first 466 actions and peaked at 210 MiB resident. [Video comparison](evidence/surface-light/Counterweight-glint-replay.mp4) · [Frame and data receipts](evidence/surface-light/counterweight-glint-replay.json) · [Native comparison](evidence/surface-light/Counterweight-glint-replay.png)

The public regression compares study and journal archives byte for byte. It matches RGB and height at the opening, a crossing, a resting wait and an instantaneous dab to ordinary replay. It also checks the zero-time touchdown against the native sample, the changing surface during the wait, and rejection of a broken journal.

The whole 376-action *Thaw at Dusk II* journal produced 27 frames for its last five marks. The native crop was 310 × 185 pixels. Two separate exports were byte-identical. On the timed export, replay and extraction took 83.0 s and used 335 MiB peak RSS. All 27 frames had different height planes. Recomputing the light from each frame's own stored heights exactly matched every RGB sample. Holding the final height fixed changed as many as 190 sites by at least five RGB codes in an earlier frame. [Full-journal replay receipt](evidence/surface-light/thaw-ii-replay.json)
