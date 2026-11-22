# Paint exchange along a moving bristle

A steadily fed bristle now lays a more even line when its contact patch is averaged over the distance it travels. Accounting for the diminishing depth of a wet stripe also makes the amount picked up less sensitive to the simulation step. Neither change explains the broken tracks missing from the loaded red mark. Both are available as experiments. Use the prepared flat in the artist study for ordinary painting. [Recommended study](../../studies/artist-oil.json)

## A bristle crossing a wet stripe

The first option, `footprint: "swept_cell_integral"`, averages the area of the moving contact over each straight bristle segment before exchanging paint. On the uniform line at 50 µm material pitch, transverse deposit variation fell from 4.64% to 0.17% at the same number of exchange events. At 25 µm it fell from 5.68% to 0.36%. Two coincident tips deposited twice the amount of one. The test checks two subcell offsets, four material pitches, and both travel directions on the wet fixture. The model still updates brush force, paint inventory and displacement at discrete intervals. [Uniform line and wet stripe measurements](evidence/swept-transfer/coupons.json)

The second option, `wet_exchange: "integrated_coated_contact"`, integrates the existing local grip and sliding-film pickup rates over the remaining wet depth. Contact geometry, accessible strata and brush capacity can still change between exchanges. For a frozen local contact the solution agreed with an independent numerical integration across 150 cases. Dividing the update into 32 pieces gave the same depth within 1e-12 native units. [Local update and moving donor tests](evidence/swept-transfer/pickup-rule.json)

The signed differences below compare a 0.78-unit step with a 0.024375-unit step for each method, at 50 µm material pitch on the same wet stripe. The swept footprint is active throughout. Tagged pigment and total paint balance within the numerical tolerances.

| Wet stripe | Gross pickup | Blue deposited downstream | Blue left on brush |
| --- | ---: | ---: | ---: |
| One hair, original pickup | +10.35% | +13.27% | +4.85% |
| One hair, integrated pickup | −0.86% | +1.74% | −7.66% |
| Two overlapping hairs, original pickup | +2.46% | +5.20% | −5.02% |
| Two overlapping hairs, integrated pickup | −0.47% | +2.18% | −7.52% |

The residual on the brush matters to the next stroke. In the artist sequence the two receiver areas retained 15.10 and 5.48 units of blue with the recommended brush, and 14.15 and 4.91 with both changes. Wiping before the prints cleared both. This replay changes the original blue stroke as well as the receiver. The lift experiment below freezes the initial donor for each paired receiver test. [Four-way artist replay and wipe control](evidence/swept-transfer/artist.json) · [Rendered experimental replay](evidence/swept-transfer/Artist-swept.png)

## Lift on smooth and prepared ground

The same flat paints blue on each support. After a wipe it presses into the donor at a fixed handle position or slides 3 mm along it before lifting. Both gestures end at the same place. Resting flow is disabled and the open time is one day to isolate contact. Within each support every receiver starts with the same blue field, checked by hash. Across supports the blue stroke itself develops differently. The reported paint amounts are native simulated volumes. Height uses the assumed 40 µm per depth unit. [Inputs and transfer accounting](../../bench/normal_pickup.py) · [Each phase, support and receiving print](evidence/swept-transfer/normal-pickup.json)

| Support and gesture, both options active | Blue on brush after lift | Gross blue deposited on clean prints 1 / 2 | Local free-surface relief, before → after |
| --- | ---: | ---: | ---: |
| Smooth, stationary press | 6.94 | 0.106 / 0.109 | 31.1 → 33.5 µm |
| Prepared, stationary press | 7.01 | 0.106 / 0.109 | 60.9 → 59.7 µm |
| Smooth, 3 mm slide | 87.59 | 10.97 / 2.57 | 31.1 → 31.7 µm |
| Prepared, 3 mm slide | 86.40 | 11.21 / 3.13 | 60.9 → 66.2 µm |

The table uses an 80 ms hold or slide and a 40 ms pressure release. Relief is the 5th–95th percentile of the free-surface height in the same 3.1 × 4.5 mm patch. The painted donors began with 429.05 and 426.29 units on smooth and prepared ground respectively. The difference between supports includes the influence of the ground during donor preparation, pickup and printing.

Lengthening the stationary hold from 80 to 800 ms on the prepared donor raised paint held at lift from 7.01 to 7.82. Lengthening the pressure release alone from 40 to 400 ms changed that inventory by less than 0.001 unit at either hold time. A donor-free press and both following prints transferred zero blue. The pressure ramp prescribes normalized contact and has no measured vertical separation or force. A physical comparison should record normal approach, wetted footprint during withdrawal, retained mass and what the brush leaves on the next two landings. Pair a prepared coupon with a sealed smooth control and register the initial wet donor. Oil load, actual lift speed and the shape of the receding wet contact are unknown for the scanned marks.

## Appearance and reproducibility

![Physical oil crossing and four matched replays, with details at original scan sampling](evidence/swept-transfer/Crossing.png)

In development crossing 14 the scan shows gaps within the loaded red and irregular tracks along its edge. All four replays still show a broad, nearly continuous band. Strong-color runs along the entry average about 102 original scan pixels in the original and combined arms, against 57 in the physical comparison. Of three revisited oil crossings, the combined change slightly improved downstream RGB error on 14 and 18 and worsened it on 24 (36.74 → 36.82 mean absolute RGB levels). This numerical improvement gives no basis yet to promote either option for appearance. [Registered crop statistics](evidence/swept-transfer/crossings.json) · [Source and sampling protocol](Contact-sampling.md)

To replay the experiment, copy the artist study, change its two top-level values to the settings above and run `python3 paint.py render copy.json replay.png`. From the repository root, the following commands reproduce the controls with NumPy and Pillow in the analysis environment. The crossing comparison uses the original Princeton RealBrush archive. [Author archive](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/Dataset.zip)

```sh
python3 bench/swept_transfer.py coupons
python3 bench/wet_contact_rate.py
python3 bench/normal_pickup.py
python3 bench/swept_transfer.py artist
python3 bench/swept_transfer.py crossings --archive /path/to/RealBrush.zip
python3 paint.py regress --strict-reference
```

The public regression exercises journal append, retry, fork, measure, export and replay. The loaded pull, dry tail and wet crossing matched the archived kernel pixel for pixel on the tested host. [Kernel, compiler, fork revisions and pixel deltas](evidence/swept-transfer/verification.json)

## Where a wet pass takes and leaves paint

The bench moves the pickup footprint by half its radius along the tip's local motion in either direction. Its shape, nominal pickup law, direct deposit footprint and pressure solver are shared. On a uniform wet bed the amount picked up is the same for the translated footprints. The measured center moves by the requested distance for a single tip and for two overlapping tips, in both travel directions at 50 and 25 µm. In a separate test, paint about to land in the current stamp shields as much older paint as the same amount landed in an earlier stamp. The test leaves that new paint in the top coat and preserves the remaining workability of the older coat. This isolates the ordering of local pickup and deposit. Chu and colleagues used a snapshot to avoid repeatedly exchanging recently deposited paint in digital brushing. That supports checking where exchange occurs. Offset and shielding values here are sensitivity tests. [Footprint and overlap controls](evidence/pickup-placement/controls.json) · [Chu et al., 2010](https://www.microsoft.com/en-us/research/wp-content/uploads/2010/06/PaintModel_NPAR_2010.pdf)

Every arm reproduced the native crop pixels and net paint of the three loaded and wiped pulls on each initially bare support. The tested differences in gross pressure displacement on those pulls were under 2 × 10⁻¹⁴ native units. A set donor yielded zero tagged pickup and two clean prints with zero donor. On the fresh stripe at 50 µm, pickup behind the tip increased net paint in the original wet region from 96.63 to 99.35 units and changed the gain on bare ground from 227.53 to 227.24. Blue pickup fell 4.4–4.7% across the three samplings. The first receiver got 2.5–3.0% less blue and the second got 3.4–4.1% less. Gross pressure displacement rose 0.5–0.7%. The clean prints used the normal pickup rule. [Loaded and wiped controls](evidence/pickup-placement/clean.json) · [Wet and set donors, transfer routes and later prints](evidence/pickup-placement/wet.json)

The painted comparisons each forked three passes from a single charge over the same existing paint. One revisits the region in Thaw II where gross pickup nearly matched gross delivery. The other uses previously untested actions 69–71 from the original Thaw. The tracer follows the paint present on the canvas at each fork. Stock laid 551 and 1,578 gross units respectively at 50 µm. The net gains were much smaller.

| Wet passage over three passes | Movement step | Oil-fast net paint | Pickup behind | Deposit shields |
| --- | --- | ---: | ---: | ---: |
| Thaw II | Usual | +9.22 | +23.28 | +33.08 |
| Thaw II | Half | +11.80 | +24.03 | +21.63 |
| Thaw | Usual | +242.96 | +290.24 | +272.22 |
| Thaw | Half | +243.30 | +290.57 | +257.18 |

Pickup behind retained more paint at both movement steps. Nearly all of the gain was on areas already wet when the pass began. The first held-out stroke under oil-fast lifted 40 units more than it laid during the first quarter of travel and laid 57 more than it lifted during the last quarter. Counting the imminent deposit as a shield also retained more paint, with a smaller gain as brush movement was sampled more finely. [Thaw II transfer and wet regions](evidence/pickup-placement/painting.json) · [Held-out Thaw transfer and wet regions](evidence/pickup-placement/held-out.json)

![Three stages of the held-out Thaw passage under the same directional side light. Columns show ordinary pickup, pickup ahead, pickup behind and deposit shielding. Every crop is at native size.](evidence/pickup-placement/Thaw-side-light.png)

Side light shows the relief under the marks. Moving pickup behind changed fewer than 0.9% of native side-lit crop pixels by five or more RGB levels on either passage. The current recommendation remains oil-fast. The next physical comparison should measure entry loss, exit gain and both prints on one registered stripe. Differences in thickness across physical repeats will help distinguish a useful change from a redistribution too small to matter in a painting. [Thaw II with the usual color view](evidence/pickup-placement/Thaw-II.png) · [Registered overpainting method](Registered-capture.md#one-physical-comparison)

Run in the bench environment from the repository root.

```sh
PYTHONPATH=engine python3 bench/pickup_placement.py controls /tmp/pickup-controls
PYTHONPATH=engine python3 bench/pickup_placement.py clean /tmp/pickup-clean
PYTHONPATH=engine python3 bench/pickup_placement.py wet /tmp/pickup-wet
PYTHONPATH=engine python3 bench/pickup_placement.py painting /tmp/pickup-thaw-ii --side-light
PYTHONPATH=engine python3 bench/pickup_placement.py held-out /tmp/pickup-thaw --side-light
```
