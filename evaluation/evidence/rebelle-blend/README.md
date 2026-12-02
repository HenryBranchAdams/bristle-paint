# Barrel-oriented wet Blend

In two independent northbound captures, a factory Rebelle Flat at 0° barrel angle moved the far receiving pigment 1.62 px to the right of the stroke center. At 180° it moved 2.61 px to the left. The 90° and 270° results stayed within 0.34 px of center and moved pigment over a broader area. Reversing the stroke at 0° kept the positive lateral direction. These results favor a contact oriented with the barrel and a sideways component along its transverse projection.

The experimental `brush_blend` version 3 uses the corresponding rotated contact, a lateral contribution equal to 6% of forward reach projected across travel, and a 9.97 µm traction depth on the calibrated ground. The traction depth constrains how much paint a pass can mobilize from a thick deposit. The earlier travel-relative steering and a simpler barrel-oriented steering rule were evaluated separately. The chosen contact and traction were frozen before opening the four angle-and-pressure combinations below.

![The same receiving crop on a held-out Blend crossing](comparison.png)

| Held-out condition | Released v2 | Barrel-oriented v3 | Change |
| --- | ---: | ---: | ---: |
| North, 40° barrel, 60% pressure | 57.13 | 79.98 | +22.86 |
| South, 144° barrel, 58% pressure | 59.64 | 72.80 | +13.16 |
| North, 242° barrel, 52% pressure | 46.52 | 57.32 | +10.79 |
| South, 58° barrel, 67% pressure | 45.61 | 69.81 | +24.20 |

Both native captures gave the same score on each condition. The mean improvement was 17.75 points and the sum of absolute donor-loss errors fell 23.22%. The frozen improvement criterion required a gain of at least four points on average, no loss over 0.30 points on any condition and at least 10% less donor-loss error. None of these crossings cleared every absolute 40/40/20 component gate. The wider receiving mark retains conspicuous bands across its length. Material amount and donor tracer are simulated fields. The vendor comparison uses projected pigment from 8-bit unlit exports and encoded bump.

## Reproduce

```sh
python3 evaluation/rebelle_blend.py work/rebelle-blend-candidate
python3 evaluation/rebelle_blend.py work/rebelle-blend-released \
  --engine-root /path/to/release --released-only
```

Use NumPy, Pillow and the native build prerequisites. The eight native exports came from Rebelle 8 Pro Trial 8.4.1, build 8004001.2, at 320 × 260 and 254 dpi. Each used a new white canvas, the same 40 px factory Flat, the same source stroke and about seven seconds before the recipient stroke. The archive supplies each reference at its before and after stages, including unlit, finish and encoded bump. The receiver score compares newly visible paint above the 12% cutoff and the signed RGB change within the registered strip. Texture samples transverse differences on the reference mask. Donor-loss error sums the absolute amount of projected pigment removed from the full canvas. The runner cold-replays both stages from a saved journal and retains the model fields, exact hashes and both repeat-relative scores in `comparison.json`.
