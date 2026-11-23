# Bristle Paint swatch sheet

Pick a mark for a passage and compare the two views of that swatch. The left image is the standard preview. The right image uses low-angle light on the actual paint and ground height. Both images come from the same native state at 50 µm per material pixel. Open the sheet at full resolution to see the narrow tracks, openings and edges.

[Open the full-resolution sheet](reference/swatch-sheet/swatch-sheet.png) · [Exact actions and measurements](reference/swatch-sheet/swatches.json)

![Forty-two native Bristle Paint swatches showing standard and raking views for brush, blade, pad, sponge, paint state and prepared ground](reference/swatch-sheet/swatch-sheet.png)

## Choose what the passage needs

| Intended effect | Compare on the sheet |
| --- | --- |
| A wide quiet plane or a fine accent | Brush width, pressure, and the broad face versus the narrow ferrule edge. |
| Tracks that open, taper, or change direction | The three flat profiles, the moving lift, and rolling in and out through a turn. |
| Color that varies through a family of marks | Split charge, wipe and top-up, bearing on either side of a partly charged brush, and three pulls from one charge. |
| A wet join with some color carried away | Cross fresh and set blue with the same red brush. Then look at the two separate prints made after a wet crossing. |
| A crisp plane or broken film over relief | Spread the same ochre charge with the ordinary knife, card and compliant edge. Try a clean blade for a lift and a later print from its retained paint. |
| Revealed underpaint or irregular accents | Blot or drag with a clean pad while the coat is workable. Compare the loaded sponge dabs and drag with its two prints after a pickup. |
| Ground showing through a thin passage | Compare the smooth and prepared panels, then the lightly wiped brush over a raised set stroke. |

The brush profile row holds the width, trajectory and total supplied paint fixed. Brush widths use the same fraction of their respective capacities. The light-pass rows hold the stroke fixed across the two grounds and the fresh/set rows hold the operation fixed across the two working states. These are native simulation examples on the effective oil-fast ground. Use a scratch mark or a small journal fork when the width, support or working state of your painting differs.

## Try one in the engine

Choose the short ID printed in the corner of a swatch. Generate a single native pair and a replayable study, or open a complete comparison row at native size.

```sh
python3 bench/swatch_sheet.py work/swatch-pad --case pad-drag
python3 bench/swatch_sheet.py work/swatch-pressure --row Pressure
python3 paint.py serve work/swatch-pad/paint.sqlite --study work/swatch-pad/study.json --context
```

Pillow is used to assemble the sheet. Run `python3 bench/swatch_sheet.py work/swatch-sheet` to rebuild all 42 pairs. The receipt names the engine, tool setup, action arrays, and color and height digests. In a painting, adapt the gesture to its saved tools. The `load` amount is a fraction of capacity. Pose times are in milliseconds and coordinates and widths are in material pixels. [Tool setup and units](Tool-capabilities.md)

After the scratch mark or passage, send these to the same live journal. Replace the rectangle with the area you want to compare.

```jsonl
{"op":"observe","crop":[36,30,140,44]}
{"op":"observe","crop":[36,30,140,44],"light":{"azimuth_deg":245,"elevation_deg":24,"ambient":0.53}}
```

Judge the first at the scale the painting will be seen. Open the raking view when choosing thickness, a broken edge, a lift or a textured accent. On a mapped ground, ambient 1 gives the unlit color. [Visual finish workflow](Finish-a-painting.md)
