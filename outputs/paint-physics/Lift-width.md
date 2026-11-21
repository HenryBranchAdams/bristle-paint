# Where the last paint lands

The simulated light flat lays down most of its broad film **while the hairs are still pressed into the paint**. On the prepared pull, 23.85 native volume units came through the moving film. Only 0.066 units came from hairs whose predicted centers had cleared the free surface. The separate contact lines pinned to the ground deposited 3.81 units, including 0.87 after their anchor hairs cleared the surface. Narrowing the film on each moving hair left the dense ending in place. The recommended oil configuration keeps its current release model.

## A filmed natural-bristle flick

![Native detail of Thurman’s first mark, with the reconstructed gesture at two simulated charges](evidence/lift-width/Filmed-lift.png)

In Nic Thurman’s demonstration, a flat-faced natural brush holds briefly on the gray mixing surface and travels down and left. A light, nearly solid patch breaks into several long, separated tracks. At 5.40 s the faint tracks extend **39 source pixels** past the stronger color. The starter’s corresponding distances were **13 pixels at 20% charge and 12 pixels at 86%**. Narrowing each moving hair’s film gave 11 and 17 pixels. The loaded trial gives a longer tail. The actual mark still has a denser body and fewer, more distinct terminal tracks. [Artist’s footage](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4) · [Artist’s account of the brush](https://www.kitschmeister.com/post/how-to-get-different-textures-with-oil-paint)

The comparison uses a 200 × 160 native crop of the 720 × 1280 recording, with a nominal 50-pixel simulated flat. The visible tuft supplied approximate positions and travel times. The simulated pressure, load, support height and ferrule angle are assumptions. The recording provides no force, physical scale or depth measurements. A frame before contact supplies the bare RGB at each site. The scoring direction runs from the local gray ground toward the sampled body color. The tail distance counts rows between the last three-pixel detections at 60% and 10% of each mark’s own 95th-percentile contrast. The film gave 39 pixels at 5.20 and 5.40 s and 26 at 5.00 s. Requiring five visible pixels gave 29 and 40 pixels in the two later frames. These are observations of an appearance that changes with threshold and frame. This example served as a development comparison. [Source checksum, estimated gesture and threshold sensitivity](evidence/lift-width/filmed.json)

## Which mechanism makes the synthetic ending?

The same 3 mm flat made a 550 ms pull on the smooth and prepared panels. All 28 simulated hairs contributed to the broad moving film in each of the first four intervals of the prepared light release. From 457 to 488 ms, 90% of the moving-film volume spanned 3.00 mm across the stroke. In the last interval, 519–550 ms, 12 hairs contributed and that span fell to 1.60 mm. Over that last interval the moving film supplied only 0.26 units, while pinned contacts supplied 0.87. The positive-gap classification uses the model’s predicted hair center and local free surface before that pose exchanges paint. A negative value measures the indentation implied by the contact model. The reported micrometers depend on the starter’s assumed pressure and paint-depth scales.

| Prepared light pull | Moving film | Pinned contacts |
| --- | ---: | ---: |
| Volume-weighted mean deposit time | 462.2 ms | 511.1 ms |
| Last positive deposit | 539.0 ms | 544.5 ms |
| Last positive deposit with fourfold finer movement steps | 545.5 ms | 538.1 ms |
| Volume deposited at a positive center clearance | 0.066 | 0.866 |
| Volume deposited on modeled contact-line breakup | — | 0.612 |

The order of the very last deposits **reversed** with finer sampling. The mean times retained their order at 463.3 and 506.4 ms. Use a mass-weighted time and a last-transfer observation together when comparing a gesture with high-speed footage. Shared feet can take paint from neighbors. Their reported clearance belongs to the hair anchoring the foot.

The experimental footprint uses one hair radius as the transverse half-width of its moving film and keeps its tangential length and requested dose. Narrowing the footprint can also increase the modeled depth available to span a gap. Four replays independently vary where the dose prints and which area is used to calculate that depth. Changing both left the prepared light ending at 0.142 mean depth against 0.141 for the starter. It reproduced 28 of 1,049 dark sites in three regular-oil scan endings at light charge, down from 36. At the heavier charge it reproduced 118, up from 116. Both versions missed all 78 dark sites in three thick-oil endings. These scans have been inspected in earlier development. [Matched whole strokes and magnified details](evidence/lift-width/Pulls.png) · [Two whole scanned oils](evidence/lift-width/Oil-pulls.png) · [Six native oil endings](evidence/lift-width/Oil-endings.png) · [Scores](evidence/lift-width/oils.json)

A separate isolated calculation verifies the width intervention. An elliptical footprint with profile proportional to the square of one minus the normalized squared radius has transverse RMS width equal to its transverse semiaxis divided by √8. One hair and two superposed hairs delivered the prescribed dose across four pitches, two subpixel positions, three directions and three sweep settings. At the finest pitch, one unswept footprint measured 0.863 length units RMS against 0.863 expected. The narrowed footprint measured 0.096 against 0.088 expected when sampled at cell centers. Volume and width have different sampling errors. The 24 full-brush three-stroke runs had maximum paint or pigment ledger residual 0.000294 units. All six archived starter comparisons reproduced the first image and both clean-print amounts. [288 isolated checks](evidence/lift-width/patches.json) · [Timed contacts, ending depths and ledgers](evidence/lift-width/release.json)

## What an artist can change

![The same loaded flat stopped, carried half as far or carried the full distance while releasing pressure](evidence/lift-width/Lift-travel.png)

Keeping the pressure curve fixed while shortening forward travel leaves more color for the next two landings. The table gives native volume units on the light prepared pull. Each fork shares the load, path and pressure through 395 ms. The two subsequent prints have the same gestures and use the remaining charge.

| Travel during pressure release | Moving film | Pinned deposits | Still on brush | First clean print | Second clean print |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 mm | 0.00 | 0.00 | 438.64 | 20.77 | 17.91 |
| 1.35 mm | 11.32 | 4.99 | 418.32 | 18.74 | 16.41 |
| 2.70 mm | 23.85 | 3.81 | 403.45 | 16.93 | 15.53 |

A lift straight up exposes a model limitation. Accumulated sideways travel gates unloading, so the moving-film and pinned-contact routes both deliver zero during this stopped lift on either surface. Other paint-transfer routes remain active. The next test should initialize a wetted contact, separate it vertically at measured speeds, and account for the paint retained on each side and the deposit available on the next touch. He and colleagues provide measured outcomes for separating wetted rod faces. Their geometry and liquids can constrain a component test. Matching an oil-loaded flat needs a side view of the gap, a registered receiving patch and brush weights on the prepared ground. [Stroke inputs and readouts](evidence/lift-width/travel.json) · [Rod experiments](https://doi.org/10.1103/43cy-32wf) · [Authors’ measurements](https://zenodo.org/records/17540934)

The authors’ speed-sweep archive contains 35 normal separations. Using their optical scale and spherical-cap reconstruction, the median fraction on the smaller residue was 26.0% below 5 mm/s (14 trials), 33.6% from 5 to 25 mm/s (9), and 43.2% from 25 to 200 mm/s (12). These bins summarize the published rod experiment. They give the next component test a measured speed response without assigning it to oil paint on primed canvas. [Source rows, reconstructed volumes and speed bins](evidence/lift-width/rod-split.json)

## Replay

The public render and journal observation now include `last_stroke.release_timing` for `peeling_sheet` and `pinned_foot`. Each gives volume, volume-weighted time and last positive transfer time in milliseconds from the start of the gesture. A mapped surface also gives signed mean center clearance and volume deposited at positive center clearance. The pinned-foot entry records volume deposited on the breaking pose. A dry gesture returns zero volume and null times. An unmapped surface has null clearance readouts. A fork reproduced the public measurement, and a journal created by the preceding release replayed with the same revision digest and zero changed RGB pixels. [Public CLI checks](evidence/lift-width/public.json) · [Previous journal](evidence/lift-width/previous.json) · [Regression results](evidence/lift-width/verification.json)

Run from the repository root with the benchmark Python environment and FFmpeg.

```sh
python3 paint.py render studies/artist-oil.json /tmp/oil-flat.png
python3 bench/lift_width.py --archive /path/to/RealBrush.zip
python3 bench/filmed_lift.py /path/to/thurman.mp4
python3 bench/rod_release.py /path/to/data_figures.zip
python3 paint.py regress --strict-reference
```
