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
python3 paint.py relief-replay capture /tmp/bristle-knife/panel.json /tmp/bristle-knife/native --every-ms 45
```

The panel includes a broad face and a light edge, a crossing of tagged blue and red followed by a receiving stroke, and a scrape through a fresh warm layer over a set blue layer. A separate set-only swatch receives the same edge treatment. The pressed and lifted return files follow the same outward path and examine the paint received after the return. The measurement file keeps native surface heights, tracer quantities, material accounting, and paired RGB and height hashes at the designated checkpoints. The panel and raking view read the same final state. The mapped ground uses a 40 µm paint unit and 0.1 mm saved material pitch for the native-height replay path.

The blade is rigid, with one tapered footprint and one retained mixture. The wet material above the modeled working plane can move ahead of the contact or collect on the blade. The shared layer rules govern how much is accessible. Below the plane, a loaded blade can release into the gap where it bears on the surface. The contact coefficients and the corrugated test ground are qualitative.
