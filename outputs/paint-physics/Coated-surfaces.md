# Paint transfer across the working surface

The current grain rule uses the height of the free surface above the working datum. On a smooth coupon, moving the brush and ground together by 125 µm while holding clearance and support states fixed changed the light deposit from 10.05 to 19.03 units. The fraction of contact a grain accepts should depend on the surface and paint it presents. A smooth surface at a different height should give the same grain response. Compensating the height origin in that term restored the original deposits and all decoded pixels in the light, firmer and loaded controls. Pressure displacement and resting flow were off for this test. [Height-origin controls and ledgers](evidence/painted-surfaces/origin.json)

## Match the brush position to the coating

The .36 retained edge wipe and the same 3 mm turning flat cross bare primer, 6 µm films in both wet and set states, and a nominal 80 µm of set paint. The first built-up coat conforms to the ground. The other fills to a plane with the same mean paint volume, leaving the highest crests exposed. The benchmark raises the simulated brush with the added mean height and keeps its path, pressure command, charge and timing fixed. Local relief and the wet or firm interface still affect overlap. The next two prints land on clean lanes at their original height.

Old coat paint carries a separate pigment tag. Thickness and runs below count only newly applied paint after redistribution. The full RGB record shows both colors and the underlying film. Across the set coats, the old layer remains immobile and its material field is unchanged.

The experimental grain rule compares the current free surface at a cell with four nearby samples, spaced 0.10 mm away at the usual material pitch. Symmetric sampling removes a common level or a local planar tilt in the interior. The measured height continues to determine contact, and the existing wet-film term still controls acceptance on mobile paint. The 180 µm scale for relative relief is an experimental response setting.

| Prepared ground | New paint in late band, standard → relative | Median new-paint run ≥5 µm, standard → relative |
| --- | ---: | ---: |
| Bare primer | 5.06 → 4.95 µm | 2.08 → 1.73 widths |
| Thin and wet | 4.56 → 4.45 µm | 2.30 → 1.70 widths |
| Thin and set | 5.16 → 4.95 µm | 1.98 → 1.73 widths |
| Built up and conforming | 5.49 → 4.95 µm | 2.20 → 1.73 widths |
| Built up and leveled in the valleys | 5.51 → 5.10 µm | 2.73 → 2.23 widths |

The stock brush left about 14 more paint units on the thick conforming layer than on bare primer. With relative grain, the first doses were 328.34 and 328.26 units at those same two surfaces. The smooth control showed the same stock elevation effect. The prepared valley-fill surface presents a flatter geometry than the conforming layer, so even the relative rule leaves longer tracks there. The old wet film is different. The brush picks up about 317 units of tagged donor at either grain setting, and much of the visible stroke records mixed and displaced paint rather than newly released blue. [Material fields, transfer ledger and two prints](evidence/painted-surfaces/comparison.json)

![Matched bare, wet, set and built-up layers with absolute and relative grain on prepared ground](evidence/painted-surfaces/prepared.png)

## What held under finer sampling

Reading relief from a snapshot taken before contact gave nearly the same median run lengths as reading the evolving surface, within 0.03 brush widths across bare, thin set and valley-filled controls. Halving the movement step preserved the dose trend, but weakened the breakup result. On bare ground the median was 2.23 widths in both models with the smaller step. The thin wet film still dropped from 2.28 to 1.85 widths. Many runs extend beyond the late window. [Pre-contact snapshots](evidence/painted-surfaces/snapshot.json) · [Finer movement](evidence/painted-surfaces/fine.json)

On a separate four-width pull at fixed brush width, the stock rule deposited about 3.3% more on the conforming coat than on bare ground at both 50 and 25 µm. The relative rule kept the gap below 0.08% at both pitches, and the next two clean prints stayed closely matched. Both rules pushed about 17–18% less new paint at the finer pitch. The shorter pull checks dose across pitches and the 25 µm run samples the same ground map. [Material pitch comparison](evidence/painted-surfaces/grid.json)

## Loaded brush and wet crossing

On prepared ground the loaded brush still delivered 790 units with the relative rule, compared with 794 with the stock rule. Against an identical wet donor stripe, the first and second clean prints carried 20.74 and 7.51 units of tagged paint, compared with 20.70 and 7.43. Pressure displacement on the crossing was 97.04 versus 97.07 units. The dose checks support trying the local rule on accumulated paint in a representative passage. The prepared relief and coating geometry in this study are modeled, and the brush response setting remains experimental. [Loaded passes and wet crossing](evidence/painted-surfaces/controls.json) · [Smooth control](evidence/painted-surfaces/smooth.png)

Reproduce the controls with `python3 bench/tooth_origin.py` and the coated surfaces with `python3 bench/painted_surfaces.py`. Add `--frozen`, `--fine` or `--controls` to the second command for the corresponding comparisons.

On Counterweight's accumulated paint, the local rule left the loaded glints nearly identical. Delivery over three pulls from one wiped load fell 10% on the 3 mm flat and 17% on the 0.60 mm flat. Much of the additional unreleased paint remained in the belly. This variant stays experimental. [Matched passage on replayed underpaint](evidence/counterweight/README.md#local-relief-on-accumulated-paint)

## Separate wet pickup from acceptance at the same contact

The prepared control laid out wet and set versions of the same conforming 20 µm film. At 0.58 pressure all 28 hairs had support, and the weighted footprint differed by 0.48%. Fresh body paint through the tip route fell from 144.37 units on set paint to 72.82 on wet paint. Reprinted donor added 96.15 units on the wet film, bringing gross tip delivery to 168.96. With pickup disabled, the wet film received 147.10 fresh units. Removing only the wet-face acceptance boost left the result near 73. The two stock receiving prints carried 94.21 and 20.56 donor units.

At 0.20 pressure, the footprint changed by about 6%. On that held-film control, the boost accounts for an increase from 7.94 to 10.74 fresh units. A separate trial reduced how much exterior paint the hair printed while crossing. It recovered only 9.35 fresh units at firmer pressure, weakened the light mark and carried more donor to both clean prints. These controls leave both pressure-driven displacement and resting flow off to isolate brush exchange. [Matched geometry, fresh and old pigment, and two prints](evidence/painted-surfaces/acceptance.json)

## Restore substantial local tracks on existing paint

The earlier local-relief rule reduced delivery because it removed a transfer advantage that came from the absolute surface height. The new trial gives an existing film its own receiving response. It reads local height variation at 0.10 mm offsets and uses the old coating thickness to increase acceptance at the contacting tip. The increment saturates with thickness and excludes the current deposit. The two tested increments are 0.08 and 0.16 times old film thickness divided by its thickness plus 20 µm. These are simulation settings. Pickup and fluid bridges keep their previous rules.

| Prepared 3 mm flat | Current | Local relief alone | Smaller film response | Larger film response |
| --- | ---: | ---: | ---: | ---: |
| First deposit over an 80 µm conforming set coat | 346.52 | 329.57 | 339.51 | 344.41 |
| Median late run ≥5 µm on that coat, brush widths | 2.20 | 1.73 | 1.70 | 1.73 |
| Three pulls from one wipe over Counterweight, gross deposit | 317.39 | 290.59 | 307.00 | 314.56 |
| Counterweight tagged deposit ≥5 µm, pixels | 13,013 | 11,378 | 12,455 | 12,840 |

On the accumulated paint, the larger film response restored 89% of the difference in gross delivery. Its lift released 19.91 units against 19.71 in the current brush. Pressure displacement was 262.73 versus 263.02 units. The smaller response left more broken color along the body. Both alternatives still show long parallel tracks. In real oil, two photographed late passages retain 44% and 32% strong color with median runs of 0.35 and 0.20 widths. Those runs describe image color. The benchmark table describes simulated thickness. [Native coated swatches](evidence/film-grain/prepared.png) · [Smooth support](evidence/film-grain/smooth.png) · [Material measurements](evidence/film-grain/comparison.json) · [Photographed color runs](evidence/contact-delivery/track-runs.json)

With the larger film response, the median thick run on the conforming coat went from 2.23 to 1.73 widths at half the movement step, and from 2.75 to 2.18 at 25 µm. The sampled wet crossing and two receiver prints stayed close to the current brush at both pitches. Differences in tagged volume on the two prints stayed below 0.006 units. First loaded deposits on prepared ground changed by less than 0.5%. The largest measured drop among the loaded follow-on prints was 2.4%. [Loaded checks, tagged wet carry and finer sampling](evidence/film-grain/controls.json)

Four alternating timing pairs measured a 1.5% median cost on the set coupon and 0.7% on the broad crossing. Each timing isolates one stroke. The final paired runs with fast pressure kept the same track and carry results. After the 465-action fast-pressure prefix, the larger response delivered 314.56 units over three pulls, against 317.39 with the previous transfer rule and 290.59 with local relief alone. The saved rule matched the trial's decoded pixels and measured fields across twelve bare, wet and set controls. The same profile reopened and forked through a wet crossing and two clean prints with an identical frame. [Stroke timings](evidence/film-grain/cost.json) · [Combined controls](evidence/film-grain/fast-controls.json) · [Combined replay](evidence/film-grain/fast-underpaint.json) · [Production checks](evidence/film-grain/production.json) · [Journal proof](evidence/film-grain/journal.json)

New oil journals save the larger response as `canvas.ground_map.tip_transfer: "local_relief"`. In the 580 × 600 Counterweight window, a separate run used both saved settings from blank through all 487 actions. It took 104.24 seconds of action time and peaked at 268.3 MiB. Compared with fast pressure and the prior tip rule, the final image changed at 1,395 of 348,000 pixels, with a mean absolute difference of 0.00266 RGB codes per channel. The highest channel difference was 30 and 59 pixels changed by more than five codes. The pressure ridges and track boundaries remained visually consistent at native size. The strict suite reproduced all three historical marks pixel for pixel. Adhesion and wet film thickness for this brush still need measured calibration. [Complete replay receipt](evidence/film-grain/continuous.json) · [Complete comparison window](evidence/film-grain/continuous.png) · [Strict replay suite](evidence/film-grain/regression.json)

![Three pulls from one charge over Counterweight. Current oil, local relief alone and two receiving responses.](evidence/film-grain/underpaint.png)

Run `python3 bench/coated_acceptance.py` for the wet and set exchange controls. Run `python3 bench/film_grain.py` for the modeled coats, add `--controls` for loaded and sampling checks, or pass `--archive "/path/to/Counterweight - Stroke Record.zip"` to reuse the accumulated painting. Add `--fast-pressure` for the combined profile.
