# Bristle recovery and the gaps left by a wiped flat

Slower normal recovery made broken edges on the prepared-ground proxy. It also thinned loaded strokes, starved the lift and weakened wet pickup on both painted shorelines. Refill with scumble kept the added body of the refill trial and modestly shortened the strongest tracks. Oil-fast is the general-purpose setup.

This study uses the oil-fast baseline before the local response for flank and lift. [Current surface handling](Surface-response.md)

## Three pulls from one charge

The same 3 mm flat made three clean pulls without reloading. The edge-wiped sequence alternated the ferrule angle by up to 45° during each pull. The straight controls used either a loaded flat or the lightest even wipe. Each sequence started with the same load, wipe, ground, gestures and light across its four arms. Resting flow was off. Refill uses `tip_affinity: 2`. Scumble uses the existing `scumble_relief` transfer rule. The recovery trial lets a bearing tip stay deflected for a short time as the surface falls away or the handle unloads. The trial's exponential time constant is 60 ms, chosen from the order of the engine's lateral relaxation time. The paint could still reach a tip in a wet film. [Bench and sweep settings](../../bench/normal_relaxation.py)

![Three consecutive wiped pulls at native size. Columns show oil-fast, refill, refill with scumble and the normal recovery trial.](evidence/normal-recovery/Prepared-turning-pulls.png)

Track persistence here is the mean correlation between cross sections 1 mm apart within the same body window. Strong blue means more than 75% of the bare-ground to pigment chroma range. Body losses both start and end within the middle of the stroke at or above 55% of peak handle pressure. Each includes a loss of transfer contact spanning at least 0.06 brush widths. These are simulation measurements on the effective primer. [All loads, supports and samplings](evidence/normal-recovery/clean.json)

| Third medium wipe at 50 µm | Strong blue | Deposited volume | Body loss events | Thickness persistence from tip stamps → final | Visible color persistence |
| --- | ---: | ---: | ---: | ---: | ---: |
| Oil-fast | 7.3% | 69.56 | 0 | 0.61 → 0.68 | 0.81 |
| Refill | 15.4% | 90.67 | 0 | 0.66 → 0.71 | 0.83 |
| Refill with scumble | 13.7% | 90.54 | 0 | 0.58 → 0.60 | 0.80 |
| Refill with normal recovery | 13.4% | 80.96 | 82 | 0.60 → 0.63 | 0.83 |

At half the movement step and at 25 µm, scumble again shortened the refill trial's tracks at nearly equal volume. The recovery trial created 86–90 similar losses in those runs without a strong break and resumption at the report's middle contrast threshold. The ordinary and recovery arms produced no such body events in the matched smooth sequence. On the prepared proxy, recovery lowered the first full-charge deposit by 17–23% against refill and removed the small modeled lift deposit from the third medium wipe at all three samplings. The lightest even wipe stayed faint.

## Why the open paths still contain paint

For the third wiped pull, the tape separates paint transferred by the brush from the change caused by pressure-driven transport. With recovery, 29 of 1,070 sites at least 5 µm thick had less than 1 µm of net brush exchange in the 50 µm body window. The same counts were 48 of 1,026 at half the movement step and 183 of 4,032 at 25 µm. The rest of the substantial sites mostly followed material already printed by the tips. [Registered source fields summarized by stage](evidence/normal-recovery/clean.json)

At all three samplings the finished window held paint throughout, with many films no thicker than 1 µm. A controlled replay kept the first two pulls and the brush inventory fixed and switched off pressure-driven displacement only on the third. Then 26–29% of the same window on the two tested arms was bare. Visible track persistence changed in different directions across the samplings. Pressure filled otherwise bare sites, while most of the coherent bands were already present in the direct transfer. The pressure-off arm serves as a causal control for the filled gaps. [Paired pressure control](evidence/normal-recovery/late-pressure.json)

## Wet carry and paint already on the canvas

The tagged crossing and two clean prints started from an identical pre-crossing state. With refill, blue pickup was 73.84 native units, displacement was 97.19, and the next prints held 21.12 and 6.90 blue units. Scumble made negligible changes to these quantities. Normal recovery reduced pickup to 69.76 and displacement to 87.60, and moved the receiver doses to 21.69 and 9.59. The higher second dose also occurred at finer sampling. Both receiver marks lost body overall. [Tagged crossing, paint and pigment checks](evidence/normal-recovery/wet.json)

On *Thaw at Dusk II* the combined refill and scumble arm kept most of the added paint of refill alone. It deposited 61.43 and 46.93 units on the later pulls, compared with 51.41 and 38.54 for oil-fast. Recovery instead dropped those two deposits to 43.27 and 32.76. On the two shoreline fixtures the tested recovery law reduced pickup by 19–30% against each fixture's stock at the two movement steps. The earlier *Thaw at Dusk* study uses the historical feed model, so changing tip affinity alone has no effect there. [Thaw](evidence/normal-recovery/thaw.json) · [Thaw II](evidence/normal-recovery/thaw-ii.json)

![Native shoreline crop after the crossing and each of the next two pulls. The last column shows the contact loss and weaker carry of the recovery trial.](evidence/normal-recovery/Thaw-II.png)

The scumble and refill settings remain individually available for experiments. These digital comparisons support keeping the refill option for stronger later pulls. They also give a separate way to soften its parallel bands where this texture is desirable. The contact-delay trial stays in the bench. A registered physical pull would help separate a true break between groups, a faint film already under a raised tip and a gap filled from the side of the mark. [Physical comparison](Registered-capture.md#locate-the-first-break-in-a-thick-track)

From the repository root, run these with NumPy, Pillow and a native compiler. The probe compiles its instrumented library in a temporary directory.

```sh
PYTHONPATH=engine:bench python3 bench/normal_relaxation.py work/normal-recovery clean
PYTHONPATH=engine:bench python3 bench/normal_relaxation.py work/normal-recovery late-pressure
PYTHONPATH=engine:bench python3 bench/normal_relaxation.py work/normal-recovery wet
PYTHONPATH=engine:bench python3 bench/normal_relaxation.py work/normal-recovery thaw
PYTHONPATH=engine:bench python3 bench/normal_relaxation.py work/normal-recovery thaw-ii
```
