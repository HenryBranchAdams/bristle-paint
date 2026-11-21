# Bristle bend after lift

A flat can now retain a directional bend after leaving the canvas. Opposite approaches to a rigid plane gave opposite shifts on the next simulated print. Allowing up to 1.25 mm of bend moved the center of the print 1.247 mm from the midpoint of the mirrored pair. Rotating the ferrule 90° between lift and touchdown rotated the shift onto the other axis. An untouched spare brush and a brush moved entirely through air both gave zero shift. [Mirrored approaches and controls](evidence/retained-bend/touchdown.json)

## What a physical experiment establishes

Gülzow, Paetzold and Deussen measured the tips of four sizes of water-wetted nylon brush with calipers after pressing diagonally against a rigid surface, holding for ten seconds and retracting. Each size had five specimens and two repetitions per specimen. The simulated brush follows the reported horizontal and normal projections. The simulated measurement uses half the distance between the mean tip positions after two opposite approaches. The published measurement is tip deflection from the tool axis. [Appendix A and Figure A1](https://graphics.uni-konstanz.de/publikationen/Guelzow2020RecentDevelopmentsRegarding/paper.pdf) · [Digitized values](../flat-oil-footprint/evidence/guelzow-deflection.csv)

| Size used for checking | Observed median | Original brush | Limit proportional to free length | Constant limit |
| --- | ---: | ---: | ---: | ---: |
| 4 | 1.80 mm | 0.00 mm | 1.41 mm | 1.64 mm |
| 12 | 1.95 mm | 0.00 mm | 2.62 mm | 1.65 mm |

The two rules use only the medians for sizes 2 and 8 to set their coefficients. The constant limit of 1.65 mm gave 0.23 mm mean absolute error on sizes 4 and 12. The free-length rule gave 0.53 mm. This is a cross-size check within one previously studied experiment. The oil flat's residual bend and its recovery time in air remain unmeasured. [Both fitted rules, both grid sizes and each mirrored trial](evidence/retained-bend/release.json)

## What it does to oil marks

![Whole oil marks and native ending details for the original brush, bent brush and corrected handle path](evidence/retained-bend/Oil-lifts.png)

The silver-green box marks the native crop on each whole stroke. The same-handle replay adds the nylon-derived limit to the flat. The last column also shifts the handle twice using the difference between simulated mean tip paths. The path learner sees tip coordinates only. Its target is the original simulation, which already follows the scanned spine. The archive records the finished mark. The painter's handle motion, pressure, load and substrate for each specimen remain unknown. [RealBrush dataset](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php)

On thick-oil 09, bend moved the tuft back along the path and the mark ended too early. Adjusting the handle reduced tip-position RMS from 30.4 to 4.5 render pixels, with only one match among 42 dark endpoint samples. The three regular-oil endings gave 4, 0 and 12 dark hits out of 1,034 across the original, same-handle and corrected versions. The three thick-oil endings gave 0, 0 and 1 out of 200. Path compensation recovers much of the position. The dark tracks still require a different distribution of paint or a different optical response. These scans serve as development comparisons. [Six oil measurements](evidence/retained-bend/oil-lifts.json) · [Corrected thick-oil 09 replay](evidence/retained-bend/corrected-09.json)

At 50 µm material pitch the turning receiver's two clean prints carried about 3.38 and 3.03 µg of blue with bend, versus 3.65 and 3.23 µg originally. At 200 µm the bend increased both deposits. The set and wiped controls gave less than 0.00001 µg per print. [Both prints and material ledgers](evidence/retained-bend/two-prints.json)

## Operating the experimental brush

Set `retained_bend_mm` to a map of brush names and maximum offsets on a physically scaled ground. The model accumulates slip opposite root motion while a hair presses on the solid surface. Travel is weighted by solid overlap. On withdrawal, one unit of normal retreat relieves one unit of tangential travel before it adds bend. This assumed 45° release law has only been tested against endpoint magnitudes. The offset is stored in ferrule coordinates and enters surface contact, deposition and pickup. It persists through a wait and reloading. Airborne recovery and reshaping by wiping need separate measurements. Leave bend disabled in the starting oil configuration.

```sh
python3 paint.py render outputs/paint-physics/evidence/retained-bend/press-lift-stamp.json print.png
python3 bench/bend_memory.py
python3 bench/bend_oils.py --archive /path/to/RealBrush.zip --prints
```

A journal fork after the conditioning stroke reproduced the direct render. The standard A–F gestures and three resting height fields matched the preceding default results, and the earlier tip-profile journal replayed pixel for pixel on this host. [Replay and movement controls](evidence/retained-bend/regression.json) · [A–F comparison](evidence/retained-bend/gestures.json) · [Earlier journal](evidence/retained-bend/previous-journal.json)
