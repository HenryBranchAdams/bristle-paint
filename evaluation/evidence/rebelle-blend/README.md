# Barrel-oriented wet Blend

In two independent northbound captures, a factory Rebelle Flat at 0° barrel angle moved the far receiving pigment 1.62 px to the right of the stroke center. At 180° it moved 2.61 px to the left. The 90° and 270° results stayed within 0.34 px of center and moved pigment over a broader area. Reversing the stroke at 0° kept the positive lateral direction. These results favor a contact oriented with the barrel and a sideways component along its transverse projection.

The experimental `brush_blend` version 3 uses the corresponding rotated contact, a lateral contribution equal to 6% of forward reach projected across travel, and a 9.97 µm traction depth on the calibrated ground. The traction depth constrains how much paint a pass can mobilize from a thick deposit. The earlier travel-relative steering and a simpler barrel-oriented steering rule were evaluated separately. The chosen contact and traction were frozen before opening the four angle-and-pressure combinations below.

![The same receiving crop on a held-out Blend crossing before the dispersion experiment](comparison.png)

| Held-out condition | Released v2 | Barrel-oriented v3, single reach | Change |
| --- | ---: | ---: | ---: |
| North, 40° barrel, 60% pressure | 57.13 | 79.98 | +22.86 |
| South, 144° barrel, 58% pressure | 59.64 | 72.80 | +13.16 |
| North, 242° barrel, 52% pressure | 46.52 | 57.32 | +10.79 |
| South, 58° barrel, 67% pressure | 45.61 | 69.81 | +24.20 |

Both native captures gave the same score on each condition. The mean improvement was 17.75 points and the sum of absolute donor-loss errors fell 23.22%. The frozen improvement criterion required a gain of at least four points on average, no loss over 0.30 points on any condition and at least 10% less donor-loss error. None of these crossings cleared every absolute 40/40/20 component gate. The wider single-reach mark retained conspicuous bands across its length. Material amount and donor tracer are simulated fields. The vendor score uses projected pigment and finished RGB. The archives retain encoded bump for inspection.

## Reducing the bands

After measuring those four crossings, a 27-variant search selected a three-distance spread for each transferred parcel. Version 3 now sends 25%, 50% and 25% of a parcel to −22.5%, 0% and +22.5% of its forward reach around the original destination. The weights sum to one and preserve the mean away from the canvas boundary. The withdrawal and lateral contact keep the previous rule. On the original four crossings the combined v3 averages 70.56, up from 52.22 with released v2, and reduces aggregate donor-loss error by 25.19%.

The production change matched the field hashes from the [frozen forecast](dispersion/forecast.json) before scoring eight new acquisitions. The band measure is the RMS second difference of row-wise positive pigment gain, divided by the mean gain. It excludes two rows at each edge of the receiving strip. The experiment required at least 40% less band error on three of four cases, no case losing more than 0.30 overall points, a nonnegative mean score change and no more than 3% higher aggregate donor-loss error on either repeat.

| New condition | Single-reach v3 | Distributed v3 | Band error reduction |
| --- | ---: | ---: | ---: |
| North, 18° barrel, 46% pressure | 76.94 | 77.89 | 93.7% |
| South, 152° barrel, 68% pressure | 72.14 | 73.43 | 98.3% |
| North, 229° barrel, 63% pressure | 67.60 | 67.99 | 94.7% |
| South, 65° barrel, 55% pressure | 59.24 | 60.10 | 93.8% |

Both repeats passed every improvement criterion and gave the same scores. Aggregate donor-loss error fell another 1.85% on this set. The unlit strips show less crosswise banding. Differences in footprint, directional streaks and pigment density remain.

![Rebelle receiving strips compared with the two version 3 travel profiles](dispersion/comparison.png)

The [longitudinal streak study](strands/README.md) tests a conservative pickup variation in a separate overlay and records its behavior on both archived sets.

## Reproduce

```sh
python3 evaluation/rebelle_blend.py work/rebelle-blend-candidate
python3 evaluation/rebelle_blend.py work/rebelle-blend-released \
  --engine-root /path/to/release --released-only
python3 evaluation/rebelle_blend.py work/blend-dispersion --dispersion
python3 evaluation/rebelle_blend.py work/blend-single-reach --dispersion \
  --engine-root /path/to/96feeee
```

Use NumPy, Pillow and the native build prerequisites. Commit `96feeee5692099b6f2458d91206d9b9ed41cd54f` is the single-reach v3 control. The sixteen native exports came from Rebelle 8 Pro Trial 8.4.1, build 8004001.2, at 320 × 260 and 254 dpi. Each used a new white canvas, the same 40 px factory Flat, the same source stroke and about seven seconds before the recipient stroke. The archives supply each reference at its before and after stages, including unlit, finish and encoded bump. The receiver score compares newly visible paint above the 12% cutoff and the signed RGB change within the registered strip. Texture samples transverse differences on the reference mask. Donor-loss error sums the absolute amount of projected pigment removed from the full canvas. The runner cold-replays both stages from a saved journal and retains the model fields, exact hashes and both repeat-relative scores in `comparison.json`.
