# Canvas wiping pad

Use a named pad for lifting and thinning wet paint. Add this to a saved mapped-ground study's configuration alongside its brushes.

```json
"tools": {"pad": {"kind": "pad", "width": 38, "depth": 22, "capacity": 95, "pickup_allocation": "proportional"}}
```

Width and depth are saved material pixels along and across the pose angle. Capacity is bulk native paint volume. Saturation is retained volume divided by that capacity. As saturation rises, a pad picks up less. A loaded pad can leave a weak print where the surface does not fill its pickup demand, especially on a blank receiver. This is bulk paint transfer. The coefficients are qualitative.

Proportional pickup shares capacity over the workable paint the pad can reach. In a centered 28 × 22 px dab on a symmetric film, a 5-unit pad lifted 2.5 units from each half. The archived rule lifted 5 from the upper half. Saved studies and journals that omit the setting use the archived rule and reproduce their original marks. The [regression fixture](../../tests/fixtures/pre-pad-allocation.sqlite.gz) was created by the release at `cc4fbcc`.

## Artist recipe

1. Lay a thin wet earth color over a light ground. Use a clean pad at 0.32 pressure for a small lift. Check the print before trying another contact. Turn the pad to aim its long axis, or use a small signed lean to bear on one side.
2. Use a timed drag at 0.9 pressure to thin a passage. With the long axis across the direction of travel, a wider strip passes under the pad. Make the upper color fresh if you want to uncover a set lower color. A swipe along the direction of a light or edge can leave enough upper color to soften the transition.
3. Clean the pad between pulls when a fresh lift matters. The `wipe` operation empties the named tool into the disposal ledger. To lift on the canvas, use a `stroke` with that tool. A smaller cleaning fraction deliberately leaves carry for a later print.
4. After lifting, load a brush and rebuild the part of the edge that needs body. Use a lower pressure near the transition to leave some of the exposed passage visible.

```jsonl
{"op":"stroke","tool":"pad","points":[[0,144,43,0.32,90]]}
{"op":"wipe","tool":"pad","fraction":1}
{"op":"stroke","tool":"pad","points":[[0,244,43,0.9,90],[540,344,43,0.9,90]]}
```

## Reproduce the panel

Run from the repository root.

```sh
python3 bench/canvas_wiping_pad.py work/canvas-wiping-pad
python3 paint.py serve work/canvas-wiping-pad/panel.sqlite --study work/canvas-wiping-pad/study.json <<<'{"op":"quit"}'
python3 paint.py relief-replay capture work/canvas-wiping-pad/panel.sqlite work/canvas-wiping-pad/native --journal --after 16 --every-ms 40
python3 paint.py relief-replay render work/canvas-wiping-pad/native work/canvas-wiping-pad/native.mp4 --cpu --light 220 22
```

The study uses the saved mapped primed ground and 50 µm pitch of `studies/artist-flat.json`. The top row contains the light dab and a separate drag. The second row has ochre over a set blue passage, followed by repainting. The third row leaves a set paint control and space for a later transfer print. The bottom row supplies paint to load the pad. The generator saves revision names, normal views, native raking-light views and a measurement report. The relief replay uses the captured free-surface heights in micrometres.

## Panel measurements

The fixed blue underlayer and set control rested for 150 seconds with a 12-second open-time setting. The fresh ochre upper passage lost 4.72 µm of mean free-surface height in the registered window, dropping from 22.28 to 17.56 µm. The same window measured 16.47 µm before the upper coat, and the wiped color moved closer to the saved blue underlayer. Repainting brought the mean height back to 22.12 µm. The matched pressure gesture on the set row left its RGB and height unchanged.

Repeating the light-ground drag after an additional 0, 12, 36 and 150 seconds yielded 19.003, 7.258, 0.996 and 0 native volume units. A clean brush crossing the isolated set row picked up zero paint and left the amount field unchanged.

| Contact or cleaning | Native volume |
| --- | ---: |
| Light dab retained | 1.656 |
| Separate drag on the light ground retained | 19.003 |
| Long drag retained | 94.997 of 95 capacity |
| Loaded pad printed on a blank receiver | 0.986 |
| Cleaning sent to disposal | 94.011 |
| Clean pad printed on a separate blank receiver | 0 |

The tests require total and tagged-donor accounting to close within 0.003 native volume units per action. The largest total error at the measured panel milestones was 0.0001. A short back-and-forth removed 8.793 units. Refining its movement sampling changed the result by 0.005 units and 0.015 µm RMS height. A brief lift at the reversal changed the result by less than 0.001 units in this already-thinned window.

[Normal and raking-light before and after](evidence/canvas-wiping-pad/Before-and-after.png) · [Native raking-light preview](evidence/canvas-wiping-pad/Native-raking-preview.mp4)

The FFrames capture held 74 paired color and free-surface height samples at 50 µm pitch. FFrames rendering in the pad cloud checkout requires build prerequisites that were unavailable there. The published preview uses the engine's directional renderer and shows the captured states at 25 fps. Regenerate that preview with the native fields and the same light.

```sh
python3 paint.py texture-replay work/canvas-wiping-pad/study.json work/canvas-wiping-pad/directional.zip \
  --crop 112 20 480 260 --after 16 --every-ms 40 --light 220 22 .4
unzip -q work/canvas-wiping-pad/directional.zip 'frames/*/directional.png' -d work/canvas-wiping-pad/preview
ffmpeg -framerate 25 -pattern_type glob -i 'work/canvas-wiping-pad/preview/frames/*/directional.png' \
  -vf 'tpad=start_duration=0.7:stop_mode=clone:stop_duration=0.7:start_mode=clone' \
  -c:v libx264 -crf 20 -pix_fmt yuv420p -movflags +faststart work/canvas-wiping-pad/preview.mp4
python3 tests/test_canvas_wiping_pad.py
```

[FFrames lifting and set-only controls](evidence/canvas-wiping-pad/Pad-lift.mp4) · [Combined painting](Knife-pad-integration.md)
