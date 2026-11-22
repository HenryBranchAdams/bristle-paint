# What the wiped brush leaves through the body and lift

The evenly wiped flat deposited 9.17, 6.30 and 5.31 native volume units in three light pulls on prepared ground. It still held about 390 units in its belly after each pull. Halfway through the first body, 16 bristles touched the ground. Those bristles held 35.81 units in their tips and 22.65 on their exterior. About 1.5% of the first deposit landed after the pressure began to fall. The body fades while the touching bristles still carry paint.

## Separate a fading body from a heavy ending

Replay the existing even and opposite-edge wipes at equal remaining volume. Continue into a third fresh lane using the same load. Compare light and firmer pressure and include the un-wiped loaded brush. Match the gesture, 50 µm material pitch, ground and optics within each comparison. Group transfer events by the pressure knots. Measure the final wet height separately because deposited paint can move after it lands. The region scores span the full width of the lane so that sideways placement alone cannot move an edge wipe out of the comparison. [Prepared ground and native details](evidence/wipe-delivery/Prepared.png) · [Smooth control](evidence/wipe-delivery/Smooth.png)

| Even wipe on prepared ground | Gross paint deposited, pulls 1–3 | Share deposited during lift, pulls 1–3 | Body / ending 95th-percentile height, pull 3 |
| --- | --- | --- | --- |
| Light, 0.20 pressure | 9.17 / 6.30 / 5.31 | 1.47% / 1.67% / 1.63% | 0.94 / 0.30 µm |
| Firmer, 0.58 pressure | 45.50 / 22.66 / 16.18 | 5.13% / 8.65% / 10.61% | 1.55 / 1.87 µm |

Time of release and landing position are different measurements. The ending's height falls on successive pulls at both pressures. With the firmer wipe, the body loses height faster, and the end becomes thicker relative to the body. The light straight pull gives little evidence of paint being held specifically for lift. The longer unloading gesture that forms a rounded film provides a distinct test for release. [All phase volumes and contacting-bristle stocks](evidence/wipe-delivery/measurements.json) · [Rounded ending and two clean prints](Lift-width.md)

## Can sheltered paint feed the body?

In a temporary test kernel, a contacting bristle could draw paint already held between hairs into its exterior coat as it travelled. The rate was four per brush width scaled by contact and reduced during peel. The coat draw stopped at 12% of the bristle's exterior capacity. Both settings are experimental. The variant conserved the paint and moved its existing pigment with it. The same kernel at zero added flow reproduced the shipping brush.

![Second pulls on prepared ground. The recommended brush is at left and the added pocket flow is at right.](evidence/wipe-delivery/Prepared-pocket-flow.png)

| Prepared ground | Original deposits, pulls 1–3 | With added pocket flow, pulls 1–3 |
| --- | --- | --- |
| Even wipe at 0.20 | 9.17 / 6.30 / 5.31 | 10.81 / 7.27 / 5.83 |
| Left-edge wipe at 0.58 | 74.76 / 37.06 / 22.31 | 91.57 / 30.99 / 17.68 |
| Loaded at 0.58 | 364.76 / 229.28 / 176.87 | 398.29 / 215.71 / 157.69 |

The light pulls stayed pale. At firmer pressure, the edge wipe made thicker tracks on the first pull but used up its useful supply faster. In the loaded series, strong blue covered 85.4% of the first body's central window, up from 77.3%. On its second pull that coverage fell to 47.7% from 55.6%. The smooth control showed the same tradeoff.

On the longer lift, adding pocket flow lowered the film released by the moving brush from 23.85 to 22.56 units and the paint left by pinned contacts from 3.81 to 3.44. The rounded end persisted. The next two clean prints received 15.64 and 14.23 units instead of 16.93 and 15.53. Keep the current brush. The next delivery test should examine which contacted sites accept a substantial deposit as the stroke progresses, using the same incoming stock and a matched gross release. [Rounded lifts at whole-stroke and native detail](evidence/wipe-delivery/Rounded-lift.png) · [Trial measurements](evidence/wipe-delivery/pocket-flow.json)

The ordinary replays and observed replays matched in pixels and final statistics. For the straight pulls, the largest paint or tagged-pigment ledger error was 0.000121 native volume unit. These are simulation comparisons. They identify where a virtual charge goes and establish no measured partition of paint on a real bristle.

```sh
python3 bench/wipe_delivery.py
python3 bench/wipe_delivery.py --pocket-flow
```

## Let the lightly supplied tip print on local rises

The scumble option concentrates a lightly supplied tip's direct deposit on the higher parts of the firm receiving surface under its footprint. It averages along the tip's travel before weighting the sites, then normalizes the request before the usual inventory and uptake limits. This reduces the tendency to print a dot on every tall crossing of the weave. The 4 µm weighting length is an empirical setting. It applies to the direct tip, with less influence as the brush lifts or the tip fills.

On the 50 µm prepared proxy, three pulls after the same edge wipe delivered 72.72, 37.10 and 22.43 native units with oil-fast. Scumble relief delivered 73.13, 36.93 and 22.39. Strong blue in the third body window rose from 0.04% to 0.51%. The increase survived halving the movement step and changing material pitch to 25 µm. Smooth-ground marks had little visible response. Loaded first-pull coverage held. By the third loaded pull, strong blue occupied 30.1% of the prepared body window, down from 32.6%, despite similar gross delivery. The tagged wet crossing and two clean receiver prints stayed close at all three samplings.

![Oil-fast and scumble relief on the same two later pulls of Thaw at Dusk II](evidence/scumble-relief/Thaw-II-scumble.png)

The frozen shoreline comparison used the same painted prefix and wet crossing. The two subsequent pulls show finer broken color on the underside of the ochre band. A blind reviewer working from the earlier matched images preferred that edge at native detail and could barely distinguish the silhouettes at whole-mark size. Some regular dots remain. Pressure redistribution fell about 5% on these two scumbled pulls. The two deeper crossing controls tracked forward and side ridges through material and movement refinement. Neither shoreline arm generated strong, reopening gaps in the loaded body. [Selected measurements](evidence/scumble-relief/measurements.json)

Keep `--oil-fast` as the ordinary setup. For a deliberate scumble study, set `canvas.ground_map.tip_transfer` to `scumble_relief` in its starting JSON. The journal records the setting. Older reports that patched the tip allocation directly can be rerun at [e0a9c84](https://github.com/HenryBranchAdams/bristle-paint/tree/e0a9c84374e4be7114e61e0687f1ff32ec269f42/bench).

```sh
python3 bench/scumble_delivery.py clean /path/to/clean-scumble-checks
python3 bench/scumble_delivery.py wet /path/to/wet-scumble-checks
python3 bench/scumble_delivery.py thaw-ii /path/to/painted-scumble-checks
```
