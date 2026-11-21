# Aging a two-color film and starting with one oil flat

## An unmoved stack

Two native depth units of tagged blue lay beneath three of red on white, with a 60-second open time. The surface aged for 300 seconds with no pickup, displacement or leveling. In the preceding kernel, each call to `settle_workable` painted the newly fixed fraction of blue and then red onto a single backing. The next call put more blue above the previous red. How often the code ran changed the visible pigment order.

| Kernel and schedule | Center RGB8 | Exported entries | Total paint | Blue donor | Remaining workable |
| --- | --- | ---: | ---: | ---: | ---: |
| Previous, one update | (208, 0, 2) | 4 | 5.00000024 | 2.00000000 | 0.03368973 |
| Previous, sixty updates | (35, 0, 15) | 122 | 4.99999690 | 1.99999988 | 0.03368973 |
| Ordered, one update | (230, 0, 0) | 4 | 5.00000024 | 2.00000000 | 0.03368973 |
| Ordered, sixty updates | (230, 0, 0) | 4 | 5.00000024 | 2.00000000 | 0.03368973 |

The four entries now read from the ground upward as fixed blue, workable blue, fixed red, workable red. The expected mobile amount is 5 × exp(−300/60). The two schedules also agree with the initial RGB of this undisturbed stack. This verifies numerical independence from aging frequency. Real oils may change their optical properties as they cure.

The corrected path holds each newly immobilized portion at its depth. Within a stratum, repeated aging of the same color accumulates thickness before evaluating its coating. Earlier fixed colors can be composited into a transmission and an additive color term. The layer observer separately records fixed donor quantities in deposition order. When a brush or flow actually mixes older workable coats, the existing model still represents that mixture in a bounded number of mobile strata.

The regression covers both pigment orders, both neighboring pairs of mobile strata, complete setting and later removal of the workable red. Two public strokes aged in one wait and sixty waits produced the same pixels, layer kinds and per-cell material fields. The two layer-quantity arrays agreed within 10⁻¹⁵ native depth units. A separate two-cover export matched its unobserved rendering and its paint fields on 5,625 cells. [Kernel and public replay results](evidence/ordered-aging/regression.json) · [Focused regression source](../../tests/wet_rework.cpp)

## Starting oil configuration

The [oil flat](../../studies/oil-flat.json) bundles a seeded 3 mm brush, tip and exterior loading, wet contact, pickup of reachable lower layers, pressure-driven displacement and yield-limited leveling. It samples a 30 × 15 mm coupon at 50 µm. Version two keeps aging pigment in deposition order. A version-one study or journal retains the original aging interpretation. To compare versions, keep the rest of the study fixed and change its format. The starter uses one flat through a blue pull, a wipe, a red load, a wet crossing, two clean landings and a longer pull.

The relief adapts Matusiak and Kosiuk’s 15 mm unabraded cotton patch from Figure 5a. The reconstructed heights are sampled at 50 µm and mirrored once horizontally in the starter. The paint-depth scale of 40 µm per unit and the 500 µm full normal approach are engineering settings. This textile measurement does not identify the primer, absorbency or relief of the artist’s oil support. [Original figures](https://www.mdpi.com/1996-1944/18/15/3636) · [Reconstruction and transformations](../flat-oil-ground/README.md) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

![One flat crosses blue, then prints twice and makes a longer pull without reloading](evidence/ordered-aging/Oil-flat.png)

For the operating check, a pixel counted as visibly painted when any channel changed by more than 26 levels from that pixel on the blank ground. The entry measurement covers 918 pixels inside the loaded red band before it touches the donor. The print measurements cover fixed interior rectangles on the two clean landings. The tagged paint is reported in native volume units. [Load, speed, wipe and two-print comparisons](evidence/ordered-aging/operating-checks.json)

| Same crossing gesture | Gross paint deposited, native volume | Mean entry depth, native units | Visible entry area | Blue on first / second print, native volume |
| --- | ---: | ---: | ---: | ---: |
| Recommended load and speed | 476.0 | 0.629 | 99.7% | 10.44 / 4.52 |
| Quarter of the red load | 233.1 | 0.298 | 100.0% | 6.49 / 5.09 |
| Twice the crossing speed | 439.0 | 0.569 | 100.0% | 12.43 / 5.56 |
| Wipe after the crossing | 476.0 | 0.629 | 99.7% | 0 / 0 |

Gross deposit includes paint that was picked up again during the crossing. The print readouts are the integrated blue remaining inside the two rectangles at the end of the sequence. Quarter-loading approximately halved entry thickness while the low visible-coverage threshold was saturated in both cases. A brush can cover the ground with a thin film long before it produces a convincing loaded band. Earlier test layouts let a wiped tip pick up a trace of donor near the fringe of the crossing. Moving the receiving marks farther into clean ground gave the zero control above.

The longer pull shows conspicuously parallel pale lines. The regular geometry and bright thin areas are still visible at native resolution. The next material test is the transition from a loaded band to dry tracks on one uninterrupted load. Compare real and simulated within-stroke changes in strong coverage, track spacing and gap length, then vary deposited volume and optical response separately on the same ground. Use the inspected specimens for development and freeze any proposed settings on fresh strokes.

## Integration and cost

The A–F suite ran on version two with its documented physical test configurations. The wet crossing delivered 23.44 and 11.29 donor units to its two landings. A thin intervening coat gave 9.73 and 5.08. Wiping gave zero on both. The 150 mm depletion pull went from 385.47 native units in its first 15 mm to 34.74 in its last 15 mm. During the separate 60-second rest the integrated amount changed by under 0.000002 units. These results check material transport and accounting. The coupled mass, wet relief and pigment transfer of a specific oil brush on primed canvas still need joint physical validation. [Strokes and depletion](evidence/ordered-aging/gestures/1x/strokes.json) · [Set and absent donors](evidence/ordered-aging/gestures/1x/controls.json) · [Timed ridge fields](evidence/ordered-aging/gestures/1x/rest.json)

A separate process rendered each version of the starter and replayed version two from a journal fork. See the measured time, peak resident memory and image hashes in the [render and replay receipt](evidence/ordered-aging/replay.json). Benchmarks were run locally during other test activity. For the 600 × 300 starter, version two took 17.8 s and 101 MiB to render, versus 12.6 s and 68 MiB for version one. The ordered model allocates additional state on painted cells. Two version-one journals from the previous commit also forked with identical revision IDs and pixels. [Previous-journal comparison](evidence/ordered-aging/earlier-journals.json) Residual directional bend stays experimental while the oil flat’s actual tip path is unknown. [Lift investigation](Retained-bend.md)
