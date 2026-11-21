# What the exterior coat contributes to a light stroke

At the same starting load and pressure, the evenly wiped flat deposited **9.17 units** on prepared ground. Of these, **7.25 came directly from the exterior store** at the tip footprint and **1.92 from the tip store**. Holding the exterior stock in the brush during that part of contact cut the total to 1.99. Allowing both stocks to print while removing the coat’s increase in transfer across the grain cut it to 0.92. The exterior supplies paint and lets both stocks transfer more paint at the sites the tips reach.

The recommended configuration retains both mechanisms. The exterior-only change is rejected as a remedy for parallel tracks. Restricting the extra transfer to exterior paint made the light stroke fainter and left the loaded grooves equally parallel. The useful change for an artist agent is a replay query that follows paint from any one brush store into later marks.

![Whole prepared-ground pulls with a twofold enlargement of the same native crop below each. Left column evenly wiped at 0.20 pressure. Right column fully charged at 0.58.](evidence/coat-access/Tip-access.png)

## Separate the sources

Every comparison within a column used the same handle path, material pitch (50 µm), two consecutive clean lanes, lighting and initial brush inventory. Both pressures were tested on both loads and supports for the recommended rule, the omitted grain boost and the exterior-only alternative. The material experiment retains the original shape of the tip footprint and its measured-ground intersection. The grain boost increases the fraction of demand accepted within it. The controls retain ordinary flank release, peeling and exchange between brush stores. Paint held back stays available for later use.

| Transfer rule on prepared ground | Wiped, pressure 0.20, pulls 1 / 2 | Wiped, pressure 0.58, pulls 1 / 2 | Fully charged, pressure 0.20, pulls 1 / 2 | Fully charged, pressure 0.58, pulls 1 / 2 |
|---|---:|---:|---:|---:|
| Recommended | 9.17 / 6.30 | 45.50 / 22.66 | 69.70 / 50.08 | 364.76 / 229.28 |
| Omit coat’s increase in grain transfer | 0.92 / 0.74 | 12.23 / 7.14 | 69.70 / 50.08 | 364.76 / 229.26 |
| Give the extra transfer only to exterior paint | 7.62 / 5.16 | 35.06 / 15.21 | 69.70 / 50.08 | 364.76 / 229.26 |

Values are total gross paint deposited in native volume units. At pressure 0.20 on the wiped brush, disabling both the direct exterior supply and the grain boost left 0.19 units. At the other extreme, accepting the entire geometrically resolved footprint without the grain factor nearly doubled the deposited paint to 17.88. The central area still had zero sites above the strong-blue threshold and its transverse profiles 1 mm apart were slightly more alike (correlation 0.82 versus 0.80). The visible marks give no reason to promote either extreme. [Per-pull volume, exact empty area, blue contrast, thickness, residual load and displacement](evidence/coat-access/comparison.json)

In the wiped light pull the lower and upper relief quarters each contained 693 sites. The recommended rule printed 0.113 units from the tip store in valleys and 0.350 on crowns. Omitting the boost cut these to 0.005 and 0.042. Direct tip-or-exterior deposits reached 423 valley sites with the boost and 419 without. Most of the change was in quantity at sites already reached. On the smooth control the total fell from 9.92 to 0.55. Material amount, zero-height gaps, visible ground and bristle contact are separate observations. Primer tooth, wet height and the interior/exterior distribution of physical paint remain unmeasured for this brush.

## Check what the brush does next

The same red brush picked up 73.55 units of tagged blue from a common wet stripe, redeposited 39.87 on the crossing, then delivered 20.70 and 7.43 to two clean prints. Limiting extra grain transfer to exterior paint reproduced all three deposits to 0.01 unit. Holding back the direct exterior supply reduced these to 25.89, 4.28 and 2.73. The direct supply matters well beyond a wiped passage.

In synthetic mirrored crossings, halving the movement step from 0.10 to 0.05 changed downstream donor from 0.3950 to 0.3936 with one tip and 0.6600 to 0.6566 with two overlapping tips under the recommended rule. Reversing the mirrored pass changed downstream donor by less than 0.000001 unit. The exterior-only alternative gave the same values at this precision. These checks cover mirrored transfer and sampling sensitivity on uniform tooth. [One- and two-tip controls, both directions and four step sizes](evidence/coat-access/comparison.json)

All four previously inspected oil flicks retained the same measured tail lengths across the grain alternatives. In the fourth mark, the share of visible gradient energy across the dominant grooves stayed at 2.04%. The filmed reference shows roughly 10%. Net paint on the two simulated receiver prints changed from 91.017 and 84.988 to 91.014 and 84.982 with the exterior-only alternative. The film documents the whole mark and the direction of the visible grooves. Its actual tip pressures and paint-store inventories are unknown. These four marks served as development checks. [Four registered gestures](evidence/coat-access/filmed.json) · [Physical close-up and lighting analysis](Groove-direction.md)

## Where delivery is limited

For each moving hair, measure the interior paint requested **after** geometric contact, grain acceptance, crown filling and the exterior share. Compare this with the distance-limited budget of that hair on that step. Sum the smaller of the two over the stroke. This is an upper bound at the observed contacts. Changing actual withdrawals could change later stocks, contact and surface state.

| Prepared ground, first pull | Interior cell demand after contact | Sum of tip budgets | Matched per-step upper bound | Actual direct tip paint |
|---|---:|---:|---:|---:|
| Wiped, pressure 0.20 | 20.41 | 8.68 | 8.55 | 1.92 |
| Wiped, pressure 0.58 | 108.43 | 69.73 | 66.85 | 14.76 |
| Fully charged, pressure 0.20 | 49.46 | 37.54 | 27.70 | 10.65 |
| Fully charged, pressure 0.58 | 419.90 | 285.80 | 235.01 | 139.22 |

The current feed scales each accepted cell request by the tip budget divided by demand before contact. That leaves substantial headroom even where the ground accepts paint. The next experiment should distribute a bounded supply across accepted sites in proportion to their requests, and independently check whether it strengthens a few broken tracks or just thickens every groove. Compare both pulls, loaded coverage and ridges, overlapping tips in both travel directions, and donor on both clean prints. A matched-total control should distinguish the effect of placement from the effect of adding more paint. The physical comparison remains the weighed wipe and two pulls on the smooth and prepared specimens in the existing capture plan. [Per-stamp bounds on both supports](evidence/coat-access/feed-bounds.json) · [Physical validation plan](Roadmap.md#prioritized-physical-validation)

## Replay the measurements

The public query below follows paint present on the exterior immediately after the edge wipe through the next two pulls. It reports how much stays in each brush store, lands on the canvas or leaves through a wipe, along with the original tagged-pigment fraction. The optional route breakdown distinguishes direct tip contact from flank and lift. In the saved study 81.06 units were initially on the exterior and 43.76 of them passed through direct tip contact during the first pull. The equivalent live journal request is `{"op":"carry","after":3,"brush_store":["flat","skin"],"routes":true}`. [Replayable edge wipe](evidence/selective-wipe/wipe-one-edge.json)

```sh
python3 paint.py carry outputs/paint-physics/evidence/selective-wipe/wipe-one-edge.json --after 3 --brush-store flat skin --routes
python3 bench/coat_access.py
python3 bench/coat_access.py --budgets
python3 bench/coat_access.py --film /path/to/thurman-original.mp4
python3 paint.py regress --strict-reference
```

The film check authenticates the original MP4 against the archived SHA-256 and reproduces the fourth recommended image and both print readings from the first-wetting study. The store observer is also tested after mixing, reloading, a second brush and wiping, with both the public CLI and a forked live journal. [Original film](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4) · [Strict regression and build identity](evidence/coat-access/regression.json)
