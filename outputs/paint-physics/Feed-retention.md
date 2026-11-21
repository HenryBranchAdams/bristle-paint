# Paint left at the tips, and the color it leaves behind

Slowing internal exchange helped the second pull of a lightly loaded flat and weakened the fourth pull of a heavily loaded one. Separating the two directions accounted for most of that tradeoff. Allowing a quick return from the belly sustained the loaded brush. Retaining more paint at the tips mostly strengthened the **first** light stroke. Its next mark still faded across the width. Keep the existing recommended flat and treat direction-dependent timing as a research control.

## Four pulls from one charge

Each pull travels 12 mm on a fresh copy of the same prepared ground. The 3 mm flat, motion, initial dose, optics and lighting repeat exactly. The second-pull experiment replays the previous physical-scale setup. The comparison changes the time taken to equilibrate tip and belly fill. Lower values move paint faster. Quantities below are native volume units. Strong blue is the fraction of the fixed interior window above 75% of its ground-to-pigment chroma range.

| Time from tips into belly / from belly to tips | 20% charge, deposits on pulls 1 / 2 / 4 | Strong blue on pull 2 | 86% charge, deposit on pull 4 | Strong blue on loaded pull 4 |
| --- | ---: | ---: | ---: | ---: |
| 0.16 / 0.16 s, recommended | 94.1 / 16.9 / 10.3 | 0% | 143.3 | 20.4% |
| 0.64 / 0.64 s | 166.2 / 22.8 / 6.1 | 0.1% | 94.8 | 3.9% |
| 0.64 / 0.16 s | 166.2 / 22.8 / 6.1 | 0.1% | 141.6 | 19.7% |
| 2.56 / 0.16 s | 211.9 / 39.9 / 8.6 | 1.3% | 140.6 | 19.1% |

![Light and heavily loaded flat, with two exchange times, on the first, second and fourth pull](evidence/feed-retention/Successive-pulls.png)

Changing timing **only after the first lift** from 0.16 to 0.64 s moved the second light deposit from 16.91 to 17.43. Changing it only on the first pull reduced that deposit to 14.82 despite nearly doubling the tip inventory at touchdown. On the slower brush, introducing a 0.64 s wait between the first two light pulls reduced the second deposit from 22.77 to 14.24. An identical wait on the heavily charged slower brush increased the second deposit from 201.56 to 212.04. The sign of the fill imbalance matters. [Fourteen load, timing and wait sequences](evidence/feed-retention/pulls.json)

The direction-only experiment preserves each hair’s capacity, equilibrium fill and total pigment. Its symmetric cases reproduce both public timing settings exactly. Among the two alternating placements of a light charge, even the longest inward time tested gave only 1.4–1.6% strong blue on the second pull. The baseline, grouped and delayed trials retain their native inventories, cross-track thickness distributions and exact-empty counts. [Thirty direction and placement sequences](evidence/feed-retention/direction.json) · [Native details](evidence/feed-retention/Directional-pulls.png)

## Wet pickup and two clean prints

With the blue donor field and the initial red brush held fixed, slowing the red brush from 0.16 to 0.64 s raised pickup from 73.55 to 74.00 tagged blue units. Blue on its next two clean landings changed from 20.70 and 7.43 to 20.07 and 7.52. Changing the donor brush as well yielded 20.51 and 7.75. Across thirteen previously inspected photographed oil crossings, the mean far blue score increased from 0.168 to 0.180, against 0.342 observed. At 2.56 s it reached 0.184. The ordinary arm reproduced the archived score for every scan. These are development comparisons on the registered analysis grid. Handle motion, loading and within-brush exchange were unmeasured. [Matched donor, receiver and prints](evidence/feed-retention/crossing-and-prints.json) · [Photographed crossings](evidence/feed-retention/loaded-crossings.json)

## Wiping to the same load

Louise Reynolds demonstrates dry brushing with undiluted oil after rubbing most of a dipped charge onto a rag, then applying it lightly over touch-dry paint. The public study uses that sequence as an operating test. Its `wipe` removes the specified fraction from every brush store. Selective removal by real cloth and the physical fraction remaining are unknown. The simulator uses a set brown coat for a reproducible support. [Artist’s demonstration and photographs](https://www.jacksonsart.com/blog/2025/06/19/dry-brush-painting-technique-for-oil-acrylic-watercolour-and-ink/#Oil_Dry_Brush_Painting_Technique) · [Replayable study](evidence/feed-retention/wiped-on-set.json)

A direct 20% load left 358 units at the tips. An 86% load wiped down by 76.74% left 91 there. Both had **540.41 units total** and 81 on the exterior. At peak pressure 0.20 the directly loaded and wiped brushes deposited 12.09 and 6.48 units on the bare prepared ground. On the set coat they deposited 22.93 and 11.62. The set coat contributed zero picked-up paint. [Deposits and material fields](evidence/feed-retention/wiped-pass.json) · [Whole-pass comparison](evidence/feed-retention/Wiped-pass.png)

At peak pressure 0.05, 78.6% of the sampled set passage received no direct transfer from the brush. Only 4.2% had zero new pigment at lift. At peak 0.20 those figures were 15.6% and 0%. The moving paint can fill spaces between direct contacts. This separates the mechanical reach of the bristles, the final film, and the visible interruption. All paint and donor ledgers were checked. [Pressure series on bare and set supports](evidence/feed-retention/light-pressure.json)

## The lavender cast over brown

The test uses buff RGB (236, 225, 181). On the set brown, the native diffuse renderer made blue the strongest channel by more than five code values at **514 of 2,001** sampled sites. At one site, 3.70 µm of buff moved the diffuse RGB from (93, 57, 52) to (128, 117, 164). A two-flux calculation with equal scattering across the three bands gave (134, 121, 116) when matched to the original luminance at that site. Both comparisons used the same deposited field and same underlying diffuse surface. The native optics derive each band’s attenuation from the opaque color. Under that rule the blue band approaches its opaque value faster here. The two-flux view is an optical diagnostic with assumed scattering. [Frozen paint, native diffuse values and matched-brightness controls](evidence/feed-retention/scumble-color.json)

![Cured brown surface, native buff overpaint and alternative at matched luminance, with 2× details](evidence/feed-retention/Buff-on-brown.png)

**A blue cast can occur in real oil.** Gonzalez and colleagues compared two sizes of hydrocerussite crystallites in linseed oil at the same reported 60 µm layer thickness on test paper. Reading their Figure 6, the fine grade reflected approximately 61% at 450 nm and 30% at 650 nm. The coarse grade reflected 63% and 61%. This is direct evidence that a pigment’s scattering properties matter. The buff in the engine has only a specified RGB value. Neither the blue cast nor the neutral alternative establishes the color of that particular physical paint. The published pair gives a separate physical target for an optics model that accepts material-specific data. [Published experiment and Figure 6](https://doi.org/10.1038/s41598-020-78623-5) · [Figure sampling and checksum](evidence/feed-retention/lead-white.json)

The next optical comparison should predict the color of a measured light paint over a dark backing from a thickness series and reserve a second backing or thickness. Within the existing physical capture sequence, weigh the brush before and after wiping and after two pulls. This will constrain whether the amount released, the way it is distributed and the color it produces agree for the same paint.

## Reproduce

The public render reproduced the study’s full 292 × 188 comparison crop pixel for pixel. Its final PNG SHA-256 was `dd5cfc99fe3bada19a436576e111d351c69f760f3f1a39ff5cd03711d94cf317`. The public replay requires Python and the bundled renderer. The research comparisons use the numerical Python environment. The scan archive and Figure 6 image are external inputs.

```sh
python3 paint.py render outputs/paint-physics/evidence/feed-retention/wiped-on-set.json wiped.png
python3 bench/feed_retention.py
python3 bench/feed_retention.py --scans /path/to/RealBrush.zip
python3 bench/directional_feed.py
python3 bench/wiped_pass.py
python3 bench/scumble_color.py
python3 bench/lead_white_bands.py /path/to/41598_2020_78623_Fig6_HTML.png
```
