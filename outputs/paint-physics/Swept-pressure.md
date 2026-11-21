# Moving pressure and paint delivery through the same stroke

The 25 µm experimental step stabilizes the transverse thickness gradient on the fourth loaded flick. It also smooths the visible grooves and spreads traces of paint into dry gaps. The recommended flat keeps its existing displacement rule.

![Filmed oil, recommended flat and experimental pressure step, at whole-stroke size and in a registered detail](evidence/pair-sweep/Loaded-flick.png)

## What two overlapping tips displace

Two prescribed parabolic tips of radius 125 µm cross 1.2 mm of smooth ground at an assigned penetration of 10 µm. The prewet condition starts from the same seated pair on a tagged blue film. The fed conditions deliver identical red quantities at 3,072 fixed positions along the path. Only the grouping and order of supply and displacement change. The held, single-tip, coincident-tip and separate-track controls use the same solver. The assigned dimensions describe a numerical specimen.

| Overlapping tips | 12 steps | 768 steps |
| --- | ---: | ---: |
| Blue film alone, gross volume displaced | 27.95 | 31.05 |
| Final excess ahead of the leading tip | 1.13 | 1.05 |
| Final excess outside both lateral edges behind that tip | 15.55 | 16.48 |
| Bare ground, red delivered after each solve, gross displaced | 3.29 | 16.90 |
| Same feed delivered before each solve | 19.31 | 17.39 |
| Blue film plus red feed, tagged blue displaced with feed after | 25.72 | 15.98 |
| Same two colors with feed before | 11.26 | 15.45 |

Volumes are in native height × base-cell area. A parcel can contribute to gross displacement more than once. The pile measurements use final positive height change after subtracting direct supply. For these overlapping tips, the continuous geometric swept volume was 31.808. The independently rasterized closing volumes were 31.081, 31.637 and 31.764 at 50, 25 and 12.5 µm pitch. Coincident tips reproduced the single-tip field exactly. Holding the pair still caused zero redistribution to the measured tolerance, including while receiving paint. Paint and donor residuals were below 0.001 units throughout. [Motion histories and integrated results](evidence/pair-sweep/sweeps.json) · [Spatial fields](evidence/pair-sweep/sweep-fields.npz) · [Pile maps](evidence/pair-sweep/Displaced-film.png)

## The same loaded flick and the next two prints

The experiment interpolates each contacting tip between resolved brush poses, solves pressure for the whole tuft, then exchanges paint at the tip stamps belonging to that interval. A seating or retracting tip changes depth at its contact site. The exposed setting bounds both pressure movement and stamp spacing in micrometres. The development comparison below uses the same fourfold legacy tip subdivision in each column and varies handle sampling. The recorded stock, path, model surface, paint and initial hair states were held fixed.

| Timing rule | Weaker-axis thickness gradient, 1× handle | 4× handle | Visible gradient, 1× handle | 4× handle |
| --- | ---: | ---: | ---: | ---: |
| Recommended solver | 0.3127 | 0.1382 | 0.00576 | 0.00278 |
| All pressure substeps before delivery | 0.1672 | 0.1329 | 0.00344 | 0.00260 |
| Interleave at the same tip stamps | 0.1278 | 0.1331 | 0.00272 | 0.00262 |
| Interleave and bound stamp spacing at 25 µm | 0.1349 | 0.1330 | 0.00305 | 0.00260 |

Thickness gradients are in µm per image pixel. Visible gradients are normalized contrast per pixel in the registered loaded band. The filmed close-up measured 0.01317. At ordinary operating cadence the recommended flat gave 0.00723 and the experimental flat gave 0.00305. Whole-mark contrast RMS against the film improved from 0.331 to 0.322 while the bands lost visible variation. The footage gives neither normal force nor wet height. The trace-instrumented runs also took longer with the bounded step. The paint field and the visible color therefore give different reasons to accept or reject this change. [All timing arms, incoming inventories and both prints](evidence/pair-sweep/coupling-0p5.json) · [Oil film source and close-up registration](Pair-motion.md#motion-and-coverage-in-the-same-window)

On the fixed fresh stripe at fourfold tip sampling, the experimental flat carried 47.17 tagged units through lift, up from 44.33. The two clean prints received 25.25 and 11.54 units, up from 24.10 and 10.90. The set control released zero tagged paint. On thirteen previously inspected photographed crossings, the same incoming blue stripe and receiver inventories gave mean far-blue scores of 0.1680 and 0.1701, with 0.3416 observed. Mean red-region RGB error rose from 43.19 to 43.30 levels. These scores use the historical downsampled scans for downstream color. The film above supplies a separate native-detail check. [Photographed crossings and ledger residuals](evidence/pair-sweep/loaded-crossings.json)

## What happens on each ground

The same flat, paint, loading and handle gesture were replayed on the smooth control and effective prepared-cotton ground. Each treatment includes a loaded and a light pull and fresh and set overpainting, followed by two clean prints. Resting flow was disabled to match the wet and set stripes in relief within each treatment. The photographed crossing comparison separately freezes the donor across treatments. The saved material records include the support identifier, direct deposits, backing transmission, surface height, crown and valley measurements, brush inventory and tagged prints.

| Registered region | Smooth, recommended | Smooth, 25 µm | Prepared, recommended | Prepared, 25 µm |
| --- | ---: | ---: | ---: | ---: |
| Loaded body, remaining backing contrast | 20.9% | 20.5% | 20.9% | 20.4% |
| Loaded body, 5th–95th percentile surface height span | 1.9 µm | 1.8 µm | 45.8 µm | 45.8 µm |
| Light tail, exactly empty sites | 27.4% | 0% | 25.6% | 0% |
| Light tail, remaining backing contrast | 98.8% | 99.0% | 98.5% | 98.8% |

Splitting the two numerical changes identified the source of the lost gaps. Finer stamps alone preserved every empty-site fraction in the table. Finer pressure steps alone reduced both to zero, with identical direct-deposit coverage. Even then, 53% of the prepared tail remained below 0.01 µm. This is a pressure-transport effect in the simulation. The physical reach of oil across a partially dry ground still needs measurement. Next, trace the first displaced parcel into each initially empty site and measure its distance from the last wetted tip and local film depth. Compare that front with macro photographs on the smooth and primed specimens before selecting a thin-film transport rule. [Matched whole strokes and details](evidence/pair-sweep/Supports.png) · [Both surfaces and their material fields](evidence/pair-sweep/support.json) · [Independent stamp and pressure controls](evidence/pair-sweep/tail-gaps.json)

## Replay

The experimental journal setting is `wet_rework.swept_pressure_um` with pressure routing and a physically scaled ground. The saved flick embeds that ground, the brush and its charge, the full gesture and both receiver prints. The ordinary engine reproduces the diagnostic build’s cropped RGB and tagged prints exactly. Strict regression passed on Apple silicon, including the journal fork, ordered two-color aging and exact archived pixels for the loaded pull, dry tail and wet crossing. [Versioned regression receipt](evidence/pair-sweep/regression.json)

The default oil setup remains available with `paint.py serve session.sqlite --oil`. [Experimental study](evidence/pair-sweep/loaded-flick.json) · [Public replay checks](evidence/pair-sweep/public-replay.json) · [Final canvas with prints](evidence/pair-sweep/Lift-and-prints.png)

```sh
python3 paint.py render outputs/paint-physics/evidence/pair-sweep/loaded-flick.json replay.png
python3 bench/pair_sweep.py
python3 bench/sweep_coupling.py /path/to/thurman.mp4
python3 bench/swept_support.py
python3 bench/swept_support.py --tail-gaps
python3 bench/swept_support.py --crossings /path/to/RealBrush.zip
```
