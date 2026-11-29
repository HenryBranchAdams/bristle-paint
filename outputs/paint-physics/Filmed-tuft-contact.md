# Which hairs still bear on the surface at lift?

The visible width of Nic Thurman’s natural-bristle brush increased during all four filmed withdrawals. Feeding that change back into the simulated flat widened the separation between the first two endings from 5.0 to 9.4 percentage points. The film separates them by 83.9 points. Treating the same width as a measure of normal pressure made the sparse first ending fuller than the second. Neither interpretation reproduced the pair. [Thurman’s source footage, 3.5–13.55 seconds](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4#t=3.5,13.55) · [Artist’s description of the natural-bristle demonstration](https://www.kitschmeister.com/post/how-to-get-different-textures-with-oil-paint)

| Visible area in final third of lift | Filmed oil | Stock flat | Measured spread | Pressure inferred from width |
| --- | ---: | ---: | ---: | ---: |
| 1, long sparse hairs | 7.7% | 31.2% | 29.3% | 79.5% |
| 2, full lip | 91.6% | 36.2% | 38.7% | 62.1% |
| 3, check on another flick | 36.9% | 47.0% | 47.1% | 81.9% |
| 4, check on another flick | 56.7% | 51.1% | 53.7% | 85.4% |

The table uses native pigment before lighting. Each percentage counts sites above 12% of the photographed body-to-ground color difference in the registered terminal window. At the time of the before-image, none of the sites in those windows cleared that threshold. Marks 3 and 4 used the same rule without fitting. All four come from the same artist and recording. The grade of the paint, original charge, physical depth and normal force are unknown. [Registration and its assumptions](Flick-registration.md) · [Existing optical and transfer tests](../../evaluation/OIL.md)

## What the camera measured

A cross section 6–12 source pixels behind the registered tip cuts through the moving orange bristles. The measure uses the central 90% of transverse orange-pixel coordinates in this band. The earlier background suppresses stationary color. The median width during the settled press and the width at the last sweeping exposure were 34.0 → 38.1 px on lift 1, 37.2 → 46.7 on lift 2, 39.4 → 42.5 on lift 3, and 33.3 → 38.0 on lift 4. The orange threshold is a red-minus-blue difference of 65 codes. Thresholds of 60 and 70 gave the same qualitative results.

Both trials read the same saved charge, brush path, pressure commands, shaft rotation, times and two following prints. A temporary build applies each intervention during the registered withdrawal. The first trial multiplies the stock flat’s transverse spread, including its retreating fan, by the observed width divided by its preceding press width. The second trial inverts the stock relation between splay and pressure against that same ratio. The assumed pressure is bounded by the preceding press and falls to zero at the original midpoint between the last sweeping exposure and the next. Every central-threshold width reading during withdrawal lay above the press reference. The inverse consequently held pressure at 0.76 until the final measured interval on all four marks. [Experiment and measurement code](../../bench/filmed_tuft_contact.py)

Karimov and colleagues obtained the actual wetted footprint by photographing a brush through a matte screen at known normal displacements. They separately used a side view to track the ferrule and tip. The same two views on a weighed oil flat would distinguish a few load-bearing wet hairs from bristles that fan above the support. Thurman’s single oblique view records the envelope of both. [Footprint acquisition and side-view calibration, sections 2.5 and 3](https://www.mdpi.com/2218-6581/13/6/94)

## Where the paint went

On lift 2 the stock brush delivered some pigment directly to 1,248 of 1,250 scored sites. Measured spreading reached all 1,250, while mean terminal film depth moved from 1.285 to 1.252 µm. The wider tuft distributed a similar volume across the ending. Inferring continued pressure raised mean terminal depth to 3.495 µm on lift 2 and to 7.573 µm on lift 1. In the sparse first window the direct tip contribution rose from 0.00019 to 0.01334 mm³ and the receding-foot contribution from 0.00122 to 0.01106 mm³. Those additional deposits are visible before lighting.

All trials started with the same 2.660 mm³ charge. After the second filmed flick, the stock flat left 0.2102 and 0.1843 mm³ on its next two simulated prints. Measured spreading left 0.2099 and 0.1839 mm³. The pressure trial left 0.2059 and 0.1817 mm³. Across the 12 principal runs the maximum absolute final volume or tracer residual was 0.000197 native volume units. The disabled experimental build reproduced the stock fields and receipts on all four flicks.

At half the maximum handle and tip travel step, measured spreading gave 32.3% and 41.6% coverage on the first pair, compared with 32.4% and 38.2% for the stock flat. The small gain on the sparse ending at the original step nearly vanished. The pressure trial again filled the wrong ending, at 78.7% and 61.1%. Material sampling stayed at the registered 50 µm pitch. The six studio stills use one camera, a 225°/50° lamp, native pigment and height, the prepared-ground height map and the `fresh-oil-v1` finish. The camera’s own lighting and the physical substrate relief were unmeasured.

## Reproduce

Run from the repository root with Python 3.11+, NumPy, Pillow 10.1+, FFmpeg and a C++17 compiler. The final option uses the repository’s FFrames renderer for six additional matched studio stills. The film checksum is checked before any frame is measured. [Renderer setup](../../integrations/fframes/README.md)

```sh
mkdir -p work/research
curl --fail --location 'https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4' \
  --output work/research/thurman-natural-bristle.mp4
python3 bench/filmed_tuft_contact.py work/research/thurman-natural-bristle.mp4 \
  work/research/tuft-contact-run --fresh-stills
ffmpeg -v error -xerror -i work/research/tuft-contact-run/four-lifts.mp4 -f null -
```

The output directory contains `four-lifts.mp4`, the 4× slowed source and native pigment replays, and `lift-contact-comparison.png`, enlarged registered endings. `source-widths.jpg` locates the measured band. `fresh-oil-lifts.png` compares the primary pair under the shared studio light. `studio-stills.json` records the lamp, finish and ground digest. `lift-contact.json` contains the action hashes, transfer routes, receiving prints, sampling and threshold checks. Each compressed NumPy file preserves native color, ground, free surface, paint thickness and the scoring mask. The original reference film SHA-256 starts with `d452fd565342`, and the stock native kernel is `fb12c1d500ec665b`.

[Native field checks, film properties and image digests](evidence/fresh-oil-replay/lift-checks.json)
