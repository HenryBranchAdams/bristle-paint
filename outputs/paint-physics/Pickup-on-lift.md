# Where the blue goes during a moving lift

The extra pickup came chiefly from how much blue a bristle took on each visit to an already visited site. In the 33 ms of interest, the starter collected **0.689** native units of blue on the prepared ground. The travel-dependent recovery trial collected **10.479**. It made fewer positive blue transfers (9,399 versus 9,642) across fewer sites (2,231 versus 2,370). The crossing began with the same loaded red flat and the same blue donor field in both runs. [Previous fixed-donor experiment](Linen-and-pickup.md)

## Repeated visits and the transfer rule

For each paint cell we counted positive blue-transfer events and summed their blue volume. One event is one successful bristle-to-cell pickup record at the solver’s sampling rate. A bristle that remains in contact can produce many events. In the half-open interval from 496 to 529 ms, with pressure falling from 0.55 to 0.23, 2,112 sites contributed to both runs. We decomposed the change at those sites into changes in event count and changes in average amount per event, averaging the two possible orders of attribution. The contributions sum to the gross change, including sites found only in one run.

| Contribution to extra blue, native volume | Prepared, standard travel step | Prepared, half travel step | Smooth, standard travel step |
| --- | ---: | ---: | ---: |
| More or fewer transfers at shared sites | +0.159 | +0.271 | +0.356 |
| More or less blue per transfer at shared sites | +9.212 | +8.802 | +9.747 |
| Sites unique to the trial | +0.439 | +0.353 | +0.491 |
| Sites unique to the starter | −0.021 | −0.018 | −0.024 |
| **Net increase** | **+9.789** | **+9.408** | **+10.569** |

The model uses a release factor in two local calculations. One controls how strongly a hair grips the mobile paint. The other controls how much wet film it intercepts as it slides. The larger of their predicted draws can act, subject to reachable paint and brush capacity. The travel rule changes these coefficients as well as the path of each hair. To separate them, a second history reads the same handle samples and supplies the release factor to either or both pickup calculations. Actual hair geometry, deposit, contact and displacement still follow the primary rule. A change in pickup can affect the brush’s later inventory and motion.

| Rule used in the prepared crossing | Blue taken during 33 ms | Blue on brush at lift | Blue on first / second clean print |
| --- | ---: | ---: | ---: |
| Starter | 0.689 | 0.770 | 0.483 / 0.190 |
| Travel recovery throughout | 10.479 | 13.395 | 8.220 / 3.307 |
| Travel motion, starter grip only | 2.295 | 2.783 | 1.85 / 0.66 |
| Travel motion, starter sliding-film term only | 10.479 | 13.395 | 8.22 / 3.31 |
| Travel motion, both starter pickup terms | 0.692 | 0.727 | 0.47 / 0.18 |
| Starter motion, both travel pickup terms | 10.743 | 15.069 | 8.94 / 3.59 |

In the full travel trial, 10.10 of the 10.48 units came through bristles classed as touching the firm surface. The rest came through bristles immersed only in the mobile layer. None came from a detached, stretched bridge. Swapping the pickup terms in the reverse direction also moved the increase to the starter motion. Those interventions identify the coefficients responsible for this numerical result. A force or brush-weight measurement is still needed to decide which value is closer to real oil. All four set controls gave zero blue, including both prints. [Events, per-site decomposition and refinement](evidence/pickup-on-lift/visits.json) · [Kernel interventions and ledger checks](../../bench/pickup_on_lift.py)

![Matched loaded crossings on smooth and prepared ground under the starter, the travel experiment and the trial with both starter pickup terms.](evidence/pickup-on-lift/Crossing.png)

## Does the longer tail survive?

Yes, on the loaded filmed flick. Using the original pickup terms gave the same **34-pixel** broken tail as the travel trial. The starter gave 18 pixels and the filmed mark gave 44. Median track widths were 3, 10 and 5 pixels respectively. On the light flick the trial still had no broad body at the fixed contrast threshold, and one visible-width error increased from 11.6 to 13.9 pixels. These two charges replay the same estimate of a filmed gesture whose load and force were unmeasured. [Filmed oil and scoring method](Flick-body.md)

![Light and loaded flicks at native size with enlarged tracks.](evidence/pickup-on-lift/Lift.png)

Across the normal artist sequence, a fresh-over-set crossing put 11.15 and 3.46 units of blue on its two clean landings with the starter. Applying travel recovery with the original pickup terms throughout produced 10.47 and 2.90. On a lightly loaded red crossing the prints instead rose from 8.03 and 5.82 to 8.75 and 6.62. Neighboring active tip disks overlapped for 80–81% of pair time in the starter and about 80% in the trial. On the long straight pressure pulse, the next two paint deposits still fell from 32.62 and 29.46 units to 22.55 and 19.68. Separating pickup therefore fixes the large local increase while leaving a consequential difference in how a single load lasts. The recommended oil setup retains the starter dynamics. [Whole sequences, inventories, contact overlap and two clean prints](evidence/pickup-on-lift/sequences.json)

## An independent overpainting observation

Wang and colleagues show six robot-made target strokes over previously painted canvas in Fig. 6. Their setup used a perpendicular size 8 synthetic round brush on canvas board. In the middle left target, orange crosses from a light area into green underpaint. Two 28 × 18 pixel patches in the published figure give a mean shift of **(−9.0, +5.5, +5.0)** in 8-bit RGB. The adjacent published change mask includes both orange windows and excludes the green and bare control windows. The signs persist through all nine translations of the two sampling windows by up to four pixels per axis. The adjacent green is darker than the bare ground in all three channels. In the engine’s diffuse optical model, putting exactly the same film over that darker backing can only lower or preserve each channel. Changing the backing alone cannot explain this comparison under that assumption. Local film thickness, pigment carried by the brush, variation in the underlying color and lighting remain possible contributors. [Authors’ Fig. 6](https://impasto-robopainting.github.io/media/figures/overlaid_strokes.png) · [Robot, acquisition and conditions](https://arxiv.org/html/2603.29315v1)

![Sampled mean orange and crossing colors from the published photograph and three simulated controls.](evidence/pickup-on-lift/Overlaid-color.png)

A 46-pixel simulated flat on the prepared proxy crossed two green strokes made from a single load. We sampled the same two windows after painting toward and away from the green. The pose, scale and charge are assumptions. Sampled photographic colors supply the proxy’s paint and ground colors. Moving toward fresh green reproduced the signs but gave **(−9.7, +16.8, +12.1)**. Moving toward set green also reproduced the signs, **(−12.4, +4.4, +0.6)**, with zero green pickup. In that set case the mean orange depth fell from 20.3 to 14.2 modeled µm between windows. Reversing the stroke over fresh green reversed the green and blue shifts. Each crossing continued onto two clean sites. Both pickup rules produced nearly the same shifts in these windows. This published color comparison cannot establish donor mass, travel direction or wetness for the flat. [Sampling boxes, raw means, volumes and directions](evidence/pickup-on-lift/robot-oil.json) · [Reproduction from the original figure](../../bench/overlaid_oil.py)

## Edit the speed of one part of the stroke

A saved gesture or a proposed journal stroke now accepts a speed edit. The requested interval is in milliseconds on the original stroke clock. A speed of 0.5 stretches it to twice its duration. Positions, pressure, roll and lean follow their original interpolation, including across an angle wrap or a stationary press. Later poses shift by the duration difference. Paint flow, aging and brush supply experience the edited elapsed time.

```sh
python3 paint.py retime outputs/paint-physics/evidence/pickup-on-lift/flick-crossing.json slower.json --at 5 --start-ms 496 --end-ms 529 --speed 0.5
python3 paint.py render slower.json crossing-and-prints.png
```

In a live journal, send an object with `op` set to `retime`, the original `stroke`, `start_ms`, `end_ms` and `speed`. The reply contains the revised stroke, new interval end and new stroke duration. Submit that stroke on a fork at the preceding revision to compare it with the original. [Saved oil crossing and both receiving strokes](evidence/pickup-on-lift/flick-crossing.json)

At the same positions in the prepared crossing, taking 66, 33 or 16.5 ms through the original 33 ms interval produced **0.677, 0.689 and 0.692** native units of gross blue pickup with the starter. With travel recovery applied to motion and pickup, those values were **10.363, 10.479 and 10.441**. With travel motion and original pickup they were **0.693, 0.692 and 0.691**. Every speed fork within a given model and sampling shared the same paint and bristle-state hash at the start of the edit. Halving the movement step preserved the separation. Changing speed alone over this range does little to resolve which model represents the real crossing. [Speed controls and pigment ledgers](evidence/pickup-on-lift/visits.json) · [Direct and forked public replay](evidence/pickup-on-lift/public-replay.json)

Changing pressure at one position produced a larger signal. At the midpoint of the same 33 ms, the command normally passes through pressure 0.39. Early and late releases substituted 0.29 and 0.49, keeping the interval endpoints, travel, total duration and incoming paint fixed. In the starter, **0.550 → 0.811** native units of blue transferred within the interval, and the next two prints rose from **0.400 / 0.158** to **0.553 / 0.219**. With travel motion and both original pickup terms the interval spanned **0.551 → 0.831**. With travel recovery throughout it spanned **8.666 → 11.293**. Halving the movement step preserved that ordering. Across all 68 crossing, speed and pressure cases the largest recorded paint or pigment ledger error was 0.000394 native units. The public speed edit reproduced the half-speed brush inventory and both landings, and its fork reproduced the final image. [Recorded controls](evidence/pickup-on-lift/visits.json) · [Strict regression and build](evidence/pickup-on-lift/regression.json)

**Next comparison.** At fixed load, record the active wetted footprint and tagged donor displaced, collected, and redeposited through an earlier and later release on paired coupons. Measure normal force and both brush weights independently. The pressure sweep now supplies predictions in native units for each response. A physical pressure history and pickup scale would let those predictions discriminate between them. An independent engineering check is to overlay the per-contact pickup on the actual exposed wet film height and outer-coat capacity during reversal, when the loaded tip first crosses its own fresh trail. [Controlled capture](Registered-capture.md)
