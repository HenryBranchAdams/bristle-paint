# What a lighter landing leaves for the next stroke

A loaded flat can give two very different next prints after an apparently blank pass. On the smooth receiver, changing the first peak from zero to one billionth deposited zero paint in both cases. On the next landing, the ordinary engine released 0.03853 and 0.02282 modeled mg of previously recovered paint. Paint that moved from the exterior into the spaces between the bristles accounts for most of the difference.

## Pressing the same recovered coat

A 3 mm flat laid a two-color trail, was wiped, then returned along it with a 0.2 mm offset. The brush emerged carrying 0.40249 modeled mg from the trail. The tips received 0, 0.1 or 1 mg of fresh paint before making two prints without reloading. The first peak varied across seven settings, with the original pressure curve scaled proportionally. The second peak stayed at 0.62. These normalized peaks are handle commands. A force trace on the physical flat is needed to map them to newtons. At every setting the start time, speed, roll, lean, path and lift timing were held fixed. The first receiver could be planed smooth while leaving the original trail and second receiver on the prepared ground. Per-hair state digests matched on entry for each dose and passive label.

| Fresh tip load | First peak | First print from trail | Second print from trail |
| ---: | ---: | ---: | ---: |
| 0 mg | 0.31 | 0.0101 mg | 0.0390 mg |
| 0 mg | 0.93 | 0.1401 mg | 0.0152 mg |
| 0.1 mg | 0.31 | 0.0061 mg | 0.0185 mg |
| 0.1 mg | 0.93 | 0.1002 mg | 0.0167 mg |
| 1 mg | 0.31 | 0.0660 mg | 0.0616 mg |
| 1 mg | 0.93 | 0.1689 mg | 0.0359 mg |

These six examples use the prepared receiver. The 1 mg top-up gave a substantial band even at peak 0.31. At that peak with a 0.1 mg top-up, half the flank deposit had landed by 59 ms and half the direct tip deposit by 98 ms. At 1 mg and peak 0.93 the direct tips printed 0.1225 mg of old paint and the flank printed 0.0251 mg. The colored images include fresh and recovered paint. The labeled masses count only paint that originated on the trail. Across all 42 public-engine conditions, the largest difference between incoming trail paint and the sum of both deposits and the final wipe was 0.00000011 mg. This mass scale uses assumed pigment densities. [Transfer routes, millisecond quantiles and balances](evidence/print-pressure/sweep.json)

![First receiver prints on the prepared ground, with the same native strip below each whole mark. Columns vary peak pressure. Rows vary fresh tip load.](evidence/print-pressure/Matched-prints.png)

## The first receiving ground

At a 0.62 peak, the 1 mg top-up produced continuous paint across the same 3.35 × 0.85 mm interior strip on both grounds. It took about four times as much total paint off the brush as the 0.1 mg top-up. More pronounced relief on the prepared panel survived substantial optical hiding. The physical comparison should register the bare primer and painted strip to the same coordinates.

| Fresh tip load and peak | Ground | Median wet film | Surface relief¹ | Backing contrast remaining² | Total brush mass after first print |
| --- | --- | ---: | ---: | ---: | ---: |
| 0.1 mg, 0.155 | Smooth | 0.059 µm | 0.12 µm | 97.7% | 0.5014 mg |
| 0.1 mg, 0.155 | Prepared proxy | 0.042 µm | 50.0 µm | 98.4% | 0.5019 mg |
| 0.1 mg, 0.62 | Smooth | 2.21 µm | 5.0 µm | 51.0% | 0.4458 mg |
| 0.1 mg, 0.62 | Prepared proxy | 2.19 µm | 50.8 µm | 50.9% | 0.4434 mg |
| 1 mg, 0.62 | Smooth | 9.42 µm | 11.2 µm | 13.1% | 1.1588 mg |
| 1 mg, 0.62 | Prepared proxy | 9.24 µm | 56.1 µm | 13.9% | 1.1616 mg |

¹ 90th minus 10th percentile of the final top surface. All six windows had positive modeled film at every native site. At the lightest pressure, only 26.2% of the smooth strip and 8.1% of the prepared strip exceeded 0.1 µm. Neither strip had a site above 1 µm. At the 1 mg top-up, 84.7% and 81.5% exceeded 5 µm. These illustrative thresholds expose numerical traces. A physical area comparison needs the actual instrument’s height detection limit.

² Diffuse light-minus-dark luminance of the deposit divided by that of the bare backing at the same location using the built-in RGB renderer. A material-state check accompanied each pair. Initial total brush mass was 0.5025 or 1.4025 mg. The marked-trail replay separately tracked the provenance of each print. [Material and optical fields](evidence/print-pressure/grounds.json)

![Matched first receivers at whole-mark size and the same 50 µm native sample strip at threefold enlargement.](evidence/print-pressure/Receiver-grounds.png)

## Where the pressure discontinuity comes from

In the ordinary kernel, any positive commanded pressure enables travel-driven exchange between neighboring coats and between the exterior and a protected store on each hair. It does this before resolving the individual tips against the working surface. On the smooth receiver with a 0.1 mg top-up, the near-zero pass raised recovered paint in the sheltered store from 0.00337 to 0.20503 mg. Disabling only that storage exchange on this pass restored the next print to 0.03412 mg. Disabling only exchange between neighbors gave 0.02744 mg. Disabling both gave the zero-pressure result of 0.03853 mg. The second stroke always ran with ordinary mechanics.

A bench variant allowed travel-driven exchange on hairs that touched or entered paint at the preceding sample. Neighboring exterior films could exchange if either endpoint reached the surface. On smooth ground it removed the discontinuity at one, two and four times the usual movement sampling. On the prepared ground the near-zero second print rose from 0.02281 to 0.03811 mg. Local high spots can still be reached. With an ordinary 0.62 peak on the prepared ground, the variant shifted the two prints from 0.03943 / 0.01665 to 0.03983 / 0.01613 mg. Its protected inventory also moved from 0.0684 to 0.0739 mg when movement sampling was refined fourfold. This use of previous contact remains a diagnostic. Actual wet neighboring hairs can exchange paint while clear of the ground. [Exchange, contact and movement-sampling controls](evidence/print-pressure/exchange.json)

## A pass that clears every bristle

Lowering the first smooth receiver by 1 mm put it beyond even the full 0.5 mm modeled indentation. At the same 265 ms duration and 0.155 pressure peak, compare a stationary handle, half the lateral travel and the full travel, with roll fixed. There were zero solid or immersed bristle samples and zero transfers on the first pass in all 18 combinations of travel, pressure and exchange rule. Ordinary exchange still moved more recovered paint into the pockets as the handle traveled farther.

| Travel in air | Sheltered after first pass, ordinary | Second print, ordinary | Second print, local-contact trial |
| --- | ---: | ---: | ---: |
| Stationary | 0.04181 mg | 0.03603 mg | 0.03854 mg |
| Half travel | 0.19786 mg | 0.02453 mg | 0.03854 mg |
| Full travel | 0.20496 mg | 0.02282 mg | 0.03854 mg |

At peak 0.62 the local rule left exactly the same exterior and pocket inventories across travel distances, yet the second print still varied. Copying only the previous unpressed run’s bristle deflection and compression into the full-travel brush brought its second print from 0.039262 to 0.039243 mg. Copying only which adjacent hairs were bridged gave 0.038550 mg. Copying all three fields recovered the unpressed 0.038532 mg to within 0.000000001 mg. The intervening canvas, elapsed time, and every paint store stayed live. The stored bridge connections explain most of the residual in this case. A next model can test how bridge formation and separation depend on relative hair motion and time, independently of translating the whole tuft or specifying normal pressure. [Clearance, store inventories and brush-state substitutions](evidence/print-pressure/clearance.json)

## Physical comparison and replay

Kuge's instrumented flat-brush experiment shows why vertical force, horizontal drag and film thickness deserve separate readings. At fixed indentation, for one shortened pig-bristle brush and pigmented glycol coating, raising speed from 27.8 to 70.6 cm/s changed drag from 449 to 527 gram-force, normal force from 721 to 630 gram-force and mean film from 28 to 35 µm. The brush worked a precoated Mylar strip repeatedly. This measures a different fluid and contact history. It gives no measurement of color remaining between hairs after a clean landing. [Kuge, Tables 3–4](https://www.jstage.jst.go.jp/article/shikizai1937/54/2/54_61/_pdf) · [Existing physical fit and its errors](Flat-brush-trials.md)

For the oil trial, start from a reproducible recovered coat. Compare a stationary airborne hold, translation in air for the same duration, and the same translation with a measured first contact. Use the same second print for all three. Record the side-view gap, a registered footprint and repeated mass or pigment assays for the two prints and the wipe. Pair smooth and primed coupons with the same brush, paint lots, force schedule, orientation and loading. The existing loaded, lightly loaded and wet/set overpainting comparisons supply the other surface controls. [Paired support experiment](Prepared-canvas.md) · [Capture and registration](Registered-capture.md)

Run `python3 paint.py set-pressure studies/artist-flat.json lighter.json --at 5 --peak 0.31` to change one stroke and replay its consequences. A journal accepts `set-pressure` as a read-only edit preview. Run `python3 bench/print_pressure.py` with NumPy, Pillow and a C++ compiler to reproduce this study. The recommended oil configuration still uses the embedded 50 µm prepared-cotton proxy with a rigid, nonabsorbing backing. A registered scan of an identified primed roll and timing of exchange in a real oil-loaded flat remain outstanding.

The strict public regression passed on arm64 with Apple clang 21.0.0. The loaded pull, dry tail and wet crossing matched the stored decoded pixels. The stationary blue-under-red stack at 300 seconds gave RGB (230, 0, 0), four ordered entries and 0.0336897 workable units for both one and sixty updates. The pressure-edit regression also forked an existing journal and matched the final image from a complete revised-study replay. [Persistent aging regression](Ordered-aging.md) · [Public replay checks](../../bench/regression.py)
