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
