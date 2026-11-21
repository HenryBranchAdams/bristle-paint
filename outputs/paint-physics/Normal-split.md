# What the brush keeps when it lifts straight up

A flat can exchange paint after the handle stops sliding. The experimental contact split reproduced this behavior on both the smooth control and the prepared-cotton proxy. On the prepared panel, a wet blue undercoat supplied pigment to the brush and its next two clean prints. An equally thick set blue undercoat supplied zero blue. The trial also took some freshly deposited red back off the set blue. Counting total pickup alone would have missed that distinction.

The new route remains **experimental**. On a light pull, changing only how finely the engine sampled the withdrawal reversed whether the split added paint to the prepared panel or took paint away. The artist starter continues to use its existing release model.

## The same flat on two working surfaces

![Matched native crops of red paint on wet and set blue, paired with signed surface-height change at each site](evidence/normal-split/Undercoat.png)

The flat pressed and held in one place on an initially uniform 8 µm blue layer, then released vertically. The upper two rows show wet blue, the lower two show set blue at the same initial height. Each pair shows rendered color and final minus initial surface height in the same 64 × 76 native pixels. The neutral height color includes any area where paint was exchanged at equal volume. The crop starts fully covered in blue while only some sites acquire red. At this scale the wet-versus-set change is easier to see than the switch between supports. On prepared ground at 86% charge, red reaches 75% of sites over wet blue and 59% over set blue. A signed height change alone cannot identify either pigment or opacity.

| 160 ms release, prepared support | Blue on brush at lift | Blue on first clean print | Blue on second clean print | Sites with new red, out of 4,864 | RMS change in surface height |
| --- | ---: | ---: | ---: | ---: | ---: |
| 20% charge, wet blue, starter | 4.5493 | 1.0710 | 0.5864 | 3,629 | 1.98 µm |
| 20% charge, wet blue, trial | 4.5629 | 1.0703 | 0.5900 | 3,630 | 2.01 µm |
| 86% charge, wet blue, trial | 5.3320 | 2.2860 | 1.0788 | 3,641 | 2.31 µm |
| 20% charge, set blue, trial | 0 | 0 | 0 | 2,739 | 1.31 µm |
| 86% charge, set blue, trial | 0 | 0 | 0 | 2,891 | 4.20 µm |

Blue quantities are native volume units. Red sites contain more than 0.00001 native depth of untagged paint. On the smooth wet panel the experimental light brush carried 4.5937 blue units and printed 1.0121 and 0.5928. Both clean receiving landings used the starter transfer law, so their differences come from the brush state established by the first stroke. The press comparisons hold initial topography fixed with resting flow disabled. Each setup also has 40 and 640 ms releases at 20% charge. Height, indentation and the modeled primer remain effective settings. These runs measure the simulated material and appearance. [All 40 undercoat sequences, local color and thickness readouts and measured ledgers](evidence/normal-split/undercoat.json) · [Prepared-ground provenance](Prepared-canvas.md#provenance-and-scale)

## Does the result depend on the approach or the withdrawal?

After a 20%-charge pull the handle stopped at 395 ms and pressure eased for another 155 ms. Snapshots of the canvas paint amounts and per-hair state at 395 ms matched across the four withdrawal replays within each approach group. The table shows only the additional transfer through the experimental split during that stroke. Existing exchange routes still operate.

| Samples relative to the starter during approach | During withdrawal | Added to prepared panel | Returned to brush | Net to panel |
| ---: | ---: | ---: | ---: | ---: |
| 1× | 1× | 0.04656 | 0.09592 | −0.04936 |
| 1× | 2× | 0.05390 | 0.07004 | −0.01614 |
| 1× | 4× | 0.05355 | 0.05369 | −0.00015 |
| 1× | 8× | 0.04695 | 0.03572 | +0.01123 |
| 4× | 1× | 0.05083 | 0.04121 | +0.00963 |
| 4× | 8× | 0.04951 | 0.02193 | +0.02758 |

A finer approach already changes the surface encountered at lift. Even with that surface and starting inventory fixed, the choice of the last sampled contact matters. Refining the entire light press on wet prepared blue also changed starter pickup from 4.55 to 4.98 units, a larger difference than adding the split at either sampling level. A matched image from one replay cannot select the right release law. [Eight matched withdrawal forks](evidence/normal-split/sampling.json) · [Stopped and sliding pulls, native render and next two prints](evidence/normal-split/pulls.json) · [Whole marks on prepared ground](evidence/normal-split/Departures.png)

## How the trial splits a wet contact

At loss of contact, the trial estimates the exterior paint on one hair’s end face from the face’s fraction of the coated cylindrical area. The last pressed footprint supplies a geometric estimate of the workable surface paint within reach. Each site retains an assumed fraction of the combined accessible film. A local surplus moves between canvas and brush skin. All departing hairs share the available surface stock and each hair has finite receiving capacity. The model transports the actual source pigment. It treats a set film above a wet coat as a barrier. At equal local inventories the net-flux rule can leave both pigments in place, even though a real bridge could exchange some of each.

One- and two-tip controls test accessible volume on a flat wet bed. For a circular tip of unit radius, a 0.2-deep film and half retained on the panel, one hair collects π/20 native units. Two separated hairs collect π/10. Two coincident hairs share the bed and collect 3π/40 in the continuum limit. The finest grid agrees with all three within 0.0005 units. Reversing tip order, limiting skin capacity, and shielding wet paint with a set cover are separate checks. Four starter pulls reproduced their archived rendered bytes and clean-print quantities. The largest absolute paint or pigment residual across the 40 prescribed undercoats and 16 three-stroke pulls was 0.00034 native units. [Patch controls at five grid pitches and two phases](evidence/normal-split/contacts.json)

## What real separating contacts constrain

He and colleagues measured liquid left on two rod ends after separation. In their speed sweep, the smaller residue approached half the total at higher speeds. On 11 rows excluded from fitting, a two-parameter response to inverse speed had mean absolute fraction error 0.016, against 0.058 for a fitted constant and 0.139 for an equal split. The fit used every experiment ID except multiples of three. The rows are from one previously inspected archive.

In the separate 46-row volume sweep, a simple cap of 0.276 µL on the smaller residue, limited to half the total, fit 14 odd-ID observations from the first viscosity group. With that cap fixed, mean absolute fraction errors were 0.016 on the other 13 observations in that group, 0.010 on the second group and 0.012 on the third. The two comparisons use the smaller side because the donor/receiver assignment differs between the tables. The fraction and cap describe this rod apparatus. A bristle touching pigment and primer needs its own measurements. [He et al.](https://doi.org/10.1103/43cy-32wf) · [Authors’ source archive](https://zenodo.org/records/17540934) · [Analysis and per-experiment volumes](evidence/normal-split/rod-residue.json)

**Next experiment.** Resolve the wetted area as it recedes through a prescribed normal lift. First use a single coated tip over a known smooth film with a prescribed continuous gap trajectory. Check convergence of wetted area, paint on each side and the next print as sampling changes. Then use the prepared relief and an equal-height wet or set undercoat. For the physical comparison, record the gap and last contact patch and weigh the residual on both sides at several withdrawal speeds and initial film thicknesses. This can separate a timing error from an incorrect assumption about who retains the paint.

Reproduce with the repository’s benchmark Python environment and the authors’ v1 figure archive.

```sh
python3 bench/normal_split.py
python3 bench/split_residue.py /path/to/data_figures.zip
python3 paint.py regress --strict-reference
```
