# Where does wet oil go under a moving flat?

On a depleted fourth pull, accounting for the space under the bristles kept 343 of 423 skipped sites bare at 50 µm sampling. The same change weakened the bead in front of a loaded brush, increased blue on both subsequent prints and barely recovered the dark tracks in six scanned oil endings. The recommended flat still uses pressure routing. The gap model is available for controlled experiments.

![Whole scanned oil marks, simulated pulls and matched native details](evidence/moving-gap/Oil-endings.png)

## A finite puddle and a moving tuft

The flat now has an optional `wet_rework.squeeze_routing` setting of `gap`, used with a squeeze depth and a physical ground map. The underside of each rounded tip rests against the highest firm relief within its footprint. Overlapping hairs jointly limit the wet depth at a site. A pressure solve sends excess into adjoining space. Paint reaching dry open ground can collect there. An existing exterior film transmits some pressure, with an empirical range that increases with film thickness. The solver carries the composition of the displaced paint and reports sealed or unconverged pressure steps. Neither occurred in the reported trials.

Under a stationary plate, the native solver reproduced the separate finite-puddle calculation at three pitches and with one, eight and 32 closing steps. At 50 µm, the radius containing 99% of the mass was 0.679 mm against an expected 0.668 mm. All the liquid stayed under the plate. Previous pressure routing sent 21.1% beyond its edge. This checks the numerical treatment of a prescribed gap. The geometry and exterior-film law of an individual loaded hair still need measurements. [Puddle construction and analytical comparison](Confined-paint.md)

On the fourth pull we forked the same incoming hairs and compared direct deposition, recommended displacement and gap routing. In the 8 × 1.8 mm crop the tips skipped 423 of 5,760 sites. Recommended displacement filled all 423 and left 81 deeper than 1 modeled µm. Gap routing kept 343 bare and left none deeper than 1 µm. Coarser material sampling changed the result substantially. At 100 µm it kept two of 15 skipped sites bare. At 200 µm the tips skipped no sites in the central crop. Subdividing the same input poses reproduced the results at each pitch. Duplicate overlapping hairs, a repeated stationary press, a raised hair and the pigment ledger have separate native tests.

![Native RGB and exposed-ground masks from the same fourth pull](evidence/moving-gap/Dry-tracks.png)

## A wet crossing, two prints and a moving ridge

| Deep crossing measure | Recommended pressure | Experimental gap |
| --- | ---: | ---: |
| Forward pile at 200 µm, nL | 0.916 | 1.173 |
| Forward pile at 100 µm, nL | 1.005 | 0.073 |
| Forward pile at 50 µm, nL | 0.926 | 0.031 |
| Blue in first clean print at 50 µm, modeled µg | 2.639 | 5.621 |
| Blue in second clean print at 50 µm, modeled µg | 2.459 | 4.601 |

Both versions started from identical donor stripes within each pitch. At 100 µm the gap model gave 1.876 and 1.821 µg on the two prints after a shallow pass, and 5.380 and 4.268 µg after a deep pass. Wiping or setting the donor gave zero on both prints. The magnitudes await weighed physical prints. Letting every positive exterior film transmit pressure took the finest forward pile to 0.314 nL but kept only 151 skipped sites bare. Depositing all outflow locally kept 344 bare and yielded almost no forward pile. An empirical change to the pressure range alone did little for both behaviors together.

Two overlapping test tips then slid over a tagged film, across a 20 µm ridge, with the same path mirrored and sampled at 10, 20 and 40 advances per mm. At 50 µm and 40 advances per mm, 0.80% of the 4 µm film and 4.56% of the 40 µm film passed the crest. On flat ground 4.72% of the thick film passed that position. The thick film spread in both directions. Its centroid moved less than a nanometer. The next experiment is to couple tangential bristle motion to material beneath wet contact. Compare it with the independent sliding-film calculation, then repeat the mirrored paths, skipped sites and two receiver prints. [Independent sliding and squeeze controls](Brush-displacement.md)

## What the oil photographs support

On five previously examined red-over-blue crossings, mean entry-width error fell from 0.133 to 0.070 brush widths. Error inside the crossing rose from 0.069 to 0.076. Mean absolute error in the visible blue signal rose from 0.181 to 0.198 near the donor and 0.183 to 0.202 farther away. These measurements compare registered images on a common mapped ground. The wake-color scores use resized scans. The ending plate above includes original-pixel detail from a separate six-mark comparison. Gap routing matched two of 953 dark samples at the regular-oil endings and zero of 84 at the thick-oil endings. The old pressure routing missed all 1,037.

The scans document visible marks. Handle force, initial load, support profile, film depth and brush trajectory were unavailable for these specimens. These are development cases. Fresh observations with frozen settings and timed, weighed strokes on a documented ground remain necessary for a physical calibration. [RealBrush oil source](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php) · [Scanned crossing and two simulated versions](evidence/moving-gap/crossing-14.png)

## Replay

From the repository root, render the saved flat with one red load through the crossing and three further pulls. Run the numerical experiments with the analysis dependencies. The two scan comparisons also take the RealBrush archive.

```sh
python3 paint.py render outputs/paint-physics/evidence/moving-gap/gap-study.json gap.png
python3 paint.py regress --strict-reference
python3 bench/moving_gap.py
python3 bench/relief_oils.py /path/to/RealBrush.zip --gap
python3 bench/squeeze_oils.py /path/to/RealBrush.zip --gap
```

[Recommended whole-stroke render](evidence/moving-gap/Oil-flat-pressure.png) · [Gap whole-stroke render](evidence/moving-gap/Oil-flat-gap.png) · [Physical-scale experiments and mass ledgers](evidence/moving-gap/trials.json) · [Isolated endings](evidence/moving-gap/registered-oils.json) · [Crossing results](evidence/moving-gap/scanned-oils.json)
