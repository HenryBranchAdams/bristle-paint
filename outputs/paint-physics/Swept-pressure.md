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

## Keep the brush transfer schedule fixed

The previous experiment changed the pressure step and the spacing of the brush stamps together. This bench keeps the stamp schedule at the original resolved brush poses. Between those poses it accumulates increases in excluded depth from the whole tuft, with overlaps counted once. It also averages how much of each cell is open over the interval. Paint already on the canvas can influence the amount exchanged at the scheduled stamps.

In the overlapping-tip control, every version also received exactly the same red deposit at the same sites and times. The tips traveled 1.20 mm at 50 µm material pitch. The reference solves the same pressure law at intervals of 3.125 µm or less. Front pile is the final increase past the leading tip after subtracting direct supply, in native depth times cell area.

| Pressure treatment | Wet and fed, 12 deposits, height error RMS (µm) | Pressure solves | Dry start, 24 deposits, front pile | Pressure solves |
| --- | ---: | ---: | ---: | ---: |
| Oil-fast | 0.1777 | 13 | 0.0625 | 23 |
| Swept depth, end aperture | 0.1017 | 13 | 0.0721 | 23 |
| Swept depth, averaged aperture | 0.0316 | 13 | 0.0701 | 23 |
| 50 µm pressure batches | 0.0131 | 26 | 0.1015 | 24 |
| 25 µm pressure batches | 0.0088 | 50 | 0.2330 | 47 |
| Split only when the film is too shallow to supply the closing volume | 0.0316 | 13 | 0.2330 | 47 |
| Fine numerical reference | — | 386 | 0.2378 | 369 |

Opening the outlets according to how long they were covered recovered much of the wet profile. At a dry start, pressure needed to act while the advancing edge was still filling. Averaging the entire interval missed most of that pile. The adaptive version used 25 µm batches there. Coincident tips reproduced the single-tip field, and held tips caused zero displacement even while receiving paint. The measured errors are against the finely stepped simulation. [Overlapping tips, fixed supply and material balances](evidence/swept-closure/overlap.json)

### Wet crossing and receiver prints

At fixed 50 µm material pitch, halving the handle step changed the stock pressure field by 0.563 µm RMS. It changed the adaptive field by 0.122 µm. The adaptive version took 270 pressure solves at the usual step, compared with 105 for oil-fast and 589 for fixed 25 µm batches. Blue pickup rose by 0.76%. Blue on the two receiver prints stayed within 1.05% at 50 µm and 1.49% at 25 µm. The receiver borders lost some stepped texture, and the crossing left a wider pressure fringe. [Tagged transfer and sampling checks](evidence/swept-closure/wet.json)

![Matched native views of the wet crossing and two receiver prints](evidence/swept-closure/Wet-crossing-and-prints.png)

The registered wet pose at 164.53 ms showed a forward pile and both side piles in each version. At the usual handle step and 50 µm pitch, the forward band gained 0.656 nL of pressure-displaced paint with oil-fast and 0.608 nL with adaptive batching. Its original blue fell from 0.373 to 0.235 nL. At half the handle step, adaptive predicted 0.494 nL total and 0.140 nL of blue in that band. The distribution inside the ridge remains sensitive to the movement step. The force, timed height maps and pigment in the physical pile are still missing. The set-undercoat control released zero blue with each tested pressure treatment. [Registered front and side bands](evidence/swept-closure/relief.json) · [Set donor control](evidence/swept-closure/set.json)

### Clean pulls and a painted edge

On the prepared support the adaptive solver changed the first loaded deposit by less than 0.04% at the usual handle step. Pressure alone left at least 1 µm of paint over 12.26 mm² where oil-fast left it over 5.14 mm². The third pull after a firm wipe went from 1.47 to 2.12 mm² with almost identical delivery from the brush. Thin parallel bands became visible beyond the contact mark. The smooth support and the 25 µm material pitch showed the same widening. Much of the clean ground needed subdivision. The first loaded mark took 1,619 pressure solves, close to the 1,625 with fixed 25 µm batches and above the 257 in oil-fast. [Adaptive pulls on both supports](evidence/swept-closure/adaptive-clean.json) · [Fixed batches](evidence/swept-closure/clean.json)

![Three pulls from a firm-wiped charge on the modeled prepared support](evidence/swept-closure/Prepared-wiped-pulls.png)

With fixed 25 µm batches on three small-brush strokes in a held-out passage of *Thaw at Dusk II*, the first pickup fell by 1.44%. At the usual step, four pixels of the final 137 × 103 native crop changed by at least five RGB code values. None changed by that much at half the step. [Held-out handle poses and material results](evidence/swept-closure/painting.json)

Keep oil-fast for painting. Adaptive batching is useful for predicting a pressure field at different movement steps. It still increases work, widens pale fringes, and changes how much blue the moving ridge carries. The next physical comparison should measure the reach and depth of the displaced film where a lightly loaded mark skips, then check the same pressure rule against the tagged front and side piles.

The benchmark verified exact RGB, amount, tagged paint, brush state and material statistics for all seven stock crossing revisions. The experimental library is local to the benchmark.

```sh
python3 bench/swept_closure.py controls /tmp/bp-pressure-controls
python3 bench/swept_closure.py wet /tmp/bp-pressure-wet --geometry-um 6.25 --batch-cost-check
python3 bench/swept_closure.py relief /tmp/bp-pressure-relief --geometry-um 6.25
python3 bench/swept_closure.py clean /tmp/bp-pressure-clean
python3 bench/swept_closure.py clean /tmp/bp-pressure-adaptive --geometry-um 6.25 --batch-cost-check
python3 bench/swept_closure.py painting /tmp/bp-pressure-passage
python3 bench/swept_closure.py set /tmp/bp-pressure-set
```

## Restrict pressure substeps to thin film

On the smooth third pull from the edge-lean test, the regular dots were faint in the transfer tape and prominent in the final height. The tape records what each bristle deposited before pressure moved it. Removing pressure on the same incoming state recovered an almost even band. Sweeping the whole direct contact patch or increasing transfer stamps fourfold largely removed the periodic component from the direct deposit. The final mark still had a pronounced rhythm at the ordinary pressure cadence. The smooth tip centers agreed within a small fraction of one pixel. On the prepared support a few contact states changed as the redistributed paint fed back into contact. [Matching controls and contact differences](evidence/thin-film-pressure/light.json)

Capping pressure withdrawal on sixteen subcell samples before summing reduced the smooth 50 µm ripple by about 11% at the original cadence. The test preserved the analytic whole-cell closing budget, apportioned it by positive subcell closure, and capped each share by the wet depth. It had little effect at 25 µm. Interleaving the existing pressure and transfer updates at a 50 µm travel step reduced the periodic component much further. Refining every interval also cut the blue in the wet crossing's forward ridge nearly in half. [Subcell and peak-pixel trials](evidence/thin-film-pressure/prototype-checks.json) · [Registered wet ridge](evidence/thin-film-pressure/relief.json)

The saved scope `thin_film` uses the smaller step only if the weighted mean mobile film under every tip at both ends of the interval stays below the largest current excluded depth. The weights follow the rounded pressure patch. The two endpoint geometries come from the original brush motion. A peak-pixel criterion used substeps through much of the 50 µm pull and through only two intervals at 25 µm. Averaging over the tip's footprint gave the same decision across the weak part of both sampled strokes. An interval with a deeper film uses the ordinary pressure solve, and its endpoint becomes the start of the next interval.

| Third pull | Ripple at movement-sample spacing, oil-fast | Thin-film scope |
| --- | ---: | ---: |
| Smooth, 50 µm material pitch | 0.158 | 0.001 |
| Smooth, 25 µm | 0.261 | 0.012 |
| Prepared, 50 µm | 0.140 | 0.024 |
| Prepared, 25 µm | 0.227 | 0.027 |

The metric is the normalized RMS height in the 6.8–7.1 cycles/mm band. On prepared ground at the usual step, the area at least 1 µm deep fell from 14.65 to 10.76 mm² in the scoring window. The runner accounts for all paint and pigment and checks the untraced replay against the traced material state. Across the three pulls, gross delivery stayed within 0.6% of oil-fast at the tested samplings. The regular stamp pattern receded, and the stroke still reads as a thin film with long tracks. There is more pressure redistribution in the light pull. [Native views and route totals](evidence/thin-film-pressure/Pressure-ripple.png) · [Material pitch and half-step controls](evidence/thin-film-pressure/light.json)

With the scoped option, the tagged blue gain in the wet crossing's front band at 50 µm was 0.37308 nL, against 0.37308 for oil-fast and 0.18975 for full subdivision. The two side bands stayed close at both pitches. Pickup and the two blue prints differed by less than 0.01% across the tested pitches and motion steps. The three loaded passes kept their thick coverage. On three reserved strokes in *Thaw at Dusk II*, net paint stayed within 0.03% of oil-fast while pressure displacement shifted slightly. Coincident tips reproduced the same field as a single tip on thick and thin wet films, with zero displacement when held stationary. [Wet crossing and prints](evidence/thin-film-pressure/wet.json) · [Ridge bands](evidence/thin-film-pressure/relief.json) · [Loaded pulls](evidence/thin-film-pressure/loaded.json) · [Painted passage](evidence/thin-film-pressure/Thaw.png) · [Overlapping tips](evidence/thin-film-pressure/overlap.json)

The three light prepared pulls took 1.67 s of untraced CPU time with the scope, up from 0.37 s. The loaded prepared sequence took 0.87 s against 0.84 s, and the painted passage took 0.156 s against 0.154 s on the same Mac. Keep oil-fast for ordinary authoring. The scope is an experimental way to reduce the periodic artifact in thin marks. Its redistribution still needs a registered wet-height comparison on the chosen prepared canvas. [Runtime and material receipts](evidence/thin-film-pressure/light.json)

Add these fields to the study's existing `wet_rework` section. The scope and distance are saved with the study and journal.

```json
{
  "swept_pressure_um": 50,
  "swept_pressure_scope": "thin_film"
}
```

```sh
for case in light loaded wet relief painting overlap
do
  PYTHONPATH=engine python3 bench/thin_film_pressure.py "$case" /tmp/bristle-thin-film
done
python3 paint.py regress --strict-reference
```

Strict regression verified the scoped journal's fork, retry, export, and image replay. A genuine prior journal with unconditional subdivision and another in ordinary oil-fast reopened and continued with matching RGB, ordered material exports, and history. [Public regression](evidence/thin-film-pressure/verification.json) · [Previous build comparison](evidence/thin-film-pressure/compatibility.json)

## Replay the earlier coupled experiment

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
