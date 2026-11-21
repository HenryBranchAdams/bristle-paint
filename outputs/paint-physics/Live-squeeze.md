# What a moving flat pushes ahead of its bristles

![Full photographed and simulated oil crossing with detail at the crossing and lift](evidence/live-squeeze/Real-oil-crossing.png)

The real brush carries a dark streak nearly to the lift, where individual red and blue-gray tracks end at different lengths. The simulated brush follows the same path and carries both colors through the crossing. Its donor stripe shows a repeating ground pattern, the red passage is pale, and the lift ends in a soft, nearly continuous arc. The lower panels contain the original scan pixels. The simulated image was rendered at 1024 × 1408 inside the canvas margins, then registered to the scan’s 800 × 1100 pixels. The boxes enclose the same area on both sides. The actual hair positions, normal force, ground preparation and lighting are unknown. [RealBrush source collection](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php) · [Replay this crossing](evidence/live-squeeze/native-crossing-14.json) · [Native image sizes, crop bounds and scores](evidence/live-squeeze/native-oil-detail.json)

## Transfer through a wet crossing

The experimental flat pushes wet paint aside when its solid tips close the gap to the ground or advance into a fresh patch. Each tip has a parabolic depth footprint. Overlapping tips share the maximum excluded depth in each cell. The increase in that depth expels available wet paint, starting at the surface. The displaced material can leave by eight directions toward open cells. Separate records follow pigment carried across the canvas, picked up by a hair, printed back onto the ground, left in the brush and collected by a wipe. A set undercoat stays in place. The depth, tip shape and rim distribution are modeling choices.

The first implementation exposed a bug on a clean landing. Moving the brush's newly deposited paint sideways made that pigment immediately available for pickup as older paint. On a 2× print, the brush deposited 3.59 µg of blue and picked 2.98 µg straight back up. Holding the brush load fixed at lift and switching displacement only on the clean coupon reproduced the loss. Preserving the source deposit's stroke identity during the move restored both prints. The next stroke can still pick this fresh paint up. [Initial engine and evidence](https://github.com/HenryBranchAdams/bristle-paint/commit/6f246f8) · [Crossing versus printing intervention](evidence/live-squeeze/print-stages.json)

| Simulated condition, same 2× crossing | Blue on the first clean print | Blue on the second |
| --- | ---: | ---: |
| Displacement disabled, same contact ordering | 3.52 µg | 3.11 µg |
| First displacement implementation | 0.61 µg | 0.58 µg |
| Displacement with the stroke identity preserved | 3.26 µg | 2.83 µg |
| Shallow rework with the corrected brush | 1.04 µg | 0.97 µg |
| Aged blue undercoat, absent blue, or a wipe before printing | 0.00 µg | 0.00 µg |

At 2× the corrected deep pass ended with 0.314 mg blue on the brush. For the same gesture, the volume gained by receiving canvas cells after subtracting pickup and deposit was 0.0537 mm³. The gross amount pushed includes moves of the same material more than once. The stored cell maps show net redistribution. Across the full three-scale series, the maximum final mass-balance error was 0.00000104 mg. These quantities use the documented numerical coupon's assumed density and depth. No physical brush was weighed for this experiment. [1×](evidence/live-squeeze/crossing-1x.json) · [2×](evidence/live-squeeze/crossing-2x.json) · [4×](evidence/live-squeeze/crossing-4x.json)

## Where the paint piles up

![Map of displacement, tagged clean prints and volume ahead of and beside the brush](evidence/live-squeeze/Wet-displacement.png)

The map subtracts signed per-cell brush exchange from the height change at 294 ms. With passive leveling disabled, the remaining field measures canvas-to-canvas displacement. At depth zero it is zero to numerical precision. At 2×, doubling the trial squeeze depth from 0.25 to 0.50 increased the final positive redistribution from 0.0537 to 0.0846 mm³. Holding the brush in the air and waiting for the same duration both gave zero active displacement. With leveling enabled, an untouched stripe redistributed 0.0241 mm³ in the same time. [Depth sweep with passive leveling](evidence/live-squeeze/depths-2x.json)

The original 15 mm coupon clipped both side bands during the deep pass. Extending the synthetic ground by 5 mm on either side exposed both. In the 1 mm band immediately ahead of the pressed tips, the measured volume gain was **0.559, 0.279 and 0.139 nL** at 1×, 2× and 4×. The whole-stroke gain was already close at the two finer scales. A round press displaced 18.8496 native volume units at all three scales, the expected parabolic-cap volume. Its rim retained an eightfold angular component of 0.130 at 4×, where a symmetric rim would give zero. Local bead placement still depends on the grid and the eight permitted outflow directions. [Wider coupon at 1×](evidence/live-squeeze/margins-1x.json) · [2×](evidence/live-squeeze/margins-2x.json) · [4×](evidence/live-squeeze/margins-4x.json) · [Round press and strict replay tests](evidence/live-squeeze/regression.json)

## What the oil scans say

Ten previously examined oil pairs were replayed at the same wider brush setting, load, seed, support, timing, pigment and pressure. The five even-numbered comparison marks gave the errors below. Lower is closer. Width errors are fractions of the reference brush width and the color score is unitless. The 0.32× working images support comparisons of broad marks and visible donor carry. These specimens have been used during development. [Protocol and per-mark scores](evidence/live-squeeze/scanned-oils.json)

| Mean absolute error | Displacement off | Displacement on |
| --- | ---: | ---: |
| Red entry width before reaching the wet blue | 0.070 | 0.122 |
| Red width inside the blue | 0.094 | 0.086 |
| Blue signal 0.125–1 widths beyond the stripe | 0.206 | 0.193 |
| Blue signal 1–2 widths beyond the stripe | 0.202 | 0.200 |

At native scan resolution, average neighboring-pixel RGB differences inside the red-only mask were 4.93 code values in the oils, 12.00 in the baseline and 15.17 with displacement. At a four-pixel separation the same comparison was 11.16, 30.67 and 26.13. Bare-ground controls at one pixel were 0.35, 0.50 and 0.60. All five marks carry equal weight. Each statistic averages horizontal and vertical comparisons inside a five-pixel inset of the authors' masks. Lighting, pigment contrast and the ground all contribute to these values. The result gives a specific failure at the scale of the bristle tracks even where the broad color score improves. [Masked samples and image metadata](evidence/live-squeeze/native-oil-detail.json)

Keep squeeze opt-in. Replace the directional rim routing with a moving-contact transport rule that resolves the same bead in physical coordinates on multiple grids. Judge the next candidate against the one-pixel contrast, end-of-stroke breakup and retained donor streak as well as the material ledger. A new physical trial needs a force-recorded flat crossing, matched ground and two oil lots, near-tip wet profiles during contact, and two independently weighed receiving prints. The previously seen scans remain visual regressions. [Measurement and calibration roadmap](Roadmap.md)

## Replay

From the repository root the headless renderer accepts the standard stroke document. The optional `wet_rework.squeeze_depth` is expressed in native paint-depth units. A scalar applies to all brushes, or `{"by_brush":{"receiver":0.25}}` applies to the named brush. Omission selects the original exchange order. An explicit zero runs staged contact with zero lateral displacement. The example coupon uses 40 µm per native unit, so 0.25 corresponds to a nominal 10 µm at full engagement. This is a numerical test value.

```sh
D=outputs/paint-physics/evidence/live-squeeze
python3 paint.py render "$D/enabled.json" two-prints.png
python3 paint.py render "$D/zero.json" same-contact-no-push.png
python3 paint.py render "$D/native-crossing-14.json" red-through-blue.png
python3 paint.py regress --strict-reference --output regression.json
```

The strict regression forks at revision 9, retries the last action, compares the material ledger on reopening, exports the gesture and verifies its final render. All three saved color swatches reproduce exactly on this host. The A–F set ran at 1×, including dry depletion, turn, lift, absent and set donor, two landings and 60 seconds of rest. The wet crossing, margins and disk press ran at 1×, 2× and 4×. [Stroke suite](evidence/live-squeeze/gestures/1x/strokes.json) · [Controls](evidence/live-squeeze/gestures/1x/controls.json) · [Timed resting ridge](evidence/live-squeeze/gestures/1x/rest.json)
