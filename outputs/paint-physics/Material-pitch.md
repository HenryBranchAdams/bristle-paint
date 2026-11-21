# Keeping wet ridges when the view gets smaller

The agent can replay a study on a chosen material grid and request a smaller image of that same wet canvas. The blue ridges persist through the red overpaint and both clean prints. The view averages reflected color in linear light after the paint layers have been evaluated. Fine material still costs time and memory at every brush contact.

## Use the same paint for a close-up and a preview

```sh
study=outputs/paint-physics/evidence/ferrule-turn/turned-crossing.json
python3 paint.py regrid "$study" crossing-fine.json --pixels-per-unit 8
python3 paint.py render crossing-fine.json crossing-native.png
python3 paint.py render crossing-fine.json crossing-preview.png --view-divisor 8
```

The saved study records the new canvas dimensions, brush widths and pose coordinates in material pixels. Physical dimensions, charge, time, pressure, lean, ground samples and solver parameters carry through. The requested pitch must cover the canvas with whole cells and fit the existing limits of 4,096 pixels per side and 8,388,608 cells. A 1× view of a 25 µm replay retains the cost and material outcome of the 25 µm simulation.

A journal accepts `{"op":"observe","crop":[160,80,320,240],"view_divisor":4}`. This returns an 80 × 60 image. Crop coordinates and subsequent stroke edits use material pixels. A partial right or bottom block averages its actual pixels. A stroke request can also pass `view_divisor` for its immediate preview. The agent can retry the same stroke ID at another view size. Still renders, stroke frames, motion frames and fitted pigment views use the same reduction. [Fork, retry, crop and render checks](evidence/material-pitch/regression.json)

## What still changes when the paint itself is refined

The flat deposits blue, overpaints it twice with red, then crosses the stripe with a clean turning brush and prints twice. Each replay uses workable wet layers, the same amounts, trajectory and seed. The ground specifies 0.2 mm per material unit.

| Material pitch | Blue removed by first red cover (mg) | Blue in first clean print (µg) | Blue in second clean print (µg) |
|---|---:|---:|---:|
| 200 µm | 1.4427 | 3.688 | 3.114 |
| 100 µm | 1.3555 | 4.253 | 3.596 |
| 50 µm | 1.3248 | 3.654 | 3.229 |
| 25 µm | 1.3222 | 3.452 | 3.120 |

Halving pitch from 50 to 25 µm reduces the blue removed by the first red cover by 0.20%. The later prints lose 5.52% and 3.35%. After integrating each print onto identical 0.2 mm squares and separately normalizing its total, 4.51% and 4.42% of its blue changes location. Those shape differences are half the summed absolute difference in normalized cell mass. At a fixed material pitch all output sizes read the same brush and canvas ledgers. The 25 µm result is a finer numerical reference. Physical donor assays for this gesture remain open. [Volume and mass by pass](evidence/material-pitch/crossing.json) · [Spatial differences](evidence/material-pitch/print-shape.json) · [Both print maps](evidence/material-pitch/prints-ug-mm2.npz)

## What the extra resolution shows in real oil

![Native oil endpoints, three material densities, a small view of the finest replay and a fitted blue view](evidence/material-pitch/Oil-endings.png)

The left column shows 120 × 120 pixel windows at native sampling from RealBrush’s isolated thick-oil strokes 04, 09 and 14. Pixels outside the extracted scan are filled with the ground color for display and excluded from scoring. All digital columns follow the annotated path with the same two-width lift over the measured cotton height map. That ground and gesture are modeling assumptions. The scan supplies appearance, while the pressure, starting dose, original support relief and light remain unknown. The 8× fitted-blue column uses the optical profile previously fitted to four other strokes. These revisited examples are diagnostic. [RealBrush authors and dataset](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php) · [Ground and optical calibration](Tracks-on-cotton.md)

Across the last nominal brush width of each stroke, pale samples average **60.1%** in the scans and **38.1%, 41.1% and 42.0%** at native 1×, 4× and 8×. In a 1× view of the 8× material they average **38.3%**. Strong dark samples average **26.3%** in the scans and **19.7%** at native 8×. The fitted blue brings the latter to **20.3%**. The registered contrast error increases from 0.263 at 1× to 0.270 at native 8×. More of the small gaps appear with refinement, while the taper of 09 and the dark surviving hairs on 14 remain visibly wrong. The analysis samples only sites with valid scan coverage and weights the three strokes equally. [Per-stroke scores and source archive checksum](evidence/material-pitch/oil-endings.json)

## Cost and replay

The pressure calculation now retains its working buffers as the contact widens. It solves the pressure equations over the conducting cells, including those beneath the tuft, and any forced dry cells. Unforced dry boundary cells have identically zero pressure and still receive displaced paint. An independent two-island residual test covers a dry barrier and a forced dry outlet. The comparison uses the preceding committed kernel with only its sampling limits raised for the 8× run.

| Crossing run on this host | Previous time | Current time | Previous peak memory | Current peak memory |
|---|---:|---:|---:|---:|
| 50 µm, 1,100 × 300 | 9.43 s | 7.32 s | 430 MiB | 101 MiB |
| 25 µm, 2,200 × 600 | 60.15 s | 43.75 s | 1,406 MiB | 318 MiB |

These are single wall-clock observations in fresh processes, with compilation excluded from solve time. Peak memory covers the process through image readout. Every final view hash, brush and canvas ledger, and both print masses matched the preceding pressure implementation at all four pitches. The preceding release’s journal retained its revision and decoded pixels after a fork. [Paired runs](evidence/material-pitch/pressure-cost.json) · [Previous journal](evidence/material-pitch/previous-journal.json)

A separate 1,024-stroke portrait exercised the public journal. At 2,160 × 3,840, rendering took 34.56 s and 1,240 MiB, forking took 0.044 s and 34 MiB, and replaying took 29.22 s and 1,384 MiB. The render and fork replay produced matching pixel files at both portrait sizes. [Session benchmark](evidence/material-pitch/session-cost.json)

The straight pull, pressure lift, turn, long depletion, wet crossing and resting ridge also ran at 1×. Wiping after pickup and omitting the donor gave zero on the clean prints. The aged control left less than 0.000000001 native donor-volume units on either print. [Stroke suite](evidence/material-pitch/gestures/1x/strokes.json) · [Crossing controls](evidence/material-pitch/gestures/1x/controls.json) · [Resting relief](evidence/material-pitch/gestures/1x/rest.json)

To repeat the comparison, run `python bench/material_pitch.py --compare-parent`, `python bench/material_pitch.py --print-maps` and `python bench/pitch_oils.py /path/to/RealBrush.zip` using the analysis dependencies. The next optical and contact comparison should explain how a real flat ends in a few narrow dark tracks, using full-size strokes, native details and the next touchdown. For pickup, the remaining 50 to 25 µm difference provides a reference for a cheaper representation of fine wet ridges.
