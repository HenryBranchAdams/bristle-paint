# Reworking a wet undercoat

A fresh red stroke can now cover blue while leaving some of the blue within reach of the next brush. The earlier contact rule immobilized two of five wet units as soon as a new pass began, even at zero elapsed time. The revised rule keeps all five wet. Bristle contact, cover thickness and elapsed time determine how much a later brush can pick up. The experiment uses `wet_rework.full_contact_depth = 0.75` in native depth units. That value still needs a physical measurement. [Kernel check](../../tests/wet_rework.cpp) · [Run the headless renderer](../../README.md)

## Blue beneath two fresh red passes

One flat lays a tagged 38 mg blue charge onto a numerical ground, is wiped, then covers the same path from 8 mg and 3 mg red charges, with a full wipe after each pass. From that common revision, the clean flat crosses at pressure 0.20 or 0.70 and prints on two clean 15 mm coupons. Paths, timings, colors, surface and starting loads are shared. A separate control lets the undercoat age for thirteen model open times before the red is applied. The figures below give simulated donor mass at 2×.

| Reworking pass | Blue on brush after crossing | First clean print | Second clean print |
| --- | ---: | ---: | ---: |
| Earlier, shallow | 0.092 mg | 0.68 µg | 0.61 µg |
| Revised, shallow | 0.120 mg | 0.93 µg | 0.90 µg |
| Earlier, deep | 0.148 mg | 1.40 µg | 1.34 µg |
| Revised, deep | 0.316 mg | 4.01 µg | 3.01 µg |
| Revised, set blue, deep | 0 mg | 0 µg | 0 µg |

![Tagged blue mass per area on the first and second clean prints](evidence/wet-rework/Two-prints.png)

The chart maps tagged paint independently of its visible color. The buried store holds 0.311 mg of blue after the two covers. Wiping the flat after reworking prevents either receiver from acquiring blue. Omitting the blue entirely gives the same negative control. Across all ten conditions at each of three resolutions, the maximum inventory discrepancy at any stage is 0.00000103 mg for mass and 0.00000071 mm³ for volume. Each ledger includes brush, canvas, source and wipes. [Stage measurements](evidence/wet-rework/reworking-2x.json) · [Deep replay](evidence/wet-rework/deep.json) · [Shallow replay](evidence/wet-rework/shallow.json) · [Set control](evidence/wet-rework/set.json)

Wetness and reach have separate state. The current coat, last completed coat and older workable mixture have individual wet inventories. New contact promotes a coat without forcing it to set. Each bristle first encounters paint already put down under that contact and can sample deeper if it reaches through. Ridge flow carries the three mobile inventories and their pigment. Binding follows the model's aging clock. Older wet colors share one mixed reservoir, so deeply buried stripes can lose their original order. The model also lacks a distinct dry skin over a wet interior. A layer export from the covered coupon reconstructs total, tagged, bound and buried depths to within 0.00000012 native units. [Native layer and pixel checks](evidence/wet-rework/regression.json)

## Loading delay

A second experiment uses the same 13.5 mg tip-first charge and the same single pull at three delays. Units below are milligrams deposited on the canvas at 2×. The exterior preparation directs 15% of the fresh dose toward the outside of the tuft. The wet contact rule then allows some of that exterior paint to bridge between ground crowns.

| Brush preparation | Immediate | After 0.16 s | After 0.64 s |
| --- | ---: | ---: | ---: |
| Tip-first, internal charge | 0.05662 | 0.00621 | 0.000000145 |
| Exterior charge added, earlier contact | 0.26487 | 0.09639 | 0.02037 |
| Exterior charge and wet contact | 0.38201 | 0.27934 | 0.23504 |
| Same brush with wet-layer reworking | 0.38201 | 0.27934 | 0.23504 |

On this single-layer pull the exterior charge and wet contact account for persistent delivery after the pause. All four preparations begin with the same total mass. The target flat still needs timed withdrawal, touchdown, weighings and successive no-reload pulls on its prepared ground. [Store-by-store delay measurements](evidence/wet-rework/delays-2x.json) · [Physical capture procedure](Registered-capture.md)

## Comparison with scanned oil

The thirteen real red-over-blue crossings give a separate appearance test. The earlier column uses the exterior load and wet contact. The revision changes access to fresh paint with all other inputs fixed. The observed image signal estimates visible blue from photographed colors. Donor mass on the real brush was unavailable.

| Quantity | Earlier | Revised | Photograph |
| --- | ---: | ---: | ---: |
| Blue, ⅛ to one brush width past stripe | 0.415 | 0.399 | 0.401 |
| Blue, one to two widths past stripe | 0.261 | 0.242 | 0.333 |
| Mean pointwise absolute error, far band | 0.195 | 0.190 | |
| Fraction of pale ending samples | 0.162 | 0.162 | 0.116 |

The near passage improves. The farther passage loses blue on average even as its mean pointwise error decreases. On four separately reserved red passages, downstream RMS error moves from 0.200 to 0.179. A preceding feed-only version scored 0.147 on that measure. These inspected scans serve as regressions for later work. New oil specimens with measured starting deposits and donor assays are needed for a held-out physical prediction. [Registered comparisons](evidence/wet-rework/oil-2x.json) · [RealBrush dataset and method](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php)

The depth dependence holds at 1×, 2× and 4×. The *shape* of the second deep print changes with scale. Its total blue moves only +2.6% from 1× to 4×, but 12.7% of its area-normalized distribution would need moving to match the coarse map. The earlier second print gave 7.1% spatial disagreement. The first shallow print loses 36.9% of its blue across the same scales. These errors are a reason to keep contact depth explicit in the study. [Matched 15 mm maps and all scale pairs](evidence/wet-rework/print-resolution.json)

## Paint pushed ahead of the flat

The displacement test compares signed height change with every traced pickup and deposit, per cell, over the same reworking pass. It also records the band ahead of the final handle position and both sides of the traversed strip. With leveling off, the flat picks up 257.246 and puts back 24.042 native volume units. After accounting for those transfers the sum of absolute residuals is 0.000017. With leveling on, the residual is 17.845 during the pass and 30.101 during an equally long untouched wait. Brush motion currently has no independently driven face or side displacement. A separate conservative transfer beneath moving bristles can be tested against this accounting and measured paint front and side profiles. [Displacement and idle controls](evidence/wet-rework/displacement.json)

## Replay and verification

`python3 paint.py regress --strict-reference --performance` verifies the five-unit kernel case, both clean prints, the material bundle, a journal fork from the preceding engine and the three preferred swatches. On this arm64 Mac with Apple Clang 21 the loaded, dry and crossing swatches have zero decoded pixel differences from both the prior engine on this host and the stored references. Another host's reported seven one-code-step crossing differences remain unconfirmed locally. The report records dimensions, counts, maximum channel deltas and sample coordinates on each run. Each pressure edit forked from revision 9, retried its last edit, exported and reproduced its own rendered image. [Build and decoded pixel report](evidence/wet-rework/regression.json) · [Forks and replay identities](evidence/wet-rework/stroke-forks.json)

In the recorded 1,024-stroke session the 1080 × 1920 render took 7.0 s and replay took 7.2 s. At 2160 × 3840 the render took 28.8 s and replay took 29.7 s. At the larger size the journal fork itself took 0.04 s and full replay peaked at 1,387 MiB. Both replay images matched their direct render. Each phase ran in a fresh process with a compiled kernel, wet contact and wet reworking enabled. Rendering the optional diagnostic layer history and advancing a resting ridge are separate workloads. [Measured phases](evidence/wet-rework/regression.json) · [Workload provenance](../../bench/fixtures/session-source.json)

At this checkpoint all six benchmark gestures and their wet, skim, wipe, absent and set variants were rerun at three scales. A separate joined numerical trial froze its straight pull, resting profiles, crossing and two receiving coupons before scoring them. Its new 2× straight pull predicts 0.382 mg, and the two prints in that single-donor trial predict 0.123 mg and 0.102 mg of blue. The documented flat, two specific oils, prepared canvas and the variation among real repeats remain the integrated calibration target. [A–F runs](evidence/wet-rework/gestures) · [Frozen joined prediction](evidence/wet-rework/joined/2x/prediction.zip) · [Engineering roadmap](Roadmap.md)
