# Pressure over raised, set underpaint

Set `wet_rework.pressure_relief` to `"set_underpaint"` for a light pull over dry, textured paint. Keep pressure routing and the existing squeeze depth. The study and journal save the setting at creation. The recommended general-purpose painting setup is `--oil-fast`.

The pressure solve estimates how much wet paint the bristles expel. Its routing now has an option to reduce the share crossing onto a higher column of set paint. A wet receiving coat bridges part of the rise. If the available film is shallow, some displaced paint stays on the near side with its pigment and workability. This option takes its step height from the set paint. Bristle contact still reads the prepared ground. Resting leveling has its own control.

## What changed in the painted passages

![Ordinary pressure, set-underpaint pressure and pressure-off controls at the same locations in Thaw at Dusk II](evidence/set-underpaint/Thaw-II-pressure.png)

The first 133 or 161 actions and the wet crossing were shared in each painting. The two strokes after that crossing carried the same ochre load, including blue recovered during the crossing. All compared arms used the same short tilt. One arm disabled pressure displacement and supplied a causal control. Each arm replays at 50 µm material pitch, using standard movement steps and then half steps.

| Passage | Strong interruptions that resume with a continuing neighbor, standard / half movement step |
| --- | --- |
| Thaw, first later pull | 2 / 2 with either pressure model |
| Thaw, second later pull | 0 / 0 → 1 / 0 |
| Thaw II, first later pull | 0 / 0 with either pressure model |
| Thaw II, second later pull | 0 / 0 → 2 / 1 |

In the lifted lane shown above, the median gain above the set coat fell from 1.23 µm to less than 0.001 µm. Two of the eight sampled sites gained less than 1 µm with ordinary pressure, and all eight did with the option. At half steps, the median gain fell from 1.60 µm to less than 0.001 µm, and all 12 sampled sites were below 1 µm. A neighboring lane on the first later pull still filled. On that pull another lane got more paint when some flow was redirected. Pressure displacement on the second later Thaw II pull fell by about 20% at standard steps, and its blue deposit changed by about 0.1%. [Same-site comparisons, stroke ledgers and timings](evidence/set-underpaint/painting-pulls.json)

## Keep the pressure ridge and wet carry

A rule that shortened the reach of all thin exterior film took about 72% off the forward pile on a moving, freshly fed pair of tips over bare ground. An uphill rule using all firm relief also weakened the pile and both flanks. Restricting the correction to the relief of set paint preserved the forward and side piles in nine overlapping-tip tests on the same prepared ground, with existing wet film, wet film plus feed, and from bare ground with feed. In the last case at the finest movement step, about 0.538 native units accumulated in front and 8.55 at the sides with either setting.

An independent loaded stroke and wet crossing kept their tagged pickup and the next two prints close at 50 µm and 25 µm and at half movement steps. At 50 µm the final images were pixel-identical. At 25 µm, 23 pixels differed, with a maximum difference of five RGB levels. In a deeper two-color crossing, the forward pile at standard steps was 0.926 → 0.955 nL. Each of the two side piles stayed within 9% across the three samplings. Blue carried to each clean print changed by less than 3%. The records keep the front and two sides separate and close the paint and pigment ledgers. [Independent crossings and moving overlap tests](evidence/set-underpaint/controls.json)

An isolated native press verifies that a wet cover bridges the set step, a duplicate tip still presses once, and repeating a held pose moves no additional paint. It also checks paint and pigment conservation. The pressure correction is an effective model. Quantifying spread across real set oil still requires the actual height and wet film measured at the same locations. [Earlier surface and flow experiments](Confined-paint.md)

## Full painting and replay

The two tilted pulls were replayed as part of all 376 actions of Thaw at Dusk II. The two complete 1000 × 660 renders used the same gestures and 298 strokes. Enabling set-underpaint pressure from the first action took 82.6 seconds against 80.8 seconds with ordinary pressure on the same Mac. Across the painting, mean absolute RGB difference was 0.66 of 255. The full journal reopened in 0.10 seconds with the same PNG and material statistics as the direct render. The strict regression matched three archived images pixel for pixel. The genuine prior-build wet journal reopened and forked with its original history, and the new setting replayed through a guarded journal fork. [Full-painting timings and material totals](evidence/set-underpaint/whole-painting.json) · [Journal and archive checks](evidence/set-underpaint/replay.json)

## Use and reproduce

Add the option to the `wet_rework` object in a copy of a pressure-routed study, keeping its other settings. The example command creates a journal with that study's saved setup and actions. To begin with a blank canvas, use the same setup with an empty `actions` array.

```sh
python3 paint.py serve my-scumble.sqlite --study my-scumble.json
python3 paint.py render my-scumble.json my-scumble.png
```

Run the painting comparison with both movement samplings. The audit saves the actual gestures and measures material at matched sites. Run the independent controls for the two pitches, then the versioned regression for historical and new journals.

```sh
PYTHONPATH=engine:bench python3 bench/shoreline_contact.py --case thaw-ii --output /tmp/thaw-pressure --arms 'Short tilt' 'Short tilt, no displacement' 'Short tilt, set underpaint' --keep-tapes
PYTHONPATH=engine:bench python3 bench/shoreline_contact.py --output /tmp/thaw-pressure --compare-lanes
PYTHONPATH=engine:bench python3 bench/underpaint_pressure.py /tmp/underpaint-controls.json
python3 paint.py regress --strict-reference --output /tmp/pressure-regression.json
```
