# Spreading and scraping with the painting knife

Reserve the blade for a shape that benefits from a smooth face or a distinct scraped edge. Use the flat for softer transitions. On a seascape, place a short light plane on the crest and let the surrounding brushwork carry the wave.

## Three gestures

- **Spread a loaded plane.** Start with a knife 24 material pixels across the width and 14 pixels deep on a 2× canvas. Load it to 0.85 of its 150-unit capacity. With the width axis across the path, use lean 0 and pressure around 0.84. Draw one short pass and inspect the finish before repeating. For a broken highlight over relief, reduce pressure and turn toward the edge. Use a trial mark to locate where the ground crowns make contact.
- **Scrape a channel.** Wipe completely. Use absolute lean around 0.95 and pressure near 1.0. Choose the lean sign to put the bearing edge over the intended line. Cross a fresh coat over set underpaint and inspect the channel and forward lip. A firm set coat limits removal. The pass can leave a thin workable film in a valley or next to the lip.
- **Print recovered color.** Lift from the scrape and move to a clean part of the canvas. Without loading or wiping, lay the face down at around 0.8 pressure and make a short receiving stroke. Wipe before returning to a clean palette color. A wipe discards the specified fraction of the retained material.

The stroke points are `[ms, x, y, pressure, angle_deg, lean]`. The angle rotates the width axis clockwise in the canvas plane. Lean narrows the footprint and offsets it to one side. A positive lean at angle 90° offsets the footprint left. Pressed reversals turn the moving front and can rework their own fresh deposit. A full lift interrupts the contact and starts a new touchdown without emptying the knife.

## Reproduce the panel

From the repository root, run the following commands with the integrated knife engine.

```sh
python3 bench/painting_knife.py /tmp/bristle-knife
python3 paint.py texture-replay /tmp/bristle-knife/panel.json /tmp/bristle-knife/panel.zip --every-ms 45
python3 bench/painting_knife.py --refine /tmp/bristle-knife-refined
python3 paint.py relief-replay capture /tmp/bristle-knife/panel.json /tmp/bristle-knife/native \
  --after 7 --at 26 --every-ms 45
python3 paint.py relief-replay render /tmp/bristle-knife/native /tmp/bristle-knife/panel.mp4 \
  --cpu --long-edge 480 --fps 24 --speed 1.3 --hold 1.5
python3 -m unittest discover -s tests -p test_painting_knife.py -v
```

The panel includes a broad face and a light edge, a crossing of tagged blue and red followed by a receiving stroke, and a scrape through a fresh warm layer over a set blue layer. A separate set-only swatch receives the same edge treatment. The pressed and lifted return files follow the same outward path and examine the paint received after the return. The measurement file keeps native surface heights, tracer quantities, material accounting, and paired RGB and height hashes at the designated checkpoints. The panel and raking view read the same final state. The mapped ground uses a 40 µm paint unit and 0.1 mm saved material pitch for the native-height replay path.

The blade is rigid, with one tapered footprint and one retained mixture. The wet material above the modeled working plane can move ahead of the contact or collect on the blade. The shared layer rules govern how much is accessible. Below the plane, a loaded blade can release into the gap where it bears on the surface. The contact coefficients and the corrugated test ground are qualitative.


## Cloud measurements

The panel reads from top left to bottom right. The face and light edge share a color and equal starting loads. Below them are the two-color crossing and its clean receiving site. The lower swatches show the scrape over set underpaint and the separate set-only control.

![Normal view of the native knife panel](evidence/painting-knife/panel.png)

![The same native panel under raking light](evidence/painting-knife/panel-rake.png)

The FFrames CPU render includes 67 paired native states from the first spread through scraping at a saved pitch of 100 µm. It plays for 4.25 seconds at 24 fps. [FFrames replay](evidence/painting-knife/panel-fframes.mp4)

The normal kernel was `08b20e6b1eeb2fdc`. The half-step comparison changes the maximum movement subdivision from 0.72 to 0.36 simulation units. It keeps the 0.10 mm pitch, the pose times and the contact coefficients. The normal and half-step runs use the same width and depth. [Saved panel](evidence/painting-knife/panel.json) · [Native measurements and engine ID](evidence/painting-knife/measurements.json) · [Half-step measurements](evidence/painting-knife/half-step.json)

- The loaded face at 0.84 pressure left 1,059 pixels above 1 µm and transferred 85.34 native volume units. The edge at 0.42 pressure and 0.72 lean left 408 pixels above 1 µm and transferred 6.94 units. The face and lighter edge include different ground conditions. The latter runs over a synthetic corrugation whose crests interrupt the mark.
- The wiped blade picked up 63.62 units across the two fresh colors and pushed 10.91 units directly. The crossing thinned overall and locally rose by up to 0.82 µm. Its retained load contained tagged blue and untagged red. The clean receiver got 60.36 units of mixed paint, including 28.66 units of blue tracer. At half step, pickup was 65.24 and direct displacement 13.21. Local height gains remained visible, with 2 pixels gaining more than 0.25 µm, down from 44. The detailed ridge footprint remains sensitive to sampling.
- Edge scraping reduced mean paint thickness over the set undercoat from 28.74 to 22.17 µm. The RGB distance to the original undercoat fell by 44% in that patch. The lower layer’s tagged inventory held steady. The set-only scrape, after a 52-second wait with the 4-second working clock, collected zero and preserved the exact RGB and height hashes. Halving the movement step reduced fresh-layer pickup from 43.45 to 37.40 units while preserving the set control.
- The total inventory and tracer checks use an absolute tolerance of 0.001 native volume units. The largest observed donor residual was 0.0000011 units. The study and saved journal reproduced identical tiled RGB and height captures, and the native disk checkpoint reopened with the same retained knife inventory.

| Return through the outward mark | Pickup | Pickup at half step | Blue donor on receiver | Blue donor at half step |
| --- | ---: | ---: | ---: | ---: |
| Continuously pressed | 20.20 | 21.53 | 82.70 | 83.97 |
| Lift and land | 19.94 | 21.18 | 83.15 | 84.43 |
| Straight continuation | 0.06 | 0.10 | 63.23 | 62.46 |

Both returns cover 12 material pixels (1.2 mm) and use the same edge attitude on the inward leg. The receiver includes paint from the original charge as well as paint recovered on the turn. The contrast with straight continuation shows that the short pressed turn can access freshly deposited material from the same action. The small difference between pressed and lifted pickups depends on this gesture, including the pressure changes through the lift. Wet scraping on the test panel can leave closely spaced bands. Judge the coherence of the mark and where it exposes the lower color at painting size.
