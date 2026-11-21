# Where the flat leaves its paint when pressure falls

Starting the pressure release three brush widths before liftoff gave the light pull a faint ending on both supports. On prepared ground, it also moved the center of deposition from the peeling film **4.49 mm earlier** and spent **26.32 more native volume units** from the same load. Turning the flat through 90° in the canvas plane over the last brush width made a narrower, angled finish and left slightly more paint for the next two strokes. These are edits an artist can make with the recommended engine.

![Three forks from one load, with whole marks, enlarged endings and the next two clean prints](evidence/lift-supply/Gesture-edits.png)

| Light pull on prepared ground | Depth in ending, native units | Bare area in ending | Paint on brush at lift | First clean print | Second clean print |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 0.141 | 0.6% | 403.45 | 16.93 | 15.53 |
| Earlier pressure release | 0.0013 | 62.1% | 377.13 | 16.31 | 14.19 |
| Turn toward edge | 0.108 | 3.3% | 409.35 | 17.79 | 15.65 |

All three start with the same 20% charge on the 3 mm flat and follow the same 550 ms handle path. The two receiving areas had zero paint at all exchange sites before their respective landings. A single journal was forked immediately after loading. The public CLI reproduced each fork, including its paint supply readout and final image. Rotation here controls the in-plane orientation of the ferrule. The setup does not measure an out-of-plane roll. [Replay verification](evidence/lift-supply/public-replay.json) · [Contact histories, source volumes and clean prints](evidence/lift-supply/coupons.json)

## What supplies the rounded ending?

The broad film under the lifting hairs printed **23.85** units during the original prepared-canvas pull. **21.02 came from the tips and 2.84 from exterior coatings.** All 28 hairs contributed to that film in the ending columns. Across those columns, the total direct deposit included 8.68 units from the peeling film, 3.79 from liquid bridges attached to the ground, 1.62 from paint between hairs, and 0.79 through ordinary tip contact. Material displaced sideways by the brush can also enter or leave the region. The depth and optical measurements use its central 1.5 × 2.6 mm swath.

Withholding the peeling film reduced mean ending depth from 0.141 to 0.095. Withholding only the attached bridges reduced it to 0.104. In both experiments, withheld stock remained on the hairs and could print elsewhere. For example, omitting the peeling film increased the deposit between hairs in the ending columns from 1.62 to 3.95. The corresponding smooth-surface forks showed the same ordering. [Matched whole pulls and native ending details](evidence/lift-supply/Endings.png)

An experimental feed rule lets ordinary tip contact and the peeling film share the same swept-volume allowance from each hair tip. Each receives a share proportional to its nominal demand. An exterior coating can still transfer separately. On the light prepared coupon the tip contribution to the peeling film fell from 21.02 to 2.65, and mean ending depth fell 25%. The terminal patch still covered more than 99% of the sampled area. This mechanism alone leaves a broad patch. Fourfold finer pose and tip stepping increased the original ending depth to 0.158 and the shared-feed value to 0.116. Doubling the release duration at the same spatial path increased those depths to 0.155 and 0.121.

The shared-feed brush left the first stroke holding **415.70** units. With the experimental rule active on both landings it printed **12.82 and 11.18**. Switching only the two clean landings to the existing rule printed **18.28 and 16.00** from that same brush state. The extra inventory is real, but the rule also restricts later release. The largest total-paint or donor balance residual in the coupon and gesture arms was 0.00027 native units. [Transfer and common-receiver checks](evidence/lift-supply/coupons.json)

## Numerical and physical evidence

A single uniformly charged tip travelled thirty native length units over level ground with fixed contact and peeling, using swept area integration. Without replenishment, the specified groove-feed law allows at most 0.49146 units from an initial charge of 1.2. At 50 µm pitch and 0.195-unit movement steps the starter expended the entire 1.2 through its available routes. Sharing the tip feed deposited 0.41668. The shared rule respected the bound for one or two superposed tips, both travel directions, three material pitches and three movement spacings. This verifies the proposed supply assumption. A previously formed liquid bridge can have its own accessible volume. [All 72 isolated cases](evidence/lift-supply/sampling.json)

Six individual RealBrush oil scans test the change in another setting. The plate uses native 128 × 128 source crops, an estimated handle path and 1.28 simulation pixels per source-sheet pixel. The scoring region is the last quarter brush width, registered to each original scan. The frozen trials used 0.20 and 0.86 charges with the same reconstructed path, pressure and ground in each pair. These six marks have been used in development. The scans do not identify actual load, pressure or time of detachment. [Authors’ dataset and acquisition paper](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php)

![Two whole oil pulls at matched display scale, with the light-load replays of their inferred gestures](evidence/lift-supply/Oil-pulls.png)

The whole marks expose a larger discrepancy than the two feed settings. Regular oil 21 has a continuous dark body across much of its width. Both replays separate into parallel tracks through its middle. On thick oil 09 the scanned turn retains strongly asymmetric dark bands, while the simulated fan produces a broader set of similar-width arcs. The scanned shapes constrain the visible result even where the original brush motion remains uncertain.

![Six registered real oil endings beside the nominal and shared-feed light replays](evidence/lift-supply/Oil-endings.png)

On three regular oils at the lighter charge, the starter reproduced 36 of 1,049 observed dark sites. The shared-feed trial reproduced 15. Mean absolute normalized contrast error rose from 0.215 to 0.217, weighting each mark equally. At the heavier charge the corresponding dark-site counts were 116 and 101. On three thick oils both models missed all 78 observed dark sites at both charges. The source volumes help diagnose the dense synthetic coupon, but suppressing the sheet weakens already faint registered oil tracks. The shared-feed rule remains a benchmark experiment. [Per-mark counts, contrast error and charge](evidence/lift-supply/oils.json)

The next comparison should resolve **which hairs remain connected to each other and the ground**, and how much paint is in those connections at the start of unloading. Start with a backlit pair of hairs, a measured exterior volume and a fixed separation. Vary separation at the same charge, then charge at the same separation. Record connected width, breakup time, final deposit and paint retained for the next touch. Gravity-fed nylon pairs provide an independent example of backlighting and tracking bridges as fiber spacing changes. Thin-film experiments also show that a growing bridge can draw down the film locally. Both studies use simpler liquids and geometries than a loaded flat. Transfer the measurement method to the documented oil and primed coupon before assigning brush parameters. [Moving-fiber experiment](https://doi.org/10.1017/jfm.2024.794) · [Oil-film profiles near a bridge](https://doi.org/10.1063/5.0267643)

## Replay and inspect

The artist engine reports `last_stroke.peeling_sheet_sources` in native volume units on a render or journal observation. Its exterior, tip and belly fields measure transfers through the peeling film. `interhair_film_deposited` and `release_bead_deposited` report the other liquid routes. The sum of the three source fields plus the interhair film agrees with `lift_film_deposited` to roundoff. Three isolated store controls check channel identity. The preceding artist journal also forked with zero decoded pixel differences. [Native checks and reference renders](evidence/lift-supply/verification.json) · [Previous journal](evidence/lift-supply/previous.json)

From the repository root, use the benchmark Python environment with NumPy and Pillow. The first command writes three standalone studies with the support embedded and verifies their public forks. Each study includes the subsequent two landings.

```sh
python3 bench/lift_gesture_replay.py /tmp/bristle-lift-edits
python3 paint.py render /tmp/bristle-lift-edits/turn-onto-edge.json /tmp/turn.png --at 2
python3 bench/lift_supply.py
python3 bench/lift_supply_sampling.py
python3 bench/lift_supply_oils.py /path/to/RealBrush.zip
python3 paint.py regress --strict-reference
```
