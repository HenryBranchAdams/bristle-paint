# Turning a flat during lift

An agent can now make a local edit such as “turn the flat 90° over the last brush width.” The edit adds in-plane ferrule rotation to the last contact run. The timed centerline, lean and pressure come from the original gesture. The command accepts either direction, clips the turn distance to available travel and carries the final orientation through any subsequent airborne poses in that action. For a short contact the receipt reports the distance actually used.

```sh
python3 paint.py turn-lift outputs/paint-physics/evidence/lift-inputs/revised.json turn.json --widths 1 --degrees -90
python3 paint.py render turn.json turn.png
```

A journal accepts `{"op":"turn-lift","stroke":…,"widths":1,"degrees":-90}` as a previewable edit. Submit the returned stroke to apply it to a fork. The saved mark 09 study includes the full tip-directed load, the turned stroke and a stationary impression made with the same brush. [Replay mark 09](evidence/terminal-turn/oil2/turned-09.json) · [CLI and journal regressions](evidence/terminal-turn/regression.json)

## Six photographed oil endings

![Thick oil with broadside and quarter-turn simulated lifts and a raised ground datum](evidence/terminal-turn/oil2/Turn-at-lift.png)

![Regular oil with the same three gestures and raised ground datum](evidence/terminal-turn/oil0/Turn-at-lift.png)

Each row covers a 120 × 120 pixel box from the individual RealBrush scan at original sampling. The three thick-oil marks revisit prior diagnostics. On the separate regular-oil sheet, the same pressure and turn prescriptions were applied to marks 04, 19 and 34. Brush width and representative color came from marks 00–03 of each sheet. The archive labels oil0 as regular oil and oil2 as thick oil. The original brush geometry, measured load, lighting and support relief are unknown. The fourth simulation column keeps the broadside gesture and raises the reference height for contact. [Lu et al., RealBrush images and data](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php)

Within the last brush width, transects follow the annotated spine at one source-sheet pixel spacing. Span is the distance across samples exceeding 25% of the fitted pigment-to-ground contrast, including intervening gaps and counting empty stations as zero width. Dark samples reach 65% contrast. The JSON also reports dark-run counts and widths by quarter. Each run is a contiguous group of dark samples across one transect. Source margins outside the extracted scan are excluded from all comparisons. Each mark contributes equally to the mean errors below. All three gestures use the same measured cotton patch, material grid (50 µm), seed, charge, pigment, pressure, lean and optical model within a mark.

| Ending measurement | Broadside | −90° | +90° |
|---|---:|---:|---:|
| Thick oil, mean absolute span error in source pixels | 10.20 | 8.95 | 9.43 |
| Regular oil, mean absolute span error in source pixels | 11.27 | 8.65 | 8.93 |
| Thick oil, mean absolute dark-area error in percentage points | 17.98 | 18.78 | 18.15 |
| Regular oil, mean absolute dark-area error in percentage points | 17.12 | 15.97 | 16.83 |

On thick-oil 09, a quarter width before lift, the −90° turn reduced the projected span of pressing hairs from 0.99 to 0.64 brush widths. Its visible ending narrowed from 37.8 to 33.6 source pixels, still far from the scan’s 12.9. On regular-oil 34 the photographed mark is wider than the broadside replay, so narrowing the footprint increases the error. The near-black tracks in the scans remain especially difficult to reproduce. [Thick-oil traces and per-mark scores](evidence/terminal-turn/oil2/measurements.json) · [Regular-oil traces and per-mark scores](evidence/terminal-turn/oil0/measurements.json)

## Contact height and the next impression

Flattening the cotton while keeping the nominal zero height reduces the broadside span on thick-oil 09 from 37.8 to 33.9 pixels. A second control retains the actual weave and shifts the zero of indentation to the cotton patch’s 95th percentile, 74.3 µm above the previous datum. This is an assumed placement of the brush relative to the ground. It acts throughout the loaded pull and on the next touchdown. On 09 the raised datum narrows the span to 20.2 pixels and reduces dark area from 30.4% to 11.4%, against 13.2% in the scan. Regular-oil 19 also narrows, from 51.8 to 29.6 pixels against 32.6 observed, but its dark area drops to 6.7% against 30.4% observed.

Each brush then made the same 60 ms stationary impression on a verified bare area of its canvas, without reloading. At the original datum the two opposite turns changed 09’s receiver volume by less than 0.4% relative to broadside. Raising the datum reduced the broadside print from 1.306 to 0.598 native volume units. Transferring the complete wet brush onto fresh receivers separates those effects. With the original pull, raising only the receiver reduced the print to 0.502 units. With the raised pull and the original receiver, the print increased to 1.446 units. Thus the lighter imprint came from the shallower touchdown even though the revised pull left a brush that could print more on the original ground. Regular-oil 19 showed the same direction. With the original receiver, raising the pull increased the print from 0.557 to 1.050 units. Raising only the receiver reduced it to 0.057 units. The copied brushes retained all four stores, and both same-height controls reproduced their original impressions within 0.002%. In the final quarter of the observed window, every real mark still had dark tracks. The raised-datum broadside gesture left zero dark samples there on all six marks. The reference scans supply the ending only. Landing volume, position and bristle counts here are simulated quantities.

A physical comparison needs a measured contact zero, the normal force and ferrule height through lift, and the next impression on the same prepared support. These controls give two distinct failure cases for such a capture. One simulated point is too wide. The other has a close width and leaves too little dark paint. The high datum stays an experimental setting.

The A–F stroke suite also reproduced the preceding release’s 1× results on the same spaced receiving coupons, including the wet, skimmed, wiped, absent and set donor controls. All timed resting height arrays matched element for element. [Suite comparison](evidence/terminal-turn/gestures.json)

To repeat both series, run `python bench/terminal_turn.py /path/to/RealBrush.zip --series oil2` and again with `--series oil0` in the project’s analysis environment. Each receipt includes the input archive checksum and native kernel identity.
