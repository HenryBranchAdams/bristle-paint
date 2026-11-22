# Keep more of a partial charge at the bristle tips

A 3 mm flat with a partially filled interior can keep more paint ready at its tips. The experimental `tip_affinity` study setting tests that change. It preserves the total paint and pigment in the tip and belly, keeps the original recharge time, and returns to the original target as the two stores approach full capacity. A value of 2 doubles the target tip-to-belly fill ratio in the low-fill limit. The number is empirical. Experiments with liquid between fibres show that liquid retention and transport can depend on their spacing and geometry. [Directional transport on paired fibres](https://advanced.onlinelibrary.wiley.com/doi/10.1002/admi.202101749) · [Wet bundle shape during withdrawal from water](https://doi.org/10.1063/5.0233298)

## What the crossing left on the brush

In the wet-link spacing trial, the modified crossing left an extra 3.85 tagged units on the flat. Of those, 3.22 sat between hairs. A passive label marked each of the four stores in turn, and every replay produced the same RGB and thickness as the unmarked run. The ordinary first print got 20.17 blue units from the exterior coat. The changed crossing left more blue there, 29.96 against 29.38 units, but the first print got only 17.67. The distribution and access to the coat therefore matter even at similar exterior inventories. [Paint origins and two receiver prints](evidence/tip-refill/stores.json)

Reducing protected storage under firm contact increased blue pickup from 73.38 to 81.47 units and raised the two print doses from 20.66 and 7.42 to 23.13 and 8.70. Most of that gain required the changed crossing. Applying the same rule only to the receivers gave 20.33 and 7.79. Used throughout a medium wiped sequence, the rule strengthened the first stroke and weakened both later ones. This test leaves a different wet pickup response and is separate from the tip-refill setting. [Matched pocket-storage comparisons](evidence/tip-refill/pocket-storage.json)

## Three pulls and a longer sequence

The capillary preference at partial fill makes the medium edge wipe's later marks stronger without reloading. The 50 µm prepared-ground test used the same load, wiping, turn, lift, paint, light and receiving path in every arm. Strong blue is the fraction of a fixed interior window above 75% of its ground-to-pigment chroma range. Paint volumes are in native units.

| Prepared ground | Oil-fast second / third | Tip preference second / third |
| --- | ---: | ---: |
| Medium edge wipe, deposited paint | 97.45 / 69.56 | 120.81 / 90.67 |
| Medium edge wipe, strong blue | 17.1% / 7.3% | 27.6% / 15.4% |
| Full charge, deposited paint | 228.37 / 175.39 | 267.16 / 214.21 |
| Light even wipe, deposited paint | 6.44 / 5.42 | 8.95 / 7.32 |

On smooth and prepared supports the gain survived halving the movement step and refining the grid to 25 µm. The very light even wipe remained pale. The stronger medium wipe still followed the long bristle tracks. Extending the same loaded and wiped sequences to eight pulls left more paint in every mark, including the eighth. The wiped brush ended with 350 units on the brush against 465 in oil-fast because it had transferred more along the way. [Matched whole marks and movement and grid controls](evidence/tip-refill/clean.json) · [Eight pulls from one charge](evidence/tip-refill/long.json)

![Three medium wiped pulls, in order. Oil-fast on the left and stronger tip refill in the middle. The right column enables the change after the first pull.](evidence/tip-refill/Prepared-pulls.png)

## Wet carry and the painted passage

On the controlled wet crossing, blue pickup changed from 73.38 to 73.84 units. The first clean print rose from 20.66 to 21.12 and the second fell from 7.42 to 6.90. Both directions persisted at finer sampling. Pressure-driven displacement on the crossing was 97.09 and 97.19 units. Using the same crossing and enabling the experiment only on the clean prints kept the second closer at 7.26. This receiver-only arm isolates the effect of the state inherited at the end of the crossing. [Tagged crossing, both prints and paint balances](evidence/tip-refill/wet.json)

On the recorded *Thaw at Dusk II* shoreline, comparing the same three gestures from the same live paint and brush state, paint deposited by the later two strokes rose from 51.41 and 38.54 to 61.35 and 47.14 units. Both also printed more tagged pigment. The body is fuller in the native crop. The comparison found no new strong track resumptions. The changes in paint delivery and tag quantity held at half the movement step. This tests the frozen setting in accumulated paint with a different brush width and its recorded authoring inputs. [Thaw II fixture and results](evidence/tip-refill/painting.json)

![Thaw II at native size after the crossing and both later pulls. Oil-fast appears at left and stronger tip refill in the middle. The right column starts from the ordinary crossing.](evidence/tip-refill/Thaw-II.png)

Oil-fast is the general-purpose setup. For an experimental study, add `"tip_affinity": 2` within its existing `brush_feed` profile and open it with `python3 paint.py serve painting.sqlite --study study.json`. A `by_brush` profile applies the same setting to one chosen brush. The journal saves the choice. The physical discriminator is a weighed flat after wiping and at each of three landings, with matched sidelighting, close-up contact and wet thickness. Those readings can establish whether more tip supply, better contact or a different distribution of the same dose accounts for stronger marks.

Reproduce the comparisons from the repository root with NumPy, Pillow and the native compiler.

```sh
PYTHONPATH=engine:bench python3 bench/tip_affinity.py work/tip-affinity --part clean
PYTHONPATH=engine:bench python3 bench/tip_affinity.py work/tip-affinity --part long
PYTHONPATH=engine:bench python3 bench/tip_affinity.py work/tip-affinity --part wet
PYTHONPATH=engine:bench python3 bench/tip_affinity.py work/tip-affinity --part painting
PYTHONPATH=engine:bench python3 bench/brush_store_followup.py work/tip-affinity/stores.json
PYTHONPATH=engine:bench python3 bench/compressed_pockets.py work/pocket-storage --part clean
PYTHONPATH=engine:bench python3 bench/compressed_pockets.py work/pocket-storage --part tagged
```

## Replenish the tip as the bristles press

In Moon and Ha’s water-withdrawal experiments, liquid drainage and changing separation between fibers occurred together. The bench tests a related question for the flat. Can changing firm contact bring its remaining interior charge forward while it paints? Holding the gesture and initial charge fixed, one version biases the normal internal exchange toward the tip whenever the hair has firm contact. Another transfers extra paint only as that contact strengthens. A third transfers extra paint at a new maximum within each uninterrupted firm contact. This distinguishes a new compression from repeated pressure changes below the old peak. All three use the same finite paint stores. The preference gain of 2.5 and the response to a 0.20 increase in firm support are empirical settings in the normalized contact model. Real oil feed under a working flat still needs measurement. [Fiber experiments](https://doi.org/10.1063/5.0233298) · [Trial source](../../bench/pressed_feed.py)

| Third pull after an edge wipe, modeled prepared support at 50 µm | Oil-fast | Tip preference at all times | During firm contact | On each rise | Past the prior peak |
| --- | ---: | ---: | ---: | ---: | ---: |
| Gross paint delivery, native volume | 69.59 | 90.70 | 91.48 | 95.67 | 82.90 |
| Strong blue in the body | 7.3% | 15.4% | 15.9% | 16.6% | 12.2% |
| Height correlation one third of a brush width apart | 0.678 | 0.708 | 0.697 | 0.718 | 0.692 |
| Strong tracks that break and resume | 0 | 0 | 0 | 0 | 0 |

The experiment feeding on each rise shifted 120.22 units into tips after the first brush width of the third prepared pull. Counting only new peaks brought that down to 29.81. Gross delivery still rose 19% over oil-fast. On smooth ground the two rising-contact versions gave essentially the same third deposit, about 79.22 units against 71.71. Most of their forward exchange occurred near the start there. The prepared-ground difference survived the 25 µm grid and a halved movement step. Small increases in local firm support can drive repeated exchanges in the model, especially on the textured ground. Stronger delivery made the thick lanes more persistent. The light even wipe stayed pale. [All charges and samplings](evidence/pressed-feed/clean.json) · [New-peak comparison and per-stroke exchange](evidence/pressed-feed/peak-clean.json)

![The same three turns from one wiped charge, with matched detail underneath](evidence/pressed-feed/Three-pulls.png)

On the first loaded prepared pull, feeding on each rise increased delivery by 7.4%. Feeding on new peaks limited that increase to 1.5%. In the wet crossing, blue pickup stayed within 1% of oil-fast and pressure relocation within 0.14% at the tested samplings. New peaks changed the two clean blue prints from 20.51 and 7.37 units to 21.06 and 6.99. Feeding on each rise gave 21.27 and 6.70. The set-undercoat controls delivered zero donor at pickup or on either print. The instrumented stock library reproduced all seven original wet-crossing revisions exactly. [Wet transfer and height controls](evidence/pressed-feed/wet.json) · [New-peak wet crossing](evidence/pressed-feed/peak-wet.json) · [Set undercoat](evidence/pressed-feed/set.json) · [New-peak set control](evidence/pressed-feed/peak-set.json)

The held-out *Thaw at Dusk II* detail follows three small-flat strokes after two uses of a 0.25 top-up over accumulated paint. With the new-peak feed, the last stroke delivered 21.08 units against 20.39 in oil-fast, with a little less pigment from the tagged top-up. The largest color difference in the final native crop was four RGB codes. At half movement steps, two of 13,120 pixels reached a difference of five. The paint and tracer checks now scale each residual against its own supplied quantity. A separate reading of total paint on the canvas closed the 175,963-unit painting’s ledger to within 0.014 native units. [Held-out fixture, visible differences and balances](evidence/pressed-feed/painting.json)

![Native painting detail after three more strokes from the same brush, with both feed settings](evidence/pressed-feed/Thaw-II-detail.png)

The variants stay in the bench. A physical follow-up can give a partly wiped brush two rises to the same measured normal force, separated by a short partial unloading while selected bristles still touch. Record tip motion, paint delivered in each interval and inventory at lift. A fresh repeat on smooth and primed surfaces can distinguish renewed feed during compression from the same dose being placed in a changing footprint.

```sh
python3 bench/pressed_feed.py clean /tmp/bp-pressed-clean --fine
python3 bench/pressed_feed.py clean /tmp/bp-pressed-peaks --fine --contact-peaks
python3 bench/pressed_feed.py wet /tmp/bp-pressed-wet --fine
python3 bench/pressed_feed.py wet /tmp/bp-pressed-peak-wet --fine --contact-peaks
python3 bench/pressed_feed.py set /tmp/bp-pressed-set
python3 bench/pressed_feed.py set /tmp/bp-pressed-peak-set --contact-peaks
python3 bench/pressed_feed.py painting /tmp/bp-pressed-passage
```
