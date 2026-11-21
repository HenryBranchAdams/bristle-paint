# Where the dark streak lands during lift

On six thick-oil marks, following the hand-traced path reduced the average sideways error in the painted center from 7.41 to 6.24 source pixels. It reproduced only 2 of 141 dark samples in the last quarter of a brush width. Better placement helped, but most of the missing dark paint is still missing. The comparison adds a diagnostic and a replayable stroke. It makes no change to the default brush.

![Native crops of six thick-oil endings and four matched simulations](evidence/lift-path/oil2/Lift-path.png)

## What each replay tested

The RealBrush archive contains three descriptions of each isolated mark. A person clicked the endpoints and traced the spine in the stroke direction on the scanned image. The processed file contains the spine and ribs in both sheet and extracted-image coordinates. All three describe a finished mark. The handle trajectory, pressure and ferrule angle during painting are unknown. [Lu, Barnes, DiVerdi and Finkelstein, project and dataset](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php)

Each row shows four replays of one mark. The first follows the processed spine. The second follows the hand trace, joining it to the clicked endpoints and retaining the original timing by fractional distance. The third shifts the processed path sideways by the median error observed half to one and a half brush widths before the end. The fourth applies the same directional estimate as a normalized sideways lean during release. The offset and lean receive no color samples from the final quarter-width. Both path annotations already contain information about the endpoint geometry.

Width, pigment and backing color come from marks 00–03 in each oil group. Load, seed, pressure ramp, pigment, ground map, light and render scale match within each row. The measured cotton relief is a stand-in for the unknown physical ground. The plate preserves native scan pixels and samples the simulation at the corresponding locations. Paper-colored padding outside an extracted scan is excluded from the metrics.

## Endpoint results

Center error is the mean absolute difference between contrast-squared centers across the stroke, averaged equally over marks. Dark hits count simulated and observed samples both exceeding 65% of the fitted paper-to-pigment contrast. The accompanying prediction count exposes how few dark sites the engine produced. Samples share strokes and include interpolated locations.

| Gesture | Thick oil center error, px | Thick oil hits / predicted (141 observed) | Regular oil center error, px | Regular oil hits / predicted (1,413 observed) |
| --- | ---: | ---: | ---: | ---: |
| Processed spine | 7.41 | 0 / 16 | 7.53 | 86 / 92 |
| Hand trace and clicked ends | 6.24 | 2 / 17 | 6.78 | 91 / 92 |
| Offset inferred earlier | 6.53 | 1 / 10 | 8.94 | 81 / 108 |
| Lean inferred earlier | 7.13 | 2 / 22 | 7.50 | 80 / 86 |

Thick-oil 09 ends in a narrow blue point. The hand trace reduced center error from 7.0 to 4.1 pixels and still missed all 42 dark sites on that mark. On thick-oil 12 the earlier offset reduced center error from 12.0 to 4.1 pixels. On regular oils the same rule increased the average error. There is little support here for steering every stroke sideways as it lifts. A direct measurement of the last loaded bristles in contact would distinguish local tip motion from paint delivery and optical response. [Earlier per-bristle transfer measurements](Last-bristles.md)

![Native crops of six regular-oil endings and four matched simulations](evidence/lift-path/oil0/Lift-path.png)

## Reproduction

With the analysis dependencies installed and the RealBrush archive available, run from the repository root. The saved stroke includes the ground and can replay without the archive.

```sh
python3 bench/lift_path.py /path/to/RealBrush.zip oil2
python3 bench/lift_path.py /path/to/RealBrush.zip oil0
python3 paint.py render outputs/paint-physics/evidence/lift-path/oil2/offset-09.json lift-09.png
```

The per-mark records include the archive digest, fitted colors and widths, path offsets, paint-balance error and the fit and evaluation scores. [Thick-oil measurements](evidence/lift-path/oil2/positions.json) · [Regular-oil measurements](evidence/lift-path/oil0/positions.json)
