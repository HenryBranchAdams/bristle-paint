# Which color moves under a sliding bristle?

The experimental flat now moves wet pigment according to its depth. In a two-color film, a wall moving 0.30 cell carried the lower pigment 0.06 cell and the upper pigment 0.21 cell, as predicted for steady no-slip shear between parallel surfaces. The previous model gave 0.00 and 0.25. Both had the correct total travel. The new model preserves the order of the two colors on repeated slides. It still loses fine streak detail on reversal, and pressure-driven displacement has a separate error.

## Where the pigment went

The engine integrates the linear wall-velocity profile across each of its three mobile paint stores. It dates and arranges contacted cells for the current brush pass, withdraws a separate parcel from each wet depth, and applies incoming paint to the corresponding store after sampling the donors. Fixed paint stays in place. Overlapping hairs share the travel on each grid face. A wall substep of at most 0.25 cell keeps outgoing amounts within the available paint even for the fastest upper stratum.

The parallel-wall control used two units of wet paint underneath three units of an equally viscous second color. Either layer could carry the tracer. Reversing the colors or direction gave the same travel magnitude. After 24 moves totaling 7.2 cells the tagged layers had moved 1.44 and 5.04 cells, with zero tracer in the wrong store. A separate regression used three mobile colors, two overlapping tips and both travel directions. These are checks on the specified laminar solution. The experiment has yet to measure slip or the depth-dependent velocity beneath a particular loaded flat. [Wall- and pressure-driven velocity profiles, MIT](https://ocw.mit.edu/courses/2-25-advanced-fluid-mechanics-fall-2013/resources/mit2_25f13_couet_and_pois/) · [Kernel results](evidence/layered-slide/results.json)

## A narrow streak taken out and back

![Analytical, native and four-band test profiles under a sliding wall and after reversal](evidence/layered-slide/Shear-ribbon.png)

A 0.4 mm tagged stripe in continuous wet film received 1.44 mm of wall travel. Under ideal shear each depth travels a different distance. Reversing the motion brings all of them back to the original stripe. The figure encodes tracer concentration, independent of the optical renderer. The fixtures feed uniform film at the remote ends so depletion at a closed edge cannot reach the test stripe.

At 25 µm the native engine recovered the correct centers in both directions. On the outward pass the upper streak was too narrow and concentrated. Its peak was 0.833 against the ideal 0.463. After reversal, 39.8% of that upper pigment lay outside the initial stripe. The lower layer left 23.2% outside. A finer grid alone improved the return while worsening the shape of the outward pass from 100 to 25 µm.

An independent one-dimensional transport calculation reproduced the full engine's concentration samples on four pitches with one mean velocity per coat and first-order upwind transport. Resolving four depths per coat and using a slope-limited reconstruction reduced upper-layer outward profile error from 0.501 to 0.036 at 25 µm. The outside fraction on return fell to 17.0%. Using the sharper reconstruction with a single depth made the outward profile error worse at 0.805. The four-depth result is an experiment on a flat uniform film. Integration under curved, overlapping wet hairs and retention through pickup remain open. [Four pitches, one to eight depth bands and both numerical schemes](evidence/layered-slide/ribbon.json)

## The same wet crossing and two prints

The donor is a fresh blue stroke under two red covers. A wiped flat crosses it once and lands on two initially clean coupons. For each material pitch all variants start from an identical painted donor. The table uses the 50 µm pitch.

| Sliding variant | Blue on brush after crossing, mg | First / second print, µg | Dry sites retained on a separate depleted pull, of 423 |
| --- | ---: | ---: | ---: |
| Previous sliding | 0.45081 | 6.353 / 4.989 | 255 |
| Previous sliding at finer internal steps | 0.45059 | 6.406 / 5.001 | 248 |
| Same finer steps, normalize and preserve layer order, still withdraw from top first | 0.44788 | 6.075 / 4.876 | 248 |
| Preserve order and integrate velocity through the film | 0.44884 | 6.100 / 4.889 | 248 |

Most of the first-print change came from how cells and incoming parcels retain their layer order. Depth-dependent velocity alone accounted for +0.025 µg once that treatment was in place. The seven lost dry sites were already lost with the finer motion subdivision. At 100 µm the revised shallow pass left 2.042 and 1.982 µg on the two prints, and the deep pass left 5.758 and 4.472 µg. Setting the donor or wiping before the prints gave zero blue on both. Paint and tracer ledgers closed within 0.000001 mg across these replays. [Staged controls](evidence/layered-slide/stage-controls.json) · [Previous sliding experiment](Sliding-gap.md)

On five previously examined photographed crossings, near and far mean absolute errors in visible blue fell from 0.202 to 0.197 and from 0.207 to 0.203. Mean crossing-width error increased from 0.0733 to 0.0741 brush widths. Both versions still matched only two of 953 dark endpoint samples across three regular-oil scans, and none of 84 on three thick-oil scans. The known photographs provide appearance comparisons. They lack the loading, motion and internal pigment measurements needed to calibrate these fluxes. The recommended oil flat continues to use pressure routing. [Whole marks and registered details](evidence/layered-slide/Oil-endings.png) · [Crossing measurements](evidence/layered-slide/scanned-oils.json) · [Princeton RealBrush](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php)

## What squeezing exposes

A separate stationary plate closed by 0.002 or 0.01 native depth unit over the same five-unit film. The total outflow matched displaced volume within 0.000052 native volume unit across one, eight and 32 updates. Every outlet parcel came from the upper coat. Under the initial equal-viscosity, no-slip parallel-wall approximation, integrating the pressure-driven parabolic profile through the lower 40% gives a **35.2%** initial share. This is a small-closure limiting comparison. The correct total volume concealed a wrong pigment composition.

Next test a pressure-driven transfer that draws from the local wet layers on each traversed face. Check outlet pigment and retained layer order on the short squeeze, then combine it with sliding on the same wet crossing. The narrow-ribbon fixture can independently test whether finer depth sampling and sharper pigment transport earn their cost. Predicting real oil still requires repeated strokes on a documented flat, paint lots and prepared support.

## Replay

The saved study lays down blue, wipes, and carries one red load through the crossing and the next three pulls. Select `wet_rework.squeeze_routing = "layered-slide"` to use the experimental version on a physical ground map.

```sh
python3 paint.py render outputs/paint-physics/evidence/layered-slide/study.json layered.png
python3 paint.py regress --strict-reference
python3 bench/layered_slide.py
python3 bench/layered_slide.py --isolate
python3 bench/shear_ribbon.py
python3 bench/relief_oils.py /path/to/RealBrush.zip --layered
python3 bench/squeeze_oils.py /path/to/RealBrush.zip --layered
```

[Headless study](evidence/layered-slide/study.json) · [Whole sequence](evidence/layered-slide/Oil-flat.png)
