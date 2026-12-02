# Reviewing the studio oil flat

Run one command from the repository root before and after a brush or rendering change. Give each run a fresh output directory. It needs Python 3.11 or newer, NumPy, Pillow 10.1 or newer, and the usual native engine prerequisites.

```sh
python3 evaluation/evaluate.py oil work/oil-review
```

Open `oil-review.png` next to the baseline below. The two filmed endings test whether the same flat can leave a few hairs and a continuous lip. The cobalt replay tests where a single load goes across three pulls. The lemon rind shows whether small bright marks survive 74 strokes on wet paint. The adjacent cloth provides a quieter texture in the same picture. The review records coverage, cobalt thickness and carry, native rind thickness, and rind luminance change under opposite lamps at 32° elevation and 50% ambient fill. [Baseline measurements](evidence/studio-oil/oil-review.json)

![Filmed and native endings, third cobalt pull, and a native crop of the lemon rind and blue cloth](evidence/studio-oil/oil-review.png)

Nic Thurman’s demonstration supplies the four scored lifts. For an independent visual check, watch Paint Coach turn a flat at 5:34, then compare the oblique view of the round tuft under changing load in the IMPASTO force experiment at 9–27 seconds. The second brush has different geometry. Its footage helps interpret how contact opens during a lift. [Thurman’s lifts](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4#t=3.5,13.55) · [Paint Coach’s flat-brush chapter](https://www.youtube.com/watch?v=bJiAto9Mrc0&t=334s) · [IMPASTO contact footage](https://impasto-robopainting.github.io/media/videos/forces.mp4#t=9,27)

## What the optical comparison found

**Keep the studio flat and its current appearance settings.** On exactly the same deposited film, matching the solid part of the brushstroke brought the sparse first ending substantially closer and made the full second ending worse. A later lift gave the second mark more body and filled in the first mark’s sparse hairs. None of the nine common load and pressure settings reproduced both endings.

| Paint visible in the terminal window | Filmed oil | Native brush | Delft tint at nominal gap | Body-matched response |
| --- | ---: | ---: | ---: | ---: |
| 1, sparse | 7.7% | 31.2% | 0.7% | 11.2% |
| 2, full | 91.6% | 36.2% | 2.7% | 26.9% |
| 3, sparse | 36.9% | 47.0% | 10.7% | 33.2% |
| 4, full | 56.7% | 51.1% | 30.2% | 39.3% |

![Two registered photographs beside the native rendering and two appearance projections of the same thickness field](evidence/studio-oil/oil-appearance.png)

**Appearance.** TU Delft card 861 contains a 33% French ochre tint with titanium white in boiled linseed oil. The archived neutral-extinction fit used the light-backed paint and only the dark-backed green channel. Recomputing the dark-backed red and blue gave absolute errors of 0.02 and 5.82 sRGB code values. The optical path divided by the nominal 200 µm applicator gap gives a response rate of 0.02146 per µm. This is a dried warm tint. The thickness of the dried drawdown and the formulation of the filmed pink are unknown. The study also reports what 100 and 300 µm assumed gaps would imply. [Published oil paint-outs](https://github.com/rubenwiersma/painting_tools) · [Card readings and original fit](../outputs/paint-physics/evidence/scumble-reference/comparison.json)

Each photographic ground and dense body patch defines a color axis. The native studio replay supplies a thickness in micrometres at each registered site. The tint projection applies its measured color response over the sampled paper. For the body-matched projection, use the same response shape, choose the smallest common rate at least as high as the nominal drawdown rate that keeps every implied opaque color inside sRGB, and solve the endpoint along each mark’s observed body-to-ground axis. This raises the rate to 0.04912 per µm. This second rate is inferred from four **body patches**. All terminal pixels are excluded. The board compares the ordinary near-diffuse native render with uniform diffuse color projections. The receipt also records native coverage after rescaling its contrast to match the body.

The visibility threshold is 0.12 of the photographed body-to-paper color difference, evaluated in the last third of the registered path. On the archived gesture, a thickness cutoff of **2.64 µm** would reproduce the area of the first ending. The equivalent cutoff for the second is **0.0081 µm**. This calculation uses only area and ignores the locations of individual grooves. It shows why a common thickness cutoff is a poor target for tuning. [Artist’s source footage](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4#t=3.5,13.55) · [Registered film and camera limitations](../outputs/paint-physics/Flick-registration.md)

**Delivery.** Across all four marks, replay starting load requests of 0.55, 0.86 and 1.00 against the same three withdrawal histories. Earlier and later release square or take the square root of normalized pressure during withdrawal. Positions, timestamps, shaft angles, ground, and the two receiving strokes stay fixed. The body calibration from the archived run stays fixed through the grid.

At the archived pressure, going from the lowest to highest load changed body-matched coverage on mark 2 from 26.4% to 27.1%. At the archived load of 0.86, delaying the lift raised that coverage from 26.9% to 55.5% and raised the median final simulated film on its photographed active sites from 0.43 to 2.99 µm. The same delay drove mark 1 from 11.2% to **64.8%**. Mark 2 still transferred 0.209 and 0.183 mm³ to the next two prints after the later lift. This narrows the next brush experiment to **where and when the wet tuft delivers its charge during withdrawal**. Raising the overall load, changing a single opacity rate, or delaying every lift would compromise the sparse ending. Actual starting load and normal pressure are unknown in the video. [All 36 replays, thicknesses and two-print carry](evidence/studio-oil/oil-study.json)

## What an artist can change at lift

The lift editor can change pressure and travel time together on the last release. The same two gestures were tried on each registered path, with its original charge, ground and ferrule angles. The quick gesture doubles withdrawal speed and keeps the authored pressure curve. The lingering gesture uses two-thirds speed and a pressure exponent of 0.5. The later two receiving strokes use the remaining brush load.

| Visible area in the final third | Filmed oil | Original | Quick | Lingering |
| --- | ---: | ---: | ---: | ---: |
| 1, sparse | 7.74% | 31.16% | 18.84% | 65.42% |
| 2, full | 91.60% | 36.16% | 28.08% | 64.96% |
| 3, sparse | 36.92% | 47.03% | 37.38% | 73.49% |
| 4, full | 56.70% | 51.12% | 46.47% | 77.35% |

The quick gesture cleared the first sparse target of less than 25%. The lingering second gesture stopped one scored pixel short of the full target of more than 65%. The same edit overshot the fourth film. The artist can choose a different ending from the same load. Actual pressure in the footage is unknown. [Comparison images](evidence/studio-oil/lift-timing.jpg) · [Oil flat operating guide](../docs/oil-flat.md)

The extended oil study also records direct native transfers at each registered ending. It groups sites by whether the photograph and the simulated stroke show paint there. On the original second mark, 716 photographed painted sites fell below the simulated visibility threshold. Every one received some paint directly from the brush. The receipt gives participating hair IDs as a count, the volume routed through each contact mechanism, pickup, the volume-weighted time of deposit from stroke onset, and the final film volume. Subsequent pressure movement can redistribute those deposits. [Four measured endings](evidence/studio-oil/oil-study.json)

An isolated native trial let the moving flank leave a thicker film as contact opened. With the original gestures, it raised coverage on the full second mark from 36.16% to 71.44%. It also filled the sparse first mark from 31.16% to 52.84%. The trial failed the sparse target. The studio flat keeps its existing transfer rule.

A follow-up on Flat v4 tested longer wet shoulder contact, thicker parting film and a bounded shoulder width. The strongest trial below the sparse threshold reached 46.64% on the full second ending and stopped short of a continuous lip. [Native experiment and matched controls](evidence/flat-lift/README.md)

## Reproduce the study

```sh
python3 evaluation/evaluate.py oil work/oil-study --study
```

This also writes `oil-appearance.png`, `lift-timing.jpg`, `oil-study.json`, and `frozen-films.npz`. Each `mark_N_um` array holds the baseline native thickness field at the registered film resolution before the two receiver prints. The four baseline replays supply every frozen-film view. Each delivery replay checks paint and tracer conservation after both prints. The larger release suite remains available through the [evaluation runner](README.md).

## Where a change belongs

The filmed comparison starts with a camera crop and a timed gesture. Registration aligns them, the native engine updates the brush and canvas, and the review reads the resulting color, thickness and transfers. The cobalt and lemon cases enter the same engine through their saved journals.

Two interfaces could serve the review. An exported replay bundle would give each command a file to reload, with a format for masks, gestures, engine versions and saved fields. Both commands use the same `FilmedFlick` from `registered_flicks()`. Each flick owns its camera alignment and replays the registered gesture and receiving strokes. The native engine owns the paint. The extended study observes the daily review’s baseline replay, then tries other loads and lifts. [Shared filmed inputs](../bench/oil_lift.py) · [Daily review](oil_review.py) · [Optical and delivery study](oil_study.py)
