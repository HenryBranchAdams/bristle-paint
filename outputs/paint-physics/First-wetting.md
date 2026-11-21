# Where the first paint in a dry gap comes from

In the lightly loaded flick, advancing pressure every 25 µm let an extremely thin film relay pressure ahead of the brush. All 720 sites in the prepared tail received displaced paint before any direct deposit. The median first deposit was 0.00012 µm thick, 0.85 mm beyond the nearest projected tip edge. A site that received that little paint became eligible to conduct the next pressure solve. These are predictions of the numerical model.

A new experimental setting lets an exposed thin film collect paint until it has enough mobile thickness to relay pressure. On the same 720 sites, 438 first received paint directly and 282 stayed empty. The loaded body still covered all 324 measured sites. The recommended flat keeps its previous pressure handling because the experimental loaded grooves remain too smooth compared with filmed oil.

![Matched whole marks, native tail details and first-arrival maps on both grounds](evidence/first-wetting/First-arrival.png)

## Trace through the moving footprint

The observer follows the actual volume fractions sent through the pressure solver. Each first arrival records its volume, brush-pose time, RMS distance to the contributing source cells, their volume-weighted mobile depth, the nearest projected tip edge, local contact depth and previous wet depth. Direct brush deposits are recorded at their first arrival as well. Resting flow was disabled for this isolated assay. The 36 × 20 tail and 18 × 18 body windows started bare. In both windows every site carrying paint at lift had a recorded first arrival. The trace resolves event order within a pose. Its timestamps retain the native pose cadence.

| Prepared tail at 50 µm material pitch | First paint directly from brush | First paint displaced | Empty at lift |
| --- | ---: | ---: | ---: |
| Recommended pressure solver | 242 | 294 | 184 |
| 25 µm swept step | 0 | 720 | 0 |
| Swept step, prevent an entirely dry site under a tip from relaying | 0 | 720 | 0 |
| Swept step, 0.01 µm minimum inside and outside contact | 303 | 167 | 250 |
| Swept step, 0.1 µm minimum outside contact only | 438 | 0 | 282 |

The first swept arrivals in the prepared tail came from paint averaging 0.322 µm of mobile depth at its source, taking the median over destination sites. Their median source-to-site RMS distance was 0.91 mm. The 184 sites left empty by the recommended solver held a median of only 0.00046 µm at lift in the unbounded swept run. Across those sites, a visible photograph could easily miss the change in material coverage. Gating only exactly empty sites inside the contact footprint did little. Limiting transmission in already wetted, very thin exterior film made the large difference. [Per-site records, final depths and ground heights](evidence/first-wetting/first-arrivals.npz) · [Cases and volume checks](evidence/first-wetting/results.json)

## A boundary condition for exposed paint

With pressure routing, `wet_rework.min_conducting_film_um` sets the minimum mobile thickness for a site **outside** the compressed footprint to pass pressure onward. At or below the threshold, incoming paint stays at that site with its pigment. The next substep reads the new mobile height. Sufficiently thick receivers can transmit pressure again. The current option models an effective boundary condition. A pressure threshold in pascals, binder sorption and a contact angle would require different measurements.

- A native strip test puts tagged blue under a tip beside a uniform red receiver. With a 0.1 µm threshold, a 0.04 µm film collected blue in the first open cell and passed none to the next. A 4 µm receiving film reproduced transport through the strip. Both paint and donor balanced.
- On a 10 µm wet film under two overlapping tips, the exterior rule retained the earlier forward and side piles of 1.058 and 16.509 native volume units at 384 steps. On bare ground supplied as the tips moved it changed those piles from 0.538 and 8.551 to 0.522 and 8.565. The loaded brush can still push a ridge.
- After resolving the same nested prepared-tail window to 100 µm for comparison, 25.6% of the blocks were completely empty with the exterior rule on 100, 50 and 25 µm material grids. At the finest native grid, 33.9% of the individual sites were empty. At 50 µm material pitch, halving or doubling the pressure step around 25 µm left the 25.6% block result intact. The 0.01 µm interior/exterior trial was more sampling dependent. [All pitches, spatial fields and remaining brush loads](evidence/first-wetting/pitch.json)

On the fourth registered oil flick, the experimental exterior rule produced a weaker-axis visible gradient of 0.00306. The unbounded swept run gave 0.00305, the recommended flat 0.00723 and the filmed close-up 0.01317. Extending a 1 µm threshold under the tip raised the result to 0.00607 and altered the pile in the continuously fed two-tip test. This is a tradeoff between the loaded band and pressure transport. At ordinary pose cadence, the exterior change gave 25.246 and 11.540 tagged units on the two clean prints after a wet stripe. The set control gave zero. Across thirteen photographed crossings the far-blue scores for both swept variants stayed at 0.170 against 0.342 observed. All variants began each receiver from an identical hashed brush and donor field. The scans are previously inspected development examples. [Filmed flick and two prints](evidence/first-wetting/flick.json) · [Loaded crossing results](evidence/first-wetting/loaded-crossings.json)

## A physical example of visible breakup

Blick’s studio demonstration photographs a blue mark on absorbent ground and a blue mark after oiling out. I measured the two original embedded JPEGs, 957 × 597 and 1065 × 634. A strip following the central 20–75% of the exposed path was compared with nearby clear ground and a blue reference from the same exposure. At one quarter of the ground-to-blue chroma difference, 52.9% of the first strip resembled ground and 14.1% was blue-rich. The second gave 0% and 99.6%. Across three strip widths and three color thresholds the first ground-like fraction ranged from 33.6% to 64.1%, and the second stayed at zero. The guide supplies an appearance target. The strokes have different paths. Contact force, charge, liquid uptake and height were unmeasured, and the color score cannot detect a clear binder film. [Original photographs and captions](https://assets.ctfassets.net/f1fikihmjtrp/4p4xA85bIBALdQeJVTwRdZ/523a72a8bc2461d3f19048604ab5f686/SC_Managing_absorbent_grounds.pdf) · [Native-image coordinates, thresholds and results](evidence/first-wetting/photographed-ground.json)

Jalaal, Stoeber and Balmforth measured the spreading of Carbopol drops over a prewetted film of the same material. That geometry provides an arrest test for resting paint models. It leaves the advance of pigment and binder over a dry primed surface open. The 0.1 µm setting comes from a numerical sensitivity test. [Physical experiment and boundary conditions](https://doi.org/10.1017/jfm.2020.886)

## Four pulls from the same blue load

The recommended 3 mm flat made four 12 mm pulls on fresh, repeated lanes of the same ground. The handle path, pressure, rotation and time were identical on every lane. Resting flow was enabled. The sampled interior followed the same relative path interval as the photographs. Blue was set from the first photograph’s blue reference. The simulated color score uses bare rendered ground and the specified blue as endpoints. Neither the physical primer nor the actual photographed gesture was fitted.

| Prepared proxy, recommended flat | Ground-like color | Blue-rich color | Exactly empty sites |
| --- | ---: | ---: | ---: |
| 86% charge, first pull | 0.0% | 77.3% | 0.0% |
| Same charge, fourth pull | 0.0% | 20.4% | 0.0% |
| 20% charge, first pull | 32.4% | 5.1% | 0.0% |
| Same charge, second pull | 82.7% | 0.0% | 0.0% |
| Same charge, fourth pull | 91.2% | 0.0% | 0.0% |

The lightly loaded body faded over a continuous deposit. The new exterior rule restored empty sites in the lifting tail yet left the steady body continuous. Redistributing the same initial tip, belly and exterior quantities in alternating groups of three hairs increased the ground-like share to 41.1% and lowered the blue-rich share to 3.5% on the first pull. Favoring the complementary groups gave 34.1% and 8.4%. Both patterns lost their blue-rich sites by the second pull. The source photograph shows strong blue beside ground-like patches well into the passage. These paint-handling differences remain visible even if the minimum conducting film changes. [Whole pulls and native color](evidence/first-wetting/Blue-lanes.png) · [Brush inventories and controls](evidence/first-wetting/blue-lanes.json) · [Equal-store loading trial](evidence/first-wetting/grouped-load.json)

After four uniform light pulls the brush still held 407 native units, including 333 in the belly. Next, follow individual tip supply and loaded contact area from the initial charge through the second touchdown. Hold the aggregate release fixed in a comparison that concentrates delivery into fewer contacting groups. Measure whether blue-rich streaks and exposed ground can coexist without making a loaded stroke sparse. On the physical side, register the same ground before contact, compare weighed pulls on dry and lightly oiled specimens, and weigh uptake on matched blanks. This separates initial relief, changes in the vehicle and unloading of the flat.

## Reproduce the comparison

The public light study embeds its ground and the experimental settings. It leaves 282 tail sites empty and releases 19.69 and 16.56 tagged units on its following clean prints. The recommended oil configuration remains the starting point for an agent. [Study](evidence/first-wetting/light-flat.json) · [Public inventory](evidence/first-wetting/public-prints.json) · [Strict journal and pixel regression](evidence/first-wetting/regression.json)

```sh
python3 paint.py render outputs/paint-physics/evidence/first-wetting/light-flat.json replay.png
python3 bench/wetting_front.py
python3 bench/wetting_front.py --pitch
python3 bench/wetting_front.py --video /path/to/thurman.mp4
python3 bench/wetting_front.py --crossings /path/to/RealBrush.zip
python3 bench/wetting_front.py --public-study
python3 bench/ground_breakup.py /path/to/SC_Managing_absorbent_grounds.pdf
python3 bench/blue_lanes.py
python3 bench/blue_lanes.py --groups
```
