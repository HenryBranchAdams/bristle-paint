# What the ground changes before and after a wet pickup

With the same thin blue film at the same five landing sites, a clean flat picked up **9.8–14.2% less blue on the prepared proxy than on smooth ground**. Changing the surface on which the blue was originally painted could either increase or decrease later pickup at a given site. A single pair of finished marks conceals these two effects.

## Transfer through two clean landings

The artist flat laid four blue stripes, using the same path and either 0.95 or 0.20 of a full charge on each support. We copied each resulting mobile depth field at its original 50 µm pitch to both supports as a fresh blue film. Every receiver started empty, with the same hair geometry and a new contact history. It pressed at one spot or slid 3 mm along the stripe. The complete wet brush then made two strokes on a common smooth panel. Resting flow was disabled for this comparison. The accounting follows actual donor on the brush and both panels. All amounts below are native simulated volume. [Depth-field hashes, brush stores and ledger measurements](evidence/support-handoff/exchange.json)

| Original donor and gesture | Ground under pickup | Blue held after lift | First clean print | Second clean print |
| --- | --- | ---: | ---: | ---: |
| Light donor painted on smooth, stationary press | Smooth | 2.051 | 0.0273 | 0.0283 |
| Same film | Prepared | 1.771 | 0.0235 | 0.0243 |
| Light donor painted on prepared, stationary press | Smooth | 2.585 | 0.0348 | 0.0360 |
| Same film | Prepared | 2.331 | 0.0313 | 0.0324 |
| Loaded donor painted on prepared, 3 mm slide | Smooth | 86.31 | 11.70 | 2.94 |
| Same film | Prepared | 85.80 | 12.26 | 2.66 |

The earlier paired test changed the film, pickup surface and printing surface together. Here a change of pickup surface alone reduced blue held after the loaded slide by 0.51 unit, yet the first print gained 0.57 unit and the second lost 0.27. Brush inventory at lift is insufficient to predict the print. On the light prepared donor, the two prints after sliding received only 0.96 unit in total out of 23.56 held. Most of that inventory was on the outside of the hairs. A physical interrupted stroke can test whether the simulated coat releases too reluctantly. [Preceding lift test](Swept-transfer.md) · [Store-by-store handoffs](evidence/support-handoff/exchange.json)

![Two clean impressions from each persistent brush, at the same scale on the same smooth panel](evidence/support-handoff/Clean-prints.png)

The plate shows the starter's two clean impressions after each slide, at native sampling and exposure. In the light arms, the blue impressions are faint even though the brush carried a measurable inventory. The blank-donor control produced zero pickup and zero prints.

**Position check.** The light stripes contained 139.05 and 139.60 units. We equalized both to 139.05, froze the starter settings, then repeated the press at four additional positions along the same stripe. Across all five sites, the prepared pickup surface reduced the amount held in every paired comparison. On smooth ground at the original site, switching the donor to the film laid on prepared ground raised held blue from 2.05 to 2.58. At another site it lowered it from 2.77 to 2.63. The model predicts spatial redistribution within a stripe. The five sites share one reconstructed fabric patch and one deterministic brush. [Locations, volumes and paired results](evidence/support-handoff/exchange.json)

## Directing the next print

After an identical slide through blue, the same brush made two impressions. Only the pressure curve of the first print changed. Both print paths, timing, support, second pressure curve and incoming brush stores matched. With blue picked up from a loaded stripe, increasing the first peak from 0.31 to 0.93 raised its deposit from 3.15 to 21.21 units and reduced the second deposit from 8.64 to 1.41. The light-donor brush had much less paint to give. Even at 0.93 the first print received only 0.82 of 23.56 units on the brush. This gives the agent an operating choice while exposing the very low release of a thin exterior coat. [Six pressure forks and accounting](evidence/support-handoff/receiver-pressure.json)

![Each tile contains the altered first blue impression on the left and the same second gesture on the right, at native sampling](evidence/support-handoff/Receiver-pressure.png)

## Overpainting a buried weave

The engine uses the current firm and free surfaces for individual tip contact. Its tuft-wide drag and one part of its lift adhesion sampled a smoothed map of the original ground. An idealized control filled two different supports with set paint up to exactly the same level, added the same thin wet blue film, and gave the receiver the same gesture. The rigid model should then produce the same wet pickup on both.

With the original calculation a 3 mm slide on the buried prepared ground retained 29.12472 units against 29.09426 on the buried smooth ground. The new option computes the same tuft-wide average from ground height plus immobile paint at the start of each stroke. The two amounts now agree within 0.000001 unit. Both later prints agree within the test tolerance. A separate pair uses a known sinusoidal ground buried up to 60 µm. The high plane used to cover every peak of the prepared proxy is 693 µm above datum. It serves as a limiting case. Refining the same slide from 30 to 43 pose times with recorded transfers changed blue held on the wave control from 24.876 to 24.908. At each spacing the level-coated wave and smooth controls still agreed. The native test checks the tuft averaging calculation at 1×, 2× and 4×. [Native surface and contact test](../../tests/wet_rework.cpp) · [Replayable handoff benchmark](../../bench/support_handoff.py)

On the sinusoidal support we also kept the mean set-coat thickness at 60 µm and progressively filled the valleys. The same sliding flat retained 24.53 units when the coat fully conformed to the ground, 24.70 when half the relief remained, and 24.88 when the surface was level. Both models already reproduce most of that change through individual-tip contact. The tuft update removes the remaining dependence on the hidden support at full burial. These are numerical predictions for a prescribed geometry.

To use this option, set `canvas.ground_map.tuft_surface` to `"firm_at_touchdown"` in a copy of the artist study. The journal and its forks save this choice. It takes a new reading of the firm surface for each stroke. Individual tip contact and wet-film transfer still update during the stroke. In the ordinary fresh crossing, blue in the two receiver areas changed from 15.0962 and 5.4833 to 15.0959 and 5.4831. Twenty short overlapping strokes took 0.71 → 0.74 seconds at 600 × 300 and 3.98 → 4.14 seconds at 1200 × 600 on this host (median of three runs, resting flow disabled). The prepared starter retains its present settings. The strongest evidence for the option is the buried-ground control. [Fresh and aged artist sequences](evidence/support-handoff/artist.json) · [Timing and deterministic field hashes](evidence/support-handoff/cost.json) · [Journal and archived replay checks](evidence/support-handoff/verification.json)

**Aged donor check.** On a separate artist replay with leveling enabled, 0.000959 of roughly 426 blue units remained mobile after 13 open times and the red crossing picked up 0.000335. Dividing the wait into 13 intervals reproduced that result. With resting flow disabled, the same wait left zero mobile blue. At 26 open times the leveling-enabled arm also gave zero. Use the measured mobile donor as the criterion for a fully set control. A subsequent transport test traced this residual to the drying cutoff moving forward. The deposition clock in the current artist setup corrects it. [Controlled transfers and timed artist replay](Leveling-age.md) [Wait and gross-pickup checks](evidence/support-handoff/aged-inventory.json)

## Physical comparison

The physical target is a flat traversing a registered thin donor on a sealed smooth coupon and an identified batch of primed canvas. Record actual donor height at the landing patch, force and path, weigh the brush at lift, then weigh and image both receiving prints on the same support. Repeat on a leveled set coat and a conforming coat whose relief is measured. This comparison can test the predicted loss of pickup over a thin film and the share that prints on the next two strokes. Present paint-depth units, normal indentation and primer tooth remain model assumptions.

For an independent visual assessment, Qin et al. report 520 distinct hand-painted oil marks from one artist. The published record describes 295 × 295 standardized crops and augmented variants. Select original mark identities before evaluating texture or reserving a split. The publisher lists the archive behind login. We verified its metadata and did not use its images or infer brush load, support relief or force from this collection. [Paper, §4.1](https://doi.org/10.1145/3822182) · [ArtStroke dataset](https://doi.org/10.21227/t6bd-cs26)

Run the following from the repository root with NumPy, Pillow and the existing benchmark dependencies.

```sh
python3 bench/support_handoff.py
python3 bench/receiver_pressure.py
python3 bench/aged_donor.py
python3 bench/tuft_bed_cost.py
python3 paint.py regress --strict-reference
```
