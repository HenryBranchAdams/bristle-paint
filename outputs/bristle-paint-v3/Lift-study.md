# Where the wet lift matches oil

On the old brush, rolling the ferrule toward its edge gathered the wet tips into a narrow comb. In the revised engine the tips remain spread as pressure falls. A thin indigo layer crosses the spaces between them. The last edge still breaks into several strands. Corey D’Augustine’s flat leaves a cooler blue sweep and a short, concentrated dark lip at the point of release. [Four-way replay, 12 seconds](Wet-lift-replay.mp4) · [Full-size still](Wet-lift-comparison.png) · [MoMA’s original passage, from 8:55](https://www.youtube.com/watch?v=r7sJ_WNiSrs&t=535s)

![The crossing and matched lift details](Wet-lift-comparison.png)

## The same hand gesture

Both native brushes replay the exact saved path, timing, ferrule angles, pressures, 65 px flat, pigment loads, canvas and seed. It is one indigo crossing over two fresh yellow passes. Luis Bizarro’s published Brushes renderer received the same positions, pressure samples, colors, nominal widths and seed. Its driver uses the nearest 60 Hz ticks, its brush follows the direction of motion and it has its own support and depletion. At the saved settings the last portion of its path is almost bare. [Native input](studies/wet-crossing-canvas.json) · [Bizarro input](evidence/bizarro-gesture.json) · [WebGPU render receipt](evidence/bizarro-receipt.json) · [Bizarro’s brush](https://brushes.bizar.ro/)

The fourth view is the original filmed hand and canvas. The painter pauses briefly near the end. The replay lines up stages of the gestures for inspection and shows the original film clock. The pressure display belongs to the two native brushes. The clear final camera frame is at 8:56.995. Crops preserve the source colors and camera orientation. [MoMA, *How to paint like Willem de Kooning*](https://www.youtube.com/watch?v=r7sJ_WNiSrs&t=535s) · [Original crops, times and registration](evidence/sources.json)

## How far the tips spread

These widths span the middle 80% of tips still touching through bristle or liquid contact, projected perpendicular to the instantaneous direction of travel. At 57% pressure all 119 tips contribute in both versions. The instrumented renders produced the same PNG bytes as their normal headless renders. [Before tip positions](evidence/tips-before.json) · [After tip positions](evidence/tips-after.json)

| Digital pressure | Before, width | After, width | Tips in contact, before / after |
| --- | ---: | ---: | ---: |
| 93% | 53.3 px | 57.0 px | 119 / 119 |
| 82% | 31.3 px | 62.0 px | 119 / 119 |
| 57% | 9.5 px | 62.1 px | 119 / 119 |
| 26% | 11.2 px | 58.9 px | 89 / 111 |
| 0% | — | — | 0 / 0 |

## How continuous the film looks

In the late sweep, the sharp stripes soften while the patch retains appreciable pigment. In Bizarro’s run, its nearly bare ground also gives a low striping value. The darkness and coverage readings distinguish the two results.

| Late-sweep patch | Before | After | Bizarro | Filmed oil |
| --- | ---: | ---: | ---: | ---: |
| Mean change in relative darkness between adjacent samples | 15.30 pp | 2.15 pp | 1.03 pp | 1.95 pp |
| Median darkness relative to the same ground before painting | 60.2% | 57.8% | 0.0% | 54.8% |
| Samples less than 10% darker than the underlying ground | 15.7% | 0.0% | 97.9% | 0.0% |

Darkness is one minus the ratio of painted to unpainted Rec. 709 weighted RGB code values. The first row is the mean absolute change in darkness, in percentage points, from one transverse sample to the next. Each step is 1/64 of the selected brush width. The patch covers 66–89% of the horizontal distance from the far edge of the yellow to the lift and 25 samples across the middle of the line. The filmed width and centerline were estimated from the image. The digital ground matches pixel for pixel. Registration of the filmed ground used 21 stationary features with a 0.91 source-pixel RMS residual. [Reproducible measurement](analysis/measure_lift.py) · [Numbers for this patch and a second patch closer to the tip](lift-measurements.json)

## What the model is doing

Each wet hair retains some of its bend and previous direction as the ferrule unloads. A stretched liquid connection lets the hair deliver its remaining paint briefly as it lifts. Neighboring wet tips can also deliver paint over the area swept between them. A pair debits both reservoirs once, and thin paint transmits different amounts of ground color through each channel.

Bench experiments on separating surfaces measure how much liquid stays on either side of a stretched bridge. Here the rupture distance and transfer coefficients are approximations tuned against this filmed crossing. [Chen, Tang and Amirfazli, *Fast Liquid Transfer between Surfaces*](https://pubs.acs.org/doi/10.1021/acs.langmuir.5b03292)

The final stroke delivered 22,758 model volume units. Of these, 2,214 were lift film, including 166 deposited between pairs of tips. Repeating the path at constant pressure produced zero lift film. A fully wiped flat on clean canvas deposited zero paint. Loading terracotta produced a warm film in the same place. The dry rub, edge turn, wet pickup, airborne gap, mass balance and agent replay checks also passed. [Verification results](checks.json)

The revised mark still curves in more regular bands, looks more violet and leaves finer yellow tips along the final edge. The reference has a broader irregular veil and the painter dwells before releasing the edge. Camera focus and lighting affect the visible softness. The film provides no measured hand force, bristle stiffness, film thickness or viscosity. [MoMA footage](https://www.youtube.com/watch?v=r7sJ_WNiSrs&t=535s)
