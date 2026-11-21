# Carrying a wet flat between strokes

The recommended flat now drives rubbing and oil exchange between neighboring hairs from their resolved contact with the working surface. Previously, any positive pressure command could move paint into sheltered spaces even when all the tips cleared the canvas. A barely positive command over smooth ground left a blank first pass but reduced recovered paint on the following print by 41%. In the revised engine, zero and barely positive pressure both delivered 0.03907 modeled mg on that following print. On the prepared proxy, a few high sites still made contact and the two results were 0.03907 and 0.03869 mg. [Original gesture replayed on both grounds](evidence/suspended-coat/original-gesture.json)

## A wet return and two clean prints

The 3 mm flat laid a two-color trail, was wiped, returned across the wet paint, and received a 0.1 mg fresh tip load. A separate coupon 1 mm below the datum kept every tip clear throughout a 265 ms interval. The same brush then made two clean prints on prepared ground and was wiped. Within each model the incoming load, elapsed time, receiver paths, pressure, surface and lighting were fixed. Each model ran the complete sequence from the first load. The recovered stock can therefore differ between models. Two independent passive labels distinguish material from the first trail and its pigment composition. The conversion to mass uses assumed wet densities.

| What the flat did for 265 ms | Previous first / second print | Recommended first / second print |
| --- | ---: | ---: |
| Wait | 0.03869 / 0.02064 mg | 0.03854 / 0.02641 mg |
| Press in place above the lowered coupon | 0.02854 / 0.02272 mg | 0.03854 / 0.02641 mg |
| Translate above the lowered coupon | 0.02415 / 0.02059 mg | 0.03854 / 0.02641 mg |
| Translate on a smooth coupon at the datum | 0.01612 / 0.01462 mg | 0.01352 / 0.01717 mg |

At 265 ms in the recommended setup the two airborne prints matched the wait pixel for pixel. At 1.06 s one of the airborne comparisons changed one pixel by one RGB level. The result also held when the same wait was split eight ways, another brush moved during the interval, or the suspended stroke took four times as many movement samples. The landed sweep transferred 0.03957 mg of recovered paint before the two prints. At four times the movement sampling it transferred 0.03926 mg. The first subsequent print shifted from 0.01352 to 0.01306 mg. This remaining sensitivity matters when measuring a light mark. [Per-store masses, contacts, both prints, wipe and decoded pixel deltas](evidence/suspended-coat/replays.json)

![First and second prints after a hold and after airborne travel, with identical receiver motion.](evidence/suspended-coat/Two-prints.png)

## What happens on the two grounds

The same fourth flick ran on a smooth control and the effective primed-cotton ground. The bare-ground trials began with identical per-hair stocks at each charge. The overpainting trials used the corresponding donor on each support. Leveling was disabled in these paired trials to keep donor relief fixed during the wait used to set it. Volumes below are simulated native units. A negative canvas change means the flat picked up more than it deposited.

| Receiver and charge | Net canvas change, smooth / prepared | Paint left on flat, smooth / prepared | Undercoat carried by flat, smooth / prepared |
| --- | ---: | ---: | ---: |
| Bare, loaded | 150.24 / 149.37 | 1512.06 / 1512.94 | 0 / 0 |
| Bare, light | 45.48 / 45.55 | 341.10 / 341.04 | 0 / 0 |
| Fresh donor, loaded | 83.27 / 83.57 | 1579.03 / 1578.73 | 46.91 / 46.18 |
| Fresh donor, light | −5.05 / −4.88 | 391.63 / 391.46 | 51.41 / 50.71 |
| Set donor, light | 53.11 / 51.39 | 333.47 / 335.19 | 0 / 0 |

On the prepared surface the light flat released 8.56 and 6.55 units of fresh donor onto the two clean prints. The set control released zero. Undercoat condition had a much larger effect on those amounts than changing the bare support. Local gaps, translucency and surface relief can still differ at similar total deposit. The working-surface comparison records those fields separately and specifies the real primed and smooth coupons needed to test the prediction. [Paint and donor across all three strokes](evidence/suspended-coat/flicks.json) · [Working-surface roadmap](Roadmap.md#the-working-surface-and-the-light-it-returns)

The panels below rerun both supports with the new contact rule throughout, including preparation of the blue stripe. In the loaded tail window, paint covered every sampled site on both grounds. The mean film was 6.5 µm on smooth and 6.2 µm on prepared. The respective black/white backing contrasts were 40% and 42%, while the 5th–95th percentile span of the final surface was 3.3 and 54.5 µm. At the light ending the prepared film averaged just 0.76 µm and transmitted 91% of backing contrast. Even there the simulated material field contained no bare sites in the sampled window. In the loaded body on the prepared ground, 75% of sites hid at least 95% of the backing contrast. The comparable continuous films and very different relief help explain why texture alone is a poor cue for exposed canvas. These are model heights on an assumed primer. [Registered windows, crown and valley deposits, two-backing contrast and two prints](evidence/suspended-coat/coupon-lift.json)

![Matched loaded and light pulls and fresh and set overpainting on the smooth control and prepared ground. The insets magnify the same ending window.](evidence/suspended-coat/Coupon-lift.png)

## What the change represents

On each movement step a hair can drive exchange into its sheltered pocket if it reached the solid or entered wet paint on the preceding step. A liquid bridge may share paint laterally when either of its hairs reached the surface. The preceding footprint also determines whether drag and compression can drive a group. In a free group the last bridge connections persist and the bending response relaxes in elapsed time. Using the previous footprint introduces one sample of lag at a transition. A numerical pair control exercises overlapping tips with one supporting hair, either end of a pair immersed or pressed, and both hairs clear. It checks both colored stocks and total volume. [Native controls](../../tests/wet_rework.cpp)

The optional `bundle_contact.rest_seconds` moves paint toward equilibrium between the exterior and the last sheltered pocket on a suspended hair. A 0.25 s trial moved the recovered pocket mass from 0.00626 to 0.00217 mg over 265 ms and to 0.00009 mg over 1.06 s. The later prints depended on the duration. Waiting versus translating at a fixed duration reproduced their masses within 0.0000001 mg. Small float differences appeared in decoded images. The recommended setup uses `{"bundle_contact":{"drive":"previous_contact"}}`, leaving that time constant unspecified. Paint already inside a brush continues to feed its tips during a hold. Full wiping clears the wetted connections. A fresh load may form new ones on contact.

A separate test saved the same incoming state on every hair and enabled relaxation **only during the hold**. With 0.00713 mg of recovered paint in the sheltered pockets, the 0.25 s constant changed the first print after a 265 ms hold by just 0.45 µg. A preceding pass in actual contact raised the starting pocket inventory to 0.09238 mg. With that state fixed, passive exchange reduced it to 0.06169 mg, increased the first clean print from 0.01402 to 0.01553 mg, and reduced the second from 0.01804 to 0.01761 mg. This makes the extra contact a better physical test. It still requires resolving about 1.5 µg of **trail-origin** paint in the first print. A balance observes all pigments together. A distinguishable donor and pooled, repeated receiver assays would help separate that signal. [Twelve fixed-state delay and rate comparisons for each loading history](evidence/suspended-coat/matched-rest.json)

Duprat and colleagues observed that a finite drop of wetting liquid could draw flexible fibers together, with the outcome depending on the liquid volume and fiber geometry. Bense and colleagues found that changing the withdrawal speed could bring two glass fibers together while a meniscus still connected them to a bath. At fixed relative spacing the inferred capillary force increased by up to an order of magnitude across their tested capillary numbers. These experiments distinguish a brush withdrawing through a liquid interface from a brush translating through air after the last connection to the canvas has broken. Neither provides the redistribution time of the loaded oil flat. [Finite drop on flexible fibers](https://www.nature.com/articles/nature10779) · [Dynamic withdrawal, Fig. 1](https://nlpc.ulb.be/pdf/23.Bense_PRL.pdf)

## Comparison with photographed oil

Across thirteen previously inspected Princeton oil crossings, the mean far-downstream blue score rose from 0.165 to 0.168 against 0.342 photographed. The mean per-mark RMS error fell from 0.248 to 0.246. Ten of thirteen improved on that measure. The donor stripe and receiving brush state were fixed before switching the contact rule on the crossing. The scans were sampled at 0.32× for these bulk measurements. They give a measure of visible color carry. They do not identify the quantity sheltered on individual hairs. [Paired scores, balances and prefix hashes](evidence/suspended-coat/loaded-crossings.json)

Four registered filmed flicks gave whole-mark RMS errors of 0.194, 0.217, 0.212 and 0.331 with the revision. The second flick's simulated tail shortened from 37 to 35 image rows. In the fourth, the visible bands still follow each other for much longer than in the film. In a separately registered, later close-up, 10.1% of the fine image-gradient energy lay on the weaker of the two principal axes. A perfectly parallel set of straight grooves would have a value near zero. The previous and revised replays measured 2.05% and 2.04% at the same spatial scale. The lower row shows the later camera image registered to the same native window. The difference survives the improved handling between strokes. Handle pressure and primer relief were unmeasured. These are development comparisons. [Filmed marks, light and heavy charges, smooth and prepared receivers and wet/set controls](evidence/suspended-coat/flicks.json) · [Nic Thurman's demonstration](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4)

![Fourth filmed oil flick alongside the original and revised models. The lower row enlarges the same native window in each view.](evidence/suspended-coat/Filmed-lift.png)

## Material-grid resolution and replay

The straight pull, pressure ramp, turn, depletion, wet crossing and resting ridge ran at three material-grid resolutions. The table gives tagged donor reaching the first and second clean prints after a wet crossing, in native units normalized to the same physical area.

| Material grid | Previous first / second print | Recommended first / second print |
| --- | ---: | ---: |
| 1× | 24.21 / 11.64 | 24.21 / 11.64 |
| 2× | 25.47 / 12.31 | 25.46 / 12.31 |
| 4× | 25.95 / 12.65 | 25.95 / 12.65 |

The revised 4× prints carried 7.2% and 8.7% more donor than at 1×. The remaining scale dependence limits comparisons of pickup at different grid pitches. The wiped, absent and set donor controls produced zero on both prints at all three scales. Across both versions the largest absolute balance errors were 0.00109 native units of paint and 0.00109 of tagged donor.

On this arm64 host, strict replay reproduced every stored pixel of the archived loaded pull, dry tail and wet crossing. Aging the stationary blue-under-red stack in one or sixty updates produced the same visible RGB and remaining mobile paint. [Version, compiler, decoded pixel comparisons and ordered aging](evidence/suspended-coat/verification.json)

## Operating the brush and measuring the next improvement

New paintings started with `python3 paint.py serve my-oil.sqlite --oil` save the revised contact rule. A journal created from the preceding oil starter also reopens with `--oil` and retains its saved configuration. To test passive redistribution, set `bundle_contact` to `{"drive":"previous_contact","rest_seconds":0.25}` in a separate study. Compare a quick lift and a delayed landing from the same recovered load. The example interval is a sensitivity test.

The next physical comparison should identify when the last liquid bridge to the canvas breaks. At fixed paint charge, image pairs of neighboring hairs from the side and below during withdrawal, followed by a stationary hold and a slow translation with matched clearance and elapsed time. Weigh both clean prints and the wipe, and register the tracks to the measured footprint. Repeating the sequence with a different delay can discriminate continued capillary exchange from a persistent group of hairs arriving together. Comparing relative tip separation along the loaded band can also test why the simulated grooves stay so parallel.

Run `bench/suspended_coat.py` for the airborne coupons and `bench/suspended_coat.py --film MOVIE` for the filmed gestures. `bench/flick_section_crossings.py ARCHIVE --suspended-coat` reproduces the scanned oil scores. Run `bench/flick_section_suite.py SCALE --suspended-coat` at scales 1, 2 and 4 for the A–F gestures. The benchmarks use Python, NumPy, Pillow and the project's native compiler. The film comparison also uses FFmpeg. [1× gestures and artist replay](evidence/suspended-coat/suite-1x.json) · [2× gestures](evidence/suspended-coat/suite-2x.json) · [4× gestures](evidence/suspended-coat/suite-4x.json)
