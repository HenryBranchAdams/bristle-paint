# Where the loaded flat prints during withdrawal

The visible end of a tuft is an ambiguous landmark for steering the simulated handle. Moving the same timed gesture about a quarter brush-width toward the projected shaft improved the three development flicks and a subsequent fourth flick. Most of the gain in deposited film at the photographed body can be reproduced by translating the original material field after the stroke. The fourth mark still has thin parallel tracks through a region where the oil forms a broad, bright band. [Source footage](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4)

![Four native source crops beside distal and shifted replays. The last column maps excess and missing film in the unshifted replay under the assumed optical model.](evidence/flick-registration/Registered-film.png)

## A placement check on a later flick

One synthetic 50-pixel flat follows the visible tip with the same charge, pressure schedule, speed, horizontal ferrule, ground and lighting in each placement pair. We tested offsets of zero, a quarter and half a width toward the held shaft, and a quarter away on the three earlier marks. We then fixed zero and a quarter toward the shaft for the first subsequent light-on-grey flick with a visible warm brush. That fourth path lies beside an earlier mark. The before-image mask removes previously painted sites and a two-pixel margin. Its shaft and withdrawal times come from the later frames. Its pressure, charge and physical contact line remain unknown. All four strokes come from one artist and recording. The camera records a warmer, fuller fourth stroke, while the replay uses the first stroke’s paint and starting load. [Frame bounds, gestures, exposures and full scores](evidence/flick-registration/comparison.json)

| Flick | Command shift right/down, px | Body contrast, distal → shifted | Filmed body contrast | Whole-region contrast RMS, distal → shifted | Broken tail in px, distal → shifted / film |
| --- | --- | ---: | ---: | ---: | --- |
| 1 | 9 / 9 | .531 → .667 | .884 | .257 → .189 | 26 → 25 / 44 |
| 2 | 8 / 10 | .293 → .406 | .852 | .293 → .238 | 44 → 44 / 51 |
| 3 | 7 / 10 | .430 → .555 | .875 | .276 → .209 | 43 → 45 / 59 |
| 4, subsequent comparison | 8 / 9 | .277 → .429 | 1.025 | .468 → .402 | 34 → 26 / 22 |

Contrast is measured along each mark’s observed ground-to-paint RGB direction. One unit represents the sampled body color for that mark. To test placement separately from volume, we also moved the original thickness map by exactly the commanded integer offset and scored it against the conditional green-channel film target. On flick 4, credited paint rose from 13.25 to 18.82 native volume units in the actual replay. Translating the existing map predicted 18.82. The brush left 71.86 and 71.36 units on the canvas, respectively. In the other three marks the translated-map and rerendered credit differed by up to 0.51 units. These placements remain reference-specific assumptions. [Optical target and units](Filmed-paths.md#does-the-loaded-body-need-more-paint)

## What the brush leaves as it passes

We recorded each body pixel's last sighting of the orange tuft and required two subsequent exposures without it. The first clear exposure supplies a camera observation. Motion blur, shadow and the concealed contact line limit its interpretation. At the central threshold the fourth flick supplied observations on 5,611 of 6,585 body pixels. Their mean contrast was 1.027 at reveal and 1.012 in the finished frame. Across the three color thresholds the reveal means ranged from 1.021 to 1.027. We paired those exposures with the simulated paint already present at each location. If a redundant pose was removed, the benchmark uses the most recent simulated state before exposure and records the time bracket.

On those witnessed fourth-flick sites the conditional target was 33.06 volume units. At reveal, the distal and shifted replays already met 11.98 and 17.54 units at the right sites. Their final credits were 12.82 and 18.27. Across the entire fourth body, directly printed sites accounted for 21.78 of the shifted replay’s remaining 23.10-unit shortfall. During withdrawal, the simulated peeling film supplied 4.71 units to sites that finished short, compared with 0.53 from tip deposits there. The moving brush reached most of the deficient area. The camera-to-depth comparison remains conditional on a diffuse film law and its assumed absolute scale.

## Test of paint supply at the end of the press

A diagnostic fork moved a finite dose on each hair from the belly to either its tip or its exterior, just before the withdrawal interval. Both destinations used the same per-hair dose, bounded by the smaller free space and by a quarter of exterior capacity. Each fork starts from identical paint fields and bristle inventories. The control observes the same checkpoint. The temporary kernel matches the public engine on direct transfers, film credit, whole-stroke contrast, canvas volume and both receiver deposits in every control. Paint and tagged pigment balances closed within 0.00031 native volume units across the trials.

![Corresponding body crops from the oil footage, original brush, tip intervention and exterior intervention. Each native pixel is shown twice in each direction.](evidence/flick-registration/Withdrawal-stock.png)

| Fourth flick, same placement | Moved within brush | Net paint on canvas | Mean body contrast | First / second receiver deposit |
| --- | ---: | ---: | ---: | ---: |
| Original | 0 | 71.36 | .429 | 99.76 / 90.92 |
| Belly to tips | 57.06 | 72.41 | .431 | 101.61 / 91.20 |
| Belly to exteriors | 57.06 | 75.20 | .433 | 106.90 / 90.88 |

The exterior intervention added 3.50 units inside the fourth photographed body but raised its position-specific credit by only 0.09. The initial charge was ample for this intervention. We kept the recommended recovery, feed, optics and support settings. Next compare the local thickness deposited by a translating flat at fixed normal load with the thickness deposited while that load falls. Register the wet footprint and measure film on both sides of the separating brush. Run a known-thickness two-backing drawdown with the same paint and two clean receiver prints. Together these constrain contact area, the volume split at release and the brightness produced by that volume. [Prepared-ground comparisons](Prepared-canvas.md) · [Diagnostic kernel](../../bench/withdrawal_stock.cpp)

## Move a stroke and replay its consequences

`move-stroke` takes signed horizontal and vertical distances in the selected brush’s nominal widths. Positive values move right and down. It translates every original handle position including hover and later touchdown within that action. Time, pressure, rotation, optional lean and all subsequent commands retain their journal values. Replaying recomputes brush inventory and wet exchange at the new positions. The fourth flick uses a width of 50 pixels, so the tested (8, 9) pixel displacement is (0.16, 0.18) widths.

```sh
python3 bench/flick_registration.py --mark 4 --export /tmp/distal.json
python3 paint.py move-stroke /tmp/distal.json /tmp/shifted.json --at 2 --by-widths .16 .18
python3 paint.py render /tmp/shifted.json /tmp/shifted-flick.png --at 2
python3 paint.py render /tmp/shifted.json /tmp/shifted-and-prints.png
```

The export uses the saved gesture and embeds the prepared support. It runs with the benchmark Python environment. To rebuild the material and frame comparison, run `python3 bench/flick_registration.py /path/to/thurman.mp4` in that environment with FFmpeg. The benchmark verifies the movie digest. [Benchmark and export](../../bench/flick_registration.py)

For a wet edit on the artist setup, move action 5 by (0.75, 0.25) widths. Net donor pickup rose from 33.65 to 41.20 native units. Donor released on the subsequent prints changed from 20.51 / 7.49 to 20.53 / 9.41. The regression checks the read-only journal preview, a fork just before the crossing, each receiver’s donor inventory against direct replay, and the reopened painting. [Regression receipt](evidence/flick-registration/regression.json)
