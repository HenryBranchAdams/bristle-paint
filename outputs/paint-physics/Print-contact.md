# How a recovered coat reaches the next print

The first clean print loses recovered paint when a little fresh paint is added at the tips, then gains it when the tips are fully charged. Replacing every hair’s path and direct tip footprint with those from the zero-top-up run preserved almost the entire effect. The route carrying the old paint changes within a similar footprint.

![First clean prints and native details under three tip loads. The middle column maps first-stroke paint thickness on the same scale in all three rows.](evidence/print-contact/First-print.png)

The same 3 mm flat first makes a two-color mark, is wiped, and returns 0.2 mm to one side of the wet stroke. On the prepared proxy it leaves that return carrying 0.403 modeled mg. The comparison starts there. Add 0, 0.10 or 1.00 mg at the tips and make two clean prints with the saved paths. Only material recovered from the original stroke counts toward the masses below. The thickness map is white at zero and black at 10 µm and above. A faint smear can consist entirely of recovered paint while containing very little of it.

## Which part of the brush prints

| Fresh tip charge | First print | Through the direct tip footprint | From the sliding bristle flank | Second print | Span of contacting hair centers |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 mg | 0.0624 mg | 0.0020 mg | 0.0556 mg | 0.0263 mg | 2.690 mm |
| 0.10 mg | 0.0394 mg | 0.0074 mg | 0.0296 mg | 0.0166 mg | 2.692 mm |
| 1.00 mg | 0.1383 mg | 0.1166 mg | 0.0148 mg | 0.0446 mg | 2.666 mm |

Span is the mean transverse distance between the outermost mechanically contacting hair centers at sampled times in the middle of the first print. The film can reach past those centers. The remaining deposited material comes from the peeling film, deposits between hairs and the last wetted footprint. The direct tip route draws from tip and exterior stores. Its name describes **where deposition happens**. At the 1 mg dose, 0.11639 of the 0.11660 mg printed through this footprint came directly from the exterior coat. Very little recovered pigment passed through the internal tip reservoir. On the smooth control, the three first prints delivered 0.0616, 0.0373 and 0.1409 mg.

The geometry control records each hair’s target, normal contact, clearance and state on the zero-top-up print. It can also replay the along-track and across-track radii of each direct tip visit. Every replayed visit must match the recorded sample time, hair and tip position. Replaying the zero-top-up print onto itself reproduced its rendered pixels. At 0.10 and 1.00 mg of fresh tip paint, fixing the paths and tip radii gave 0.0396 and 0.1384 mg of recovered paint on the first print. Each second print runs with ordinary mechanics and inherits the brush left by the first.

Holding the bristle flank contact factor fixed as well restored part of the light-dose transfer (0.0436 mg) and reduced the high-dose transfer (0.1078 mg). That factor influences both the flank footprint and how a bristle divides its finite supply across the flank and tip. The dose response survived all three geometry controls.

## Storage between hairs

When adjacent hairs group together, the model can move paint from the exterior into a sheltered store and release it later. Stopping that exchange on print one raised the intermediate-dose result from 0.0394 to 0.1147 mg. Its next print fell from 0.0166 to 0.0080 mg. Stopping only lateral equalization of exterior coats between neighboring hairs gave 0.0446 mg on the first print. Suppressing both exchanges still produced a dip at the small dose. These interventions establish how much the routes matter in this simulation. A photograph of the print cannot tell us which store supplied it.

Protière, Duprat and Stone observed drops and long liquid columns on pairs of parallel fibers with perfectly wetting silicone or mineral oils. At equilibrium, their column solution ends at a half-gap to radius ratio of √2. A drop can still connect the fibers beyond the column limit. This gives a geometry check on one possible form of sheltered storage. The study does not measure pigment release from a sliding, oil-loaded flat. [Original experiments, Figures 2–4](https://www.off-ladhyx.polytechnique.fr/people/duprat/Publications_files/parallelfibers.pdf)

In a bench-only trial, record the projected center distance between each mechanically grouped hair and its immediate neighbors. Subtract the sum of radii and normalize by that sum. For two equal parallel fibers this gives the paper’s half-gap to radius ratio. Use the closest resolved neighbor at the previous sample. If a previous contact is unavailable, keep the original behavior. Try allowing a sheltered column only within the published limit. At the 0.10 mg dose, 0.174 mg of gross entry to the store occurred at overlapping projected tip disks, 0.006 mg at a resolved positive gap below the limit, and 0.023 mg where the test lacked a resolved neighbor. No measurable entry occurred beyond the limit. The spacing restriction reproduced the original print. Coincident tip projections do not determine the three-dimensional separation of the shafts.

## How sampling changes the answer

An isolated pair exposes an error that conservation alone misses. At constant spacing and constant protected capacity, the model relaxes toward a fixed sheltered amount as the pair advances. The original update uses a fraction proportional to the length of each discrete movement. One movement of unit length put 0.18719 native volume units into the two pockets. Dividing the same distance into four movements put 0.17559 there. The painted and held totals still balanced.

A bench alternative integrates the same rate over distance. For a positive distance increment ∆s and rate k it transfers the fraction 1 − exp(−k∆s) of the remaining difference to equilibrium. The test covers coincident and separate tips, a newly opened pair, and an exterior with insufficient room for all the released paint. The closing pair then retained 0.17214 units at one, two and four movements, matching the analytic result. The model rates remain empirical. On the prepared print, quartering the maximum movement and tip-hop distances with the ordinary update changed the high-dose first print from 0.1383 to 0.1427 mg. With continuous pocket exchange the corresponding first print still changed from 0.1397 to 0.1431 mg. At zero top-up, the whole-print drift increased slightly. The component result is numerically better under fixed conditions. It leaves substantial whole-stroke sampling dependence, so the recommended brush keeps its present exchange rule.

**Physical comparison to resolve next.** On a transparent rigid coupon, register the side and underside of a flat carrying a known exterior coat. Compare a wiped return with a lightly and heavily tip-loaded return through the same dyed trail. Weigh both clean prints and the final wipe. Record the contact width, oil along the bristle flanks and time at which individual tracks appear. Pair that test with an identified primed-canvas coupon at the same measured charge and force. Separating the visible footprint from the amount and origin of transferred paint would test the simulated change of route.

## Reproduce

From the repository root, run the bench with NumPy, Pillow and a C++17 compiler. The export uses the ordinary oil kernel and embeds the same prepared support and 0.10 mg top-up. The headless command reports material from the original first stroke all the way through the second print.

```sh
python3 bench/print_contact.py
python3 bench/print_contact.py --export print-contact.json
python3 paint.py carry print-contact.json --after 3 --at 8 --routes
```

A journal accepts `{"op":"carry","after":3,"at":8,"routes":true}`. On each stroke, `routes` reports gross source paint exchanged across the whole canvas. `pickup` goes onto the brush. The other five routes deposit paint. An optional receiver rectangle measures how much marked paint is currently inside that rectangle. [Per-route measurements, geometry controls and sampling trials](evidence/print-contact/comparison.json) · [Journal, archived-image and public route verification](evidence/print-contact/verification.json)
