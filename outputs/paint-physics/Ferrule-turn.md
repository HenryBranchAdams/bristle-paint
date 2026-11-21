# Which part of a blue turn comes from the brush?

The earlier replay treated the flat as if the painter rotated it broadside to the path through every bend. Holding the ferrule at its initial in-plane angle cut width error from **17.0 to 8.1 source pixels** across three further thick-oil curves. The brush then draws closer to its narrow edge as the hand changes direction. The tests use the annotated spine as a handle path. The scans give the painted result and leave the actual ferrule angle and side loading unknown. [RealBrush authors’ paper and acquisition method](https://gfx.cs.princeton.edu/pubs/Lu_2013_RPW/Lu_2013_RPW.pdf) · [All station profiles and material ledgers](evidence/ferrule-turn/turns.json)

![Physical curved stroke next to matched variations in orientation, starting load and color](evidence/ferrule-turn/Turn-and-load.png)

Stroke 06 is the previously inspected turn. The brush starts at the lower right. Its dark area is distributed across both sides of the bend. The sampled outer half was **26.2%** dark and the inner half **27.2%** dark. Loading the dark paint on the outside of the simulated flat produced **5.2%** and **0.0%**. Swapping the two colors moved the band to the opposite side. The simulation can make a two-color line at will. The physical mark needs a broader explanation than an outside-loaded brush.

## How rotation and loading were separated

The path, elapsed time, pressure, cotton height map, pose sampling, lights, seed and render scale were identical between versions. Rotations follow the native shortest-turn convention between poses. The agent can retain the whole rotation, retain half, or hold the initial angle. These are changes to the in-plane brush orientation. The command leaves lean alone.

The amount comparison uses 2.818 mg of simulated wet paint at equal assumed component densities of 1.5 mg/mm³. The even control puts half on each side of the ferrule. The unequal control puts 75% on the side initially facing outside the overall turn. A full-charge control uses 5.636 mg. These masses follow from the chosen length and depth units. The physical brush was never weighed. Both two-color arms use equal quantities of the same two colors and swap their positions. The darker endpoint comes from the blue-channel bottom decile of red-below-96 pixels on each of four earlier development marks. Its inferred color is #1a38ba. The study supplies no evidence of a second pigment in the physical paint.

| Mean absolute width error in source pixels | 07 | 11 | 17 | Mean |
| --- | ---: | ---: | ---: | ---: |
| Even charge, broadside to path | 21.0 | 14.2 | 15.9 | 17.0 |
| 75% outside, broadside to path | 19.7 | 12.4 | 14.8 | 15.6 |
| Even charge, half the rotation | 14.3 | 12.1 | 5.8 | 10.7 |
| Even charge, fixed angle | 10.8 | 8.5 | 4.9 | 8.1 |

At 81 stations through the middle 80% of travel we sampled a strip extending one nominal width to either side of the spine. Width is the span between the outermost samples with red below 224 on the 0–255 scale. The receipt also records occupied width, which excludes enclosed gaps. Dark samples have red below 128 and blue below 214. Inside and outside follow the sign of the overall turn, so a local reversal can reverse their geometric meaning. The comparison uses bilinear samples of the authors’ extracted strokes registered by the marked ribs, with white outside their bounds. Results apply to these four curves on one sheet. [Study and scoring code](../../bench/ferrule_turn.py)

### Can one thick blue make the dark band?

The full and half charges were also rendered through a single finite-layer blue with a deeper opaque limit. We refitted green and blue attenuation against the four earlier marks using the previous red-code anchor and midtone procedure. This changes only the optics. At the film depths left by the replay it still produced no samples below both dark thresholds on any of the four body strips. On white, that fitted profile requires 15.16 native depth units to cross blue code 214 under diffuse light. The deepest body sample across all four full-charge replays reached 1.39 units. This is a discrepancy between the optical fit and the simulated film. Neither depth has been measured on the reference stroke. Known-thickness wet films from the same batch, on both dark and light ground, would distinguish them and establish the native-depth scale. Diffuse and raking illumination of the same turn would separate color change from relief lighting. [Film coefficients](evidence/ferrule-turn/deep-film.json) · [RGB fit and body depth samples](evidence/ferrule-turn/turns.json) · [Earlier midtone fit](Tracks-on-cotton.md)

## Where the wet blue goes on the next two landings

A separate simulation drives a clean receiver across a tagged blue stripe beneath two fresh red coats. The receiver curves away from the stripe, then makes two straight prints on initially clean, separated coupons. At 2×, turning it through 78° recovered **0.333 mg** of blue. Holding the ferrule fixed recovered **0.318 mg**. The fixed-angle pickup was distributed **0.019, 0.144, 0.120 and 0.035 mg** across the four quarters of the ferrule. Roots group the hairs so a bent hair stays in its original quarter.

| Render scale | Turning, first / second print (µg) | Fixed, first / second print (µg) |
| --- | ---: | ---: |
| 1× | 4.38 / 3.19 | 3.13 / 2.80 |
| 2× | 3.88 / 3.33 | 3.21 / 2.92 |
| 4× | 3.20 / 2.90 | 2.62 / 2.51 |

The effect of the gesture survives grid refinement, and the absolute printed masses still vary appreciably. On the turning first print, tip delivery fell from 3.19 to 3.00 µg between 1× and 4×, while transfer from the bristles’ outside coating fell from 1.19 to 0.20 µg. The latter accounts for 84% of the reduction. No blue was picked back up on this print. The next comparison should match the distribution of paint on the bristles at touchdown to distinguish a loading discrepancy from a release discrepancy. Aging the blue for thirteen open times, wiping after pickup, or omitting the blue gave zero donor in both coupons at 2× for both orientations. Each coupon was checked before the first print. A journal fork at revision 9 accepted the new angle, retried an action and reproduced the final 2× image and first-print mass. [Three scales, negative controls, mass and replay identities](evidence/ferrule-turn/prints.json)

We found a conversion error in the earlier lift regression. It summed cell depths on the 2× grid and omitted the cell area of ¼ material square unit. Its recorded print masses were four times too large. The corrected original pair is **3.226 and 2.890 µg**, and the tapered pair is **3.693 and 2.853 µg**. Regional weighing now includes the cell area and checks its full-canvas result against the native total. The main pressure-routing study already included this factor. [Corrected lift receipt](evidence/lift-inputs/regression.json) · [New regression and accepted swatches](evidence/ferrule-turn/regression.json)

## Headless controls

From the repository root:

```sh
D=outputs/paint-physics/evidence/ferrule-turn
python3 paint.py inventory "$D/edge-loaded-turn.json" --at 2 --brush flat --bins 4
python3 paint.py orient "$D/edge-loaded-turn.json" fixed.json --rotation-fraction 0
python3 paint.py render fixed.json fixed.png --film-palette "$D/two-blues.json"
python3 paint.py orient "$D/turned-crossing.json" fixed-crossing.json --at 10 --rotation-fraction 0
python3 paint.py weigh fixed-crossing.json --at 12 --crop 200 0 150 150
```

The same commands are available in a live session. Send an `orient` request with a proposed stroke and `rotation_fraction`, then append the returned stroke to the desired fork. The preparation is read-only. An `inventory` request accepts integer `bins` from 1 to 128. Its `across` array contains the hair count and the tip, belly, skin and pocket contents for each equal interval across the ferrule, including empty intervals. A calibrated `weigh` request accepts a rectangular pixel `crop` and reports the base, donor and total mass in that region alongside the whole ledger.
