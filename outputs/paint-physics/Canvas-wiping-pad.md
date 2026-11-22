# Canvas wiping pad

Use a named pad for lifting and thinning wet paint. Add this to a saved mapped-ground study's configuration alongside its brushes.

```json
"tools": {"pad": {"kind": "pad", "width": 38, "depth": 22, "capacity": 95}}
```

Width and depth are saved material pixels along and across the pose angle. Capacity is bulk native paint volume. Saturation is retained volume divided by that capacity. As saturation rises, a pad picks up less. A loaded pad can leave a weak print where the surface does not fill its pickup demand, especially on a blank receiver. This is bulk paint transfer. The coefficients are qualitative.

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
