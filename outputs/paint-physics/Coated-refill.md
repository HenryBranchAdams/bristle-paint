# Refill when the exterior coat runs low

The tip preference can give a wiped brush more body on later pulls. Applied throughout a wet crossing and two clean prints, it also reduces the amount of blue reaching the second print. The bench now reduces the extra tip preference on bristles that carry more exterior paint. It uses the combined paint on the skin and between bristles, so redistribution between those stores while the brush rests leaves the preference unchanged. The limits of 12% and 24% of the existing skin capacity are empirical. The travel, charge, wipe, paint and pressure solver are shared by every arm. [Original refill and paint stores](Tip-refill.md)

## Successive pulls and wet carry

| Prepared proxy at 50 µm | Oil-fast | Unconditional refill | 12% coat limit | 24% coat limit |
| --- | ---: | ---: | ---: | ---: |
| First loaded pull, deposited paint | 362.69 | 391.22 | 363.00 | 367.40 |
| Second medium edge-wiped pull, deposited paint | 97.48 | 120.85 | 111.65 | 119.11 |
| Third medium edge-wiped pull, deposited paint | 69.58 | 90.68 | 93.06 | 92.30 |
| Strong blue in the third wiped pull's body | 7.3% | 15.4% | 16.2% | 16.1% |
| Blue picked up during the wet crossing | 72.88 | 73.33 | 72.88 | 72.91 |
| Blue on the first clean print | 20.51 | 20.94 | 20.51 | 20.56 |
| Blue on the second clean print | 7.37 | 6.87 | 7.39 | 7.28 |

Deposits and blue are measured in native volume units. With the 12% limit, the third edge-wiped pull delivered 32–34% more paint on both modeled supports at half the movement step and on the 25 µm grid. Pressure displacement on the controlled wet crossing differed by less than 0.000003 units at all three samplings. Pickup and the blue on both receivers were within 0.4% of oil-fast. Very light even wipes stayed faint. [All charge and sampling pairs](evidence/coated-refill/coupons.json) · [Tagged wet crossing and both prints](evidence/coated-refill/crossing.json)

The thicker late pulls still leave long tracks. On the 50 µm prepared coupon the visible correlation across body sections 1 mm apart increased from 0.808 to 0.837 at the 12% limit. Both limits returned zero strong breaks followed by a return in that medium wipe at every tested sampling. The lower limit improves supply under this wipe and keeps the tested wet carry close. Oil-fast remains the recommended setup. The limits stay in the bench.

![One edge-wiped charge yields three pulls. Oil-fast is the first column, followed by unconditional refill and the two coat limits.](evidence/coated-refill/Prepared-pulls.png)

## Two painted passages

On the recorded *Thaw at Dusk II* shoreline, the wider limit increased the third deposit by about 10%. The narrower limit changed it by less than 1%. Both left the long lines visible at the original size and at half the movement step. In *The Last Light on the Sound*, both limits gave exactly the oil-fast crop pixels on the crossing and the two later reflections. Unconditional refill increased the last deposit by about 6% there. Each comparison branched after the same underpainting and from the same brush inventory. These are painted development passages. [Thaw II receipt](evidence/coated-refill/thaw-ii.json) · [Last Light receipt](evidence/coated-refill/last-light.json) · [Last Light source study](<evidence/coated-refill/The Last Light on the Sound.study.json.gz>)

![Native Thaw II shoreline detail after the crossing and two later pulls.](evidence/coated-refill/Thaw-II.png)

## The order of neighboring transfers

Reversing the traversal of the bristles after the pose and solids were built left the wiped tracks almost equally persistent. On the controlled crossing, the amount of blue picked up and transferred to either clean receiver changed by less than 0.7% across samplings. Overlap order can still affect local color. On the second receiver at 50 µm, 1.13% of the comparison crop changed by five or more RGB codes in any channel, with a maximum change of 102. Halving the movement step reduced those values to 0.025% and six codes. This checks the role of ordering in the existing contact solver on these gestures. [Dry traversal pairs](evidence/coated-refill/order-coupons.json) · [Wet traversal pairs](evidence/coated-refill/order-crossing.json)

The next physical comparison should locate the loss and return of individual firm contacts beside the fresh trace. The frozen trial now scores visible contact in small registered windows inside the brush footprint. Two observations can agree on the outline and disagree about whether a bristle reaches the middle. A manufactured disagreement leaves the outline score identical and changes the local comparison. The target still needs synchronized contact and wet height from actual primed and smooth coupons. [Timed contact capture](Registered-capture.md#compare-timed-contact-and-force) · [Manufactured controls](evidence/coated-refill/contact-probes.json)

## Reproduce the trials

Use NumPy, Pillow and the native compiler from the repository root. The instrumented library is separate from the painting engine. The source hash in `last-light.json` is of the study before gzip compression.

```sh
PYTHONPATH=engine:bench python3 bench/coated_refill.py clean --output work/coat-coupons
PYTHONPATH=engine:bench python3 bench/coated_refill.py wet --output work/coat-crossing
PYTHONPATH=engine:bench python3 bench/coated_refill.py clean --reverse-order --output work/order-coupons
PYTHONPATH=engine:bench python3 bench/coated_refill.py wet --reverse-order --output work/order-crossing
PYTHONPATH=engine:bench python3 bench/coated_refill.py painting --output work/coat-thaw
PYTHONPATH=engine:bench python3 bench/coated_refill.py painting --output work/coat-sound \
  --sound 'outputs/paint-physics/evidence/coated-refill/The Last Light on the Sound.study.json.gz'
python3 outputs/paint-physics/bench/successive_pull_checks.py
```
