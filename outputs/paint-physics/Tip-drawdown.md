# Can a depleted tip pause, refill and leave a broken track?

At every contact the current oil flat feeds the tip continuously as it loses paint. The bench asks whether stopping this outlet until its tip refills can interrupt a strong track while adjacent tips keep printing. It tracks each bristle's tip stock relative to the amount its interior would hold at rest. The empirical trial tapers the change out as the exterior coat or the interior charge fills. It changes only the internal tip allowance at the patch. The outside coat, pickup, lift and pressure-driven displacement keep their own rules. Those routes still respond to the paint left by earlier contact. [Existing feed and storage model](Tip-refill.md) · [Coat-limited refill](Coated-refill.md)

The first screen used 72% of resting tip stock as a closing point and 88% as a reopening point. Natural delivery hardly reached the lower value in the wiped pulls. The next comparison opened at 93% or 97% and closed at 84% or 90%. While closed, 10% of normal conductance remains available. Every trial arm allows up to 1.65 times the normal conductance while open. The stronger-delivery control uses the same gain with cutoffs at 1% and 2% of resting stock and records zero closures on the three edge-wiped pulls. These are numerical settings. They were set on the coupon before replaying the painted passage. [Bench source](../../bench/tip_drawdown.py)

## Three pulls on prepared and smooth ground

| Third pull from one edge-wiped charge, prepared proxy at 50 µm | Oil-fast | Stronger delivery | Close below 84% | Close below 90% |
| --- | ---: | ---: | ---: | ---: |
| Deposited volume, native units | 69.58 | 81.49 | 54.32 | 49.08 |
| Strong blue in the body window | 7.32% | 13.24% | 1.73% | 1.08% |
| Color correlation over one third of a brush width | 0.808 | 0.783 | 0.778 | 0.798 |
| Strong track breaks followed by a return beside a continuing track | 0 | 0 | 0 | 0 |

The 84% rule recorded six closures and eight reopenings on the third prepared pull, including outlets closed before touchdown. Its closed outlets covered 29% of travel weighted by the trial's activation. The two pause rules cut the third dose by 22–32% across the prepared and smooth supports and all three movement and material samplings. They also weakened the third loaded pull. Stronger delivery increased the third edge-wiped dose by 16–17% with a small decrease in color correlation. The very light wipe stayed pale. Half movement steps and the 25 µm material grid gave the same direction. [Coupon receipts and native transfer measurements](evidence/tip-drawdown/coupons.json)

![Three native pulls from an edge-wiped charge with the stock, stronger delivery and two pause rules](evidence/tip-drawdown/Prepared-pulls.png)

## Wet carry and an earlier painted passage

The ordinary loaded first pull on the prepared proxy deposited 362.69 units. All trial arms stayed within 0.01 units. Across the three samplings, blue pickup and both receiver doses stayed within 0.011% of stock on the controlled wet crossing. Gross pressure displacement on the crossing differed by less than 0.000002 units. These controls share the same starting stripe and brush inventory. [Crossing and two receiver receipts](evidence/tip-drawdown/crossing.json)

Three darker-water marks from *The Last Light on the Sound* use the charge already on the brush after two pulls. These are earlier strokes than the reflection evaluated in the refill study. An added tag follows the blue-gray load without changing its pigment. On the recorded passage the outlet rule stayed inactive and all four arms produced identical RGB at each movement sampling. A second comparison wiped 55% before making the same three marks on the same underpainting. At most 3.9% of travel activated the trial on those marks. The deposit increase from stronger delivery stayed below 0.45%, with zero strong resumptions. [Unedited sequence](evidence/tip-drawdown/passage.json) · [Same gestures with a wipe](evidence/tip-drawdown/wiped-passage.json) · [Archived study](<evidence/coated-refill/The Last Light on the Sound.study.json.gz>)

Oil-fast remains the painting setup. Stronger direct delivery helped the wiped coupon. The two pause rules produced thinner bands, and the gains from stronger delivery scarcely reached the painted passage. A physical comparison should identify where a substantial track stops while its tip still contacts the surface and has paint available. Registered relief just behind the tip can distinguish that case from a strip later filled by a neighbor or pressure. [Capture protocol](Registered-capture.md#locate-the-first-break-in-a-thick-track)

## Reproduce

Use NumPy, Pillow and the native compiler. The instrumented library compiles in a temporary directory.

```sh
PYTHONPATH=engine:bench python3 bench/tip_drawdown.py clean work/tip-drawdown-coupons --fine
PYTHONPATH=engine:bench python3 bench/tip_drawdown.py wet work/tip-drawdown-wet --fine
PYTHONPATH=engine:bench python3 bench/tip_drawdown.py painting work/tip-drawdown-passage
PYTHONPATH=engine:bench python3 bench/tip_drawdown.py painting work/tip-drawdown-wiped-passage --wipe-passage
```
