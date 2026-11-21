# Overpainting a stripe that moved while it set

The artist flat can now leave a stripe to set with ridge leveling active and cross it without lifting pigment from it. Previously, moving already deposited paint into a neighboring cell could advance its drying deadline. On a stripe containing 426.295 native units of blue, a later red crossing picked up 0.000335 blue units after thirteen open times. With the corrected clock the blue remains on the canvas, with zero pickup and zero blue on either subsequent clean print. This corrects a numerical control for overpainting. The working time of real oil on primed canvas still needs measurement. [Matched artist replays](evidence/leveling-age/stripe.json)

## What the waiting brush picked up

The same seeded flat laid blue, wiped, waited, loaded red, crossed the stripe and printed twice without another load. One model open time was 60 seconds. The table gives simulated pigment volume. Gross pickup includes pigment picked up and redeposited during the crossing. Each clean print is the net loss of blue from the brush on that landing.

| Wait after laying blue | Mobile blue before crossing | Gross blue pickup | Blue on brush at lift | First clean print | Second clean print |
| --- | ---: | ---: | ---: | ---: | ---: |
| Immediate | 424.520 | 73.305 | 33.648 | 20.514 | 7.488 |
| 30 s | 257.484 | 52.885 | 22.488 | 15.058 | 4.861 |
| 300 s | 2.860 | 0.986 | 0.361 | 0.260 | 0.071 |
| 780 s, previous clock | 0.000959 | 0.000335 | 0.000121 | 0.000088 | 0.000024 |
| 780 s, deposition clock | 0 | 0 | 0 | 0 | 0 |

At 720 s the new control also reached zero. One wait and thirteen equal waits to 780 s both gave zero. The immediate, 30 s and 300 s crossings and prints agreed exactly between settings on final RGB and depth, blue at lift and both clean deposits. The largest paint or blue balance residual across all sixteen runs was 0.000364 native volume units. [Amounts, wait partitions and image hashes](evidence/leveling-age/stripe.json)

## What changes on each support

![Whole strokes at native size and twice-enlarged body details on smooth and effective prepared cotton, for loaded, light, wet-over-wet and wet-over-set red](evidence/leveling-age/Coupons.png)

The eight coupons use the same 3 mm flat and 550 ms gesture at 50 µm per pixel. Red received a 0.86 charge in the loaded and overpainted cases and a 0.20 charge for the light pass. The underpaint was fresh in one pair and rested for 780 seconds in the other. Resting flow stayed active. The earlier equal-relief control disabled it so the two undercoats started at the same height. Both comparisons are replayable. [Live coupon fields, brush loads and optical readouts](evidence/leveling-age/coupons.json) · [Equal-relief controls](Prepared-canvas.md#matched-surface-comparison)

| Body region | Brush load after the pass, smooth / prepared | Backing contrast remaining, smooth / prepared | Free-surface height span after pass, smooth / prepared |
| --- | ---: | ---: | ---: |
| Loaded red | 1,933 / 1,937 | 11.5% / 11.7% | 27.0 / 58.6 µm |
| Light red | 404 / 403 | 43.4% / 41.9% | 16.2 / 57.6 µm |
| Red over fresh blue | 2,179 / 2,179 | 0.85% / 0.96% | 31.3 / 61.5 µm |
| Red over set blue | 1,918 / 1,921 | 0.12% / 0.31% | 45.5 / 63.8 µm |

Every sampled body site contained paint. On prepared ground the light brush deposited directly on 95.8% of body sites, and 8.9% of the separate lift region was bare after the stroke. The loaded brush reached 99.7% of body sites directly. Its opaque-looking sites, defined as transmitting at most 5% of the bare backing contrast, still had a 0.94 correlation between ground and final surface height. The percentile span measures surface relief within the crop. The absolute micron scale uses the starter's assumed conversion from paint volume to thickness.

The prepared wet undercoat began the red pass with a 59.7 µm relief span and yielded 329.9 units of gross pickup. After resting, the span was 50.8 µm and pickup was zero. The smooth control gave 335.1 and zero. The whole marks also expose a persistent defect. Both supports show regular parallel tracks and a dense rounded end in the light pull. Adjusting primer tooth alone has little leverage on that ending. The next physical pair should register the thin film, the contact footprint as pressure falls, and paint remaining on the tips and flanks at lift. [Contact and release on two surfaces](Coat-release.md) · [Prepared-canvas capture plan](Roadmap.md#the-working-surface-and-the-light-it-returns)

## Clock, replay and limits

The starter saves `wet_rework.drying_clock` as `"deposition"`. The existing exponential working fraction still decays between contacts. Canvas transport carries the absolute twelve-open-time cutoff with the portion of a coat it moves. Previous journals without this field use their original clock. The preceding eight-action artist journal forked on the new engine with the same revision ID and all 180,000 pixels identical. The strict regression also checks the new option through journal export, fork and replay. [Previous journal and native record sizes](evidence/leveling-age/compatibility.json) · [Reference renders and regressions](evidence/leveling-age/verification.json)

A three-cell numerical control moved tagged blue twice below a younger red coat, with the blue placed in either of two lower strata. Blue reached its original deadline while red remained workable under both wait subdivisions. A second control displaced one parcel into two receiving cells. When two ages mix in a single stratum, that stratum keeps the younger cutoff and its remaining exponential inventory. Pigment held on a brush has no independent drying clock, and printing it starts a new on-canvas residence. Those approximations limit predictions for long pauses with a loaded brush and repeated mixing near the cutoff. The canvas cell grows from 160 to 168 bytes on this build. [Kernel controls](../../tests/wet_rework.cpp)

Run from the project root with the existing NumPy and Pillow benchmark environment.

```sh
python3 bench/leveling_age.py
python3 bench/leveling_coupons.py
python3 paint.py regress --strict-reference
```
