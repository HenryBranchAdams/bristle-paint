# Touching down on accumulated oil paint

The recommended flat now takes its tuft-wide drag and part of its lift adhesion from the firm surface when a stroke begins. At an individual bristle, the firm and wet interfaces continue to update during movement. This corrects a specific contact error on a resolved surface. A level set coat above a hidden weave should present the same surface as a level set coat above a smooth panel. The shape and color of a real stroke over such a coat still need a matched physical measurement.

## Start a painting

```sh
python3 paint.py serve my-oil.sqlite --oil
```

This starts at revision zero with a clean flat and blank prepared ground. Load the brush once, then paint several strokes from that charge. The journal saves the seed, brush, embedded ground, material pitch, contact rule, drying clock and optical settings. Reopen it with `python3 paint.py serve my-oil.sqlite`. To preview at quarter size while keeping 50 µm paint cells, send `{"op":"observe","view_divisor":4}`. The regression exports a journal, replays a stroke from a fork, and checks the native and reduced images against the same material state. [Artist study](../../studies/artist-flat.json) · [Previous contact-clock study](../../studies/contact-clock-flat.json) · [Replay checks](evidence/firm-touchdown/verification.json)

## Can a level undercoat hide the weave?

A synthetic test covers a smooth panel and a gently corrugated panel with set paint up to 40 µm above the datum. A 6.4 µm blue film lies on top in the landing patch. The same wiped flat slides across each at the same pressure. We transfer its entire brush state onto a common bare smooth support, where it makes two separate prints. With the preceding drag rule, the two pickups differed by 0.00188 native volume units. Reading the built-up surface at touchdown reduced the difference to 0.00000056. The two prints also agreed within 0.000001. This checks contact geometry at fixed commanded pressure in the model. [Interface, pickup and print measurements](evidence/firm-touchdown/material-grid.json)

A second test uses deliberately alternating 50 µm-wide ribs, ±24 µm high. The first set coat follows the ribs at a constant thickness of 40 µm. The second fills them to a level surface at the same mean thickness. The wet blue layer, brush and motion are identical.

| Material pitch | Blue at lift, conforming / level | First print, conforming / level | Second print, conforming / level |
| --- | ---: | ---: | ---: |
| 50 µm | 10.1648 / 14.8069 | 0.4047 / 0.9707 | 0.0253 / 0.0814 |
| 100 µm | 10.1951 / 10.1951 | 0.4070 / 0.4070 | 0.0255 / 0.0255 |
| 200 µm | 10.2057 / 10.2057 | 0.4057 / 0.4057 | 0.0255 / 0.0255 |

At 100 and 200 µm, the opposite rib heights average to zero within every paint cell. Each of the two coatings then has exactly the same stored set-paint depth array. Sampling the original ground finer restores the ribs even under the intended level surface. The firm interface sampled by the tip misses that level by 24 µm. At 50 µm the paint field can describe both coats and the level case agrees with the smooth control. The starter’s effective 50 µm ground uses this same material pitch. Its primer relief and paint-depth conversion are engineering assumptions. [Reproducible synthetic contact and receiver experiments](../../bench/firm_touchdown.py) · [Ground provenance](Prepared-canvas.md)

## What changed on the artist’s flat

![Previous and current set and wet-over-set crossings at native size and with enlarged crossing details. The last column shows the maximum channel difference at four times gain.](evidence/firm-touchdown/Crossing-set-oil.png)

The flat takes a blue charge, draws the donor stripe, wipes, loads red and crosses the stripe. It then prints twice on verified clean sites without reloading. In the third row below we age blue for 13 open times, add a fresh light blue stroke along the same ridge, then wipe and reload red. The fourth row crosses only fully set blue. All runs use the recommended contact clock and resting-flow settings, with paint and tagged pigment accounted for through both prints.

| Receiving layer and red load | Blue held at lift, previous → current | Blue on subsequent prints, current | Crossing RGB change, RMS code levels |
| --- | ---: | ---: | ---: |
| Fresh blue, loaded red | 33.6482 → 33.6472 | 20.5139 / 7.5102 | 0.018 |
| Fresh blue, light red | 75.2188 → 75.2177 | 8.0314 / 5.8171 | 0.021 |
| Fresh blue over set blue, loaded red | 16.2384 → 16.1740 | 11.1463 / 3.4649 | 1.422 |
| Set blue, loaded red | 0 → 0 | 0 / 0 | 0.692 |

On fresh-over-set blue, switching the tuft calculation **only after preparing the underpaint** left the input firm-height field identical. The red flat then picked up 16.1875 units of blue. Its crossing changed by 0.228 RGB levels RMS. The full change therefore includes what the preceding brush did to the underlayer. A few channels differed by as much as 122 levels in the full comparison, concentrated around the stripe and edges. There is no measured target establishing which local color is closer.

With twice the movement sampling during the crossing, the fresh-over-set pickup went from 16.2628 to 16.2164 and both prints still received blue. Adjacent active tip disks overlapped during about 81% of pair time at both spacings. The magnitude of the pickup change depends on sampling. The resolved level-coat test is the reason to use the new setup. [Matched loads, repeated layers, film changes and ledgers](evidence/firm-touchdown/artist-sequence.json)

For twenty repeated short overlapping contacts, median stroke time for the batch went from **0.837 to 0.874 s** on 600 × 300, and from **4.362 to 4.533 s** on 1200 × 600. Three repetitions per setting on this host used the contact clock, disabled resting flow and left the initial preparation outside the timed interval. Both timings include brush work as well as reading the bed. Other benchmarks also ran on the host during timing. Cost on a large painting with many short strokes remains open. [Timings and deterministic material hashes](evidence/firm-touchdown/timing.json)

## What could a coarser surface safely retain?

We took four 50 µm simulations and reduced the paint field to its total volume in each 100 or 200 µm square, retaining the fine bare ground. Two reconstructions use precisely that volume. One spreads equal thickness over every fine site. The other fills the lowest sites up to a common level. We compared each with the **original simulation** inside the square. Both conserve paint.

For the loaded stroke, 100 µm squares containing less than 2 µm mean paint depth had **5.4% bare sites** in the fine result. Equal thickness predicted **0.1%**, and filling valleys first predicted **64.5%**. In the thicker body squares their height errors were 2.59 and 4.72 µm RMS. Equal thickness gave the lower height error for every reported load, pitch and thickness group, yet erased most true gaps. A reconstruction from mean thickness alone loses where the brush touched. These results characterize information loss in our engine. Actual wet tooth-scale filling still needs measurements. [All four films and both reconstructions](evidence/firm-touchdown/subcell-coat.json) · [Calculation](../../bench/subcell_coat.py)

**Next comparison.** Use the 50 µm replay as a numerical reference for a cheaper representation that retains which subcell sites were touched and how much colored film each received. Score held-out stroke ends and two subsequent prints as well as height error. For independent physical validation, compare the colored area and relief of a physically measured thin passage across yarn crowns and valleys as it receives a second wet stroke. Keep the same flat, weighed charge, support and pose history. Measure the normal force and handle displacement independently. Wang et al. give a hardware precedent using a round brush, a force sensor at touchdown and fixed vertical position during travel on a canvas board. Calibrating this flat requires the response of its own tuft. [Hardware and control, §III-C](https://arxiv.org/html/2603.29315v1) · [Sensor and overhead recording](https://impasto-robopainting.github.io/media/appendix.pdf) · [Registered coupon protocol](Registered-capture.md)
