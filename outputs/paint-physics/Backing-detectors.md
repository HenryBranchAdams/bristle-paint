# When a detector averages over a thin paint track

Compare the third pull from one charge across two matched support proxies, then read a loaded control and a crop of the *Last Tack* sail and reflection. Use the same native deposits for both backing colors. The bench checks paint, pigment and brush inventory when the backing changes. Its box detectors average linear luminance and paint height over their cells. The 1 µm cutoff is a numerical control. A physical trial should set its cutoff from the bare witness and the wet-height instrument.

| Sample | Native pitch | Exactly bare native area | Native area at or below 1 µm | 200 µm detector means at or below 1 µm | Bare contrast retained |
| --- | ---: | ---: | ---: | ---: | ---: |
| Smooth, light third pull | 25 µm | 15.83% | 91.79% | 100% | 93.59% |
| Prepared, light third pull | 25 µm | 1.03% | 92.12% | 100% | 94.11% |
| Prepared, loaded third pull | 25 µm | 0% | 0.24% | 0% | 30.11% |
| *Last Tack*, paint stack | 50 µm | 0% | 0% | 0% | 3.69% |

The small contrast difference between the two light marks conceals a large difference in bare area. At 400 µm every mean on the prepared light coupon is below the cutoff, even though 87.5% of those detector cells contain at least one native height above it. On the loaded prepared coupon the 400 µm means all exceed the cutoff. A finer reading still finds some below-cutoff area in 7.5% of those cells. The *Last Tack* crop holds thicker accumulated paint and retains little backing contrast under the same calculation. This visibility value refers to the whole stack. [Native color and height maps](evidence/backing-detectors/backing-detectors.png) · [Detector results](evidence/backing-detectors/report.json)

## Register height and color separately

The physical scorer accepts a common color raster and a separate height raster for the two backing arms. It keeps thickness errors on the scan grid and uses exact cell-area overlaps for color comparison. It reports coarse means, the fine scan area below detection, and mixed detector cells. Visibility can be scored only where the scanned profiles agree between the two backing arms, or where they also agree with the model. A partial height mask excludes the affected color cell from paired comparisons.

In a manufactured control with unequal detector pitches, all three fully read color cells agree in coarse mean thickness. One contains different measured height profiles on the two backings. The mean-only visibility RMS error is 8.66 percentage points. The profile-matched comparison gives zero error over the remaining 2 mm². Both numbers are retained with their compared area. Additional controls reject a shifted scan origin and a partial set of height-grid metadata, and exercise the existing timing and specimen checks. [Capture format](Registered-capture.md#pair-wet-thickness-with-backing-visibility) · [Manufactured receipt](evidence/backing-detectors/separate-height-control.json)

Shimazu's black-and-white experiments measured dried drawdowns through an 8 mm aperture. The stated wet application gap and the averaged optical readings provide useful specimen context. A trial of these late marks needs the local height and diffuse readings paired at their measured wet age. In the engine tests the light bands looked similar despite their very different bare fractions. Keep oil-fast and use the paired observations before altering opacity or ground texture to strengthen that band. [Shimazu, Appendix 1A](https://ir.amolf.nl/pub/6502/15991F_Shimazu.pdf)

## Reproduce

```sh
PYTHONPATH=engine:bench python3 outputs/paint-physics/bench/backing_resolution.py work/backing-resolution
python3 outputs/paint-physics/bench/registered_backing_checks.py work/backing-checks.json
```

The public `backings` observation at revision 32 of the published *Last Tack* journal and the exported study reproduced the same nine package members, including the amount, donor, and backing appearance fields. [Public replay verification](evidence/backing-detectors/public-replay.json)
