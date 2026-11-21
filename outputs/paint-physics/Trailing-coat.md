# What reaches the canvas as a flat oil brush lifts

Concentrating the same exterior paint on the three longest bristles increased deposition near the end of a light flick by 64%. It extended the visible mark by only two pixels. A second experiment let the oil coating the side of a bristle leave a narrower track as contact eased. Individual tracks became visible, but they were too straight, the broad passage remained too transparent, and the brush carried less donor color to its next two prints. The artist setup continues to use its existing release model. [Artist setup](../../studies/artist-oil.json) · [Replay the selectively loaded brush](../../studies/prepared-trailing-load.json)

## Follow one load through three strokes

The 23 modeled hairs have different tip heights. Public ranged loads reproduced each hair’s original tip and belly paint, then moved 48.19 of the 57.99 exterior units onto either the three longest or the three shortest hairs in the light brush. All three variants started with 386.58 units. A passive tag identifies the paint originally on the exterior. The path, pigment, pressure, ground, lighting and seed stayed fixed within each comparison. Each flick was followed by two clean landings from the same charge. [Load allocations, transfer routes and print ledgers](evidence/flick-loading/loads.json)

| Light flick on smooth ground | Original distribution | Three longest | Three shortest |
| --- | ---: | ---: | ---: |
| Paint deposited in rows 113–132, native volume | 0.0337 | 0.0553 | 0.0150 |
| Initially exterior paint in those deposits | 0.0138 | 0.0386 | <0.0001 |
| Last visible row, at 10% of each mark’s body contrast | 112 | 114 | 109 |
| Net paint on the first clean print | 19.83 | 18.66 | 17.56 |
| Net paint on the second clean print | 16.72 | 13.34 | 15.72 |

With the paint concentrated on the longest hairs, those hairs still held 25.72 exterior units at 529 ms. Supply alone leaves the faint ending unexplained. The prepared-canvas version is a standalone 49-action artist journal. Its first 46 public actions prepare the brush. Revision 47 is the flick, and the last two actions print from that load. The public renderer reproduced the benchmark’s native flick crop pixel for pixel and returned the same final brush inventory. [Replay receipt](evidence/flick-loading/public-replay.json)

```sh
python3 paint.py render studies/prepared-trailing-load.json flick.png --at 47
python3 paint.py render studies/prepared-trailing-load.json flick-and-prints.png
```

## What the film actually resolves

The first filmed mark shows a broad body breaking into irregular tracks. A count of three dark pixels anywhere on a scanline can misidentify three narrow scratches as part of that body. The second measurement requires 13 contiguous pixels at 60% of the photographed body contrast. A faint row requires three pixels above 10%. Resolved tracks contain at least two adjacent faint pixels. The first flick has 44 pixels between the broad end and faint end, with a mean of 2.84 tracks per qualifying row. Two neighboring filmed flicks gave 51 and 59 pixels, with 3.00 and 3.75 tracks. The figures are native image pixels. The extra strokes show the range within one filmed session. They have different gestures, and the film supplies no force, wet height, charge, or measured ground. The data include threshold sensitivity, nearby frame times, and pre-stroke noise checks. [Nic Thurman’s natural-bristle demonstration](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4) · [Measurement windows and sensitivity](evidence/flick-loading/film-marks.json) · [Three native film details](evidence/flick-loading/Film-marks.png)

## What a grazing bristle can release

The experimental kernel estimates a coating depth from each hair’s finite exterior volume and the length of shaft that volume wets. It computes the circular segment of oil swept below the tangent to the bare shaft. Half the swept volume is offered to the surface, subject to the local gap and available oil. The wetted lengths of one brush width and one quarter width, the cylindrical geometry and the half share are modeling assumptions. Each fork starts with identical brush and canvas material at 529 ms. Only the last 33 ms use the alternative kernel, and both clean prints resume normal operation. Seventy-two isolated trials cover grid pitch, one or two overlapping hairs, gap and movement sampling. The one-hair transfer at zero gap agreed with independent area quadrature within 0.1% at each tested pitch. Beyond the modeled film depth it deposited zero. [Geometry controls](evidence/flick-loading/grazing-controls.json) · [Forks, transfer and material fields](evidence/flick-loading/grazing.json)

![Two oil flick loads with paint concentrated on three long hairs, beside the filmed mark, with enlarged ends](evidence/flick-loading/Grazing.png)

On the heavier, normally distributed charge, the quarter-width trial moved the broad-to-faint distance from 18 to 22 pixels and the mean number of tracks from 1.22 to 2.18. Median contiguous track width fell from 35 to 3 pixels, compared with 5 in the film. On the light, concentrated charge, only 2 of 606 paint-bearing sites in the fixed terminal window were visible against the ground before the trial. With the narrow release, 73 of 613 were visible. The broad body still ended 24 pixels upstream of the filmed body. The new tracks also look straighter and more evenly spaced than the photographed tracks. Refining movement sampling fourfold raised the flank deposit in that window from 0.476 to 0.584 native units.

Applying the quarter-width trial throughout six previously examined oil strokes recovered the same 36 of 1,127 photographed dark sites at light load. Mean absolute contrast error fell from 0.1784 to 0.1771. At heavier load the same 116 sites matched and error rose from 0.1685 to 0.1686. On the prepared wet crossing the original release carried 33.65 blue units and printed 20.51 and 7.51. The quarter-width release carried 29.91 and printed 18.95 and 6.31. The longer wet length delivered 20.71 and 7.52. All crossing and print ledgers closed within 0.003 native units. The shape of a single flick does not select a wetted length or a release fraction for the artist brush. [Six scanned endings](evidence/flick-loading/oil-2/Oil-endings.png) · [Whole marks](evidence/flick-loading/oil-2/Oil-pulls.png) · [Crossing and two-print ledgers](evidence/flick-loading/crossing.json)

## A flick on the evolving surface

This comparison uses the current artist kernel on a smooth control and on its prepared-cotton proxy. Each pair uses the same flat, paint, charge, gesture and light. The last two columns cross an earlier blue mark made on each support. Resting flow is disabled in this comparison so each wet/set pair starts with the same height profile. The donor is wiped from the brush before loading red. At the end of the red flick the measurements include brush inventory, tagged blue, actual material gaps, local paint depth, height and response to two neutral backings. Each inset enlarges the same fixed section of the tail twice. [All eight replays and registered regions](evidence/flick-loading/flick-surfaces.json)

![Loaded and light flicks, followed by separate wet and set crossings, on a smooth control and the prepared proxy](evidence/flick-loading/Flick-surfaces.png)

| Prepared proxy | Red brush load before → total paint after | Bare sites in tail patch | Backing contrast remaining in tail patch |
| --- | ---: | ---: | ---: |
| Loaded on bare ground | 1,662.30 → 1,582.70 | 0.3% | 96.7% |
| Light on bare ground | 386.58 → 350.47 | 26.0% | 98.5% |
| Loaded over wet blue | 1,662.30 → 1,583.16 | 0.0% | 69.0% |
| Loaded over set blue | 1,662.30 → 1,579.94 | 0.0% | 69.4% |

The tail patch includes the narrowing edge. Nearly all of the loaded tail held paint even where it looked close to bare. The *crossing* patch showed the other extreme. Over wet blue, 99.0% of its sites suppressed at least 95% of backing contrast, yet final height still correlated with ground height at 0.84 on those obscuring sites. The wet and set stripes began with the same 54.22 µm height span in that patch. The red brush carried 0.77 units of blue from the wet stripe and zero from the set stripe. All thicknesses and height spans here describe the simulation. The prepared relief includes assumed primer fill and fine tooth.

**Next question.** How much paint is already transferred by the pressed tuft before its first sideways movement? Compare a stationary loaded impression, a moving flick from the same press, and their residual brush loads on smooth and documented primed coupons. Register the pressed footprint and crossing height before lift. This separates formation of the broad body from the final narrow tracks. A later native-detail frame can show where a track breaks, while a weighed print and registered wet profile can establish how much oil moved. [Working-surface roadmap](Roadmap.md#the-prepared-canvas-is-part-of-the-contact-model)

## Reproduction

Run from the repository root with the benchmark Python environment, FFmpeg, the author’s video and the original RealBrush archive. The video digest is checked on entry. The surface comparison only needs the project’s checked-in data. The strict regression passed on Apple arm64, including zero decoded-pixel differences on the three archived controls and the one-step versus 60-step aging check.

```sh
python bench/flick_loading.py /path/to/thurman.mp4 --export-study /tmp/prepared-trailing-load.json
python bench/flick_tracks.py /path/to/thurman.mp4
python bench/grazing_coat.py /path/to/thurman.mp4
python bench/grazing_replay.py /path/to/RealBrush.zip
python bench/flick_surface.py
python3 paint.py regress --strict-reference
```
