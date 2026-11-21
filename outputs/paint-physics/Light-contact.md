# Why the wiped flat leaves a pale body

The light even wipe gave up little of its exterior paint during a twelve-width pull. Most of that coat sat on hairs outside the contact patch. At the sites reached by the brush, the grain rule cut direct transfer demand. The exterior still supplied every preferred request. Narrowing the footprint and concentrating exterior release at stronger local contact both thickened a small number of sites. Both left the late body with mostly pale, parallel tracks.

## Follow the demand through each contact

The same 3 mm flat and matched wipe traveled 36 mm on prepared cotton and on a smooth control. The bench summed demand at the actual stamps in the steady part of the pull. The first four rows describe all direct demand before separating interior and exterior paint. The last row describes exterior paint on supported hairs averaged across the same part of the gesture.

| Light even wipe at 0.20 pressure | Prepared cotton | Smooth control |
| --- | ---: | ---: |
| Supported hairs out of 28 | 11.09 | 9.00 |
| Geometric overlap share of nominal demand | 85.2% | 97.9% |
| Grain acceptance after geometry and combined-fill release | 36.9% | about 37% |
| Crown acceptance after grain | about 100% | about 100% |
| Exterior paint on supported hairs / all hairs, native units | 11.23 / 49.21 | 8.39 / 58.17 |

The low combined-fill release factor was effectively one during the light body. Removing it for exterior paint gave identical first-pull pixels on both grounds and changed gross paint by less than 0.0001 unit. The factor did reduce potential demand on the firmer edge wipe. Removing it there added less than 0.09 unit to the first pull. Loaded controls matched. The funnel evaluates each factor at the replay's actual brush and surface states. Its percentages describe modeled demand and are distinct from a measurement of real paint on a bristle. [Entry, body, lift and follow-on ledgers](evidence/exterior-contact/funnel.json)

## Narrow the footprint or favor stronger local contact

The footprint trial narrowed the transverse direct deposit by about 64% at peak 0.20 pressure before support weighting. It held the handle paths fixed and retained the pickup footprint and flank and peel laws. Without a dose correction, the prepared pull fell from 21.41 to 17.10 native units. A scalar adjustment to direct demand brought it back to 21.43 with the same initial charge. The two later pulls kept that adjustment.

| Light prepared pull | Standard | Narrower footprint, matched dose |
| --- | ---: | ---: |
| Late 99th-percentile thickness | 2.01 µm | 2.63 µm |
| Late sites showing strong blue | 0% | 0.05% |
| Late transverse color-pattern correlation | 0.774 | 0.777 |
| Paint on the next two landings | 4.39 / 3.80 | 4.54 / 3.97 |

The late body still reads as pale parallel tracks with a few darker lines. Halving the movement and stamp steps with the same gain gave a similar height increase and 0.03% strong blue. The smooth control scored 0% strong blue late. The two reference oil strokes had 33% and 44% strong color and color-pattern correlations of 0.42 and 0.40. They show a wider range of broken tracks, with unknown motion and initial charge. [Matched footprint receipts](evidence/skim-footprint/comparison.json) · [Finer movement with frozen gain](evidence/skim-footprint/fine.json) · [Real oil measurements](Contact-delivery.md#compare-an-independent-oil-sheet)

![Prepared strokes at native sampling with the original and narrower footprint](evidence/skim-footprint/prepared.png)

The second trial kept the original footprint and replaced the grain multiplier for preferred exterior release with a smooth gate on the local overlap. The gate starts at 12.5 µm and reaches full weight at 50 µm of modeled overlap, using the ground and accumulated paint at the cell. At matched first volume, prepared body height at the 95th percentile rose from 1.26 to 1.41 µm. Only nine of 44,640 body sites reached 5 µm, up from two. The late body thinned, and the next two deposits fell from 4.39 and 3.80 to 3.78 and 3.13. After an unchanged wet crossing, using the same fitted gain on the receivers reduced their first blue deposit from 20.70 to 18.59 units. The second rose from 7.43 to 7.98. Gross paint fell on both receivers, so this is a wet handling check under unmatched release. Both trials stay experimental. [Local-overlap test and wet receiver accounting](evidence/exterior-contact/local-gate.json)

## Move the same coat onto or away from the touching hairs

The placement test ranked hairs by how often they touched in the original steady body. It moved the same amount of exterior paint toward or away from the ten most frequently supported hairs before starting the same pull again. Each recipient stayed within its exterior capacity. The tip, belly, and between-hair stores held their original paint. The test conserved total paint and pigment while changing where the exterior charge sat across the flat.

| Prepared ground, 0.20 peak pressure | Standard | Toward contacting hairs | Away from contacting hairs |
| --- | ---: | ---: | ---: |
| Mean supported hairs | 11.09 | 11.10 | 11.09 |
| Mean exterior paint on supported hairs | 11.23 | 14.29 | 8.30 |
| Gross paint, first pull | 21.41 | 27.62 | 12.84 |
| Gross paint, second and third pulls | 4.39 / 3.80 | 5.40 / 4.59 | 3.23 / 2.90 |

The two placement arms each moved 21.86 native units. The same test on smooth ground shifted about 20.22 units and changed first release from 23.68 to 30.29 or 15.76. Placement controls how much paint the same contacts deliver. Only 15 of 44,640 prepared body sites reached 5 µm after moving paint toward contact, up from two. Each late region had one such site. The simulated stock shift tests a cause of delivery and supplies no measured division of oil among real hairs. [Matched stock, contact counts and paint accounting](evidence/coat-placement/comparison.json) · [Native painted crops](evidence/coat-placement/prepared.png)

## Change the gesture on the current flat

On prepared ground, going from 0.20 to 0.30 pressure raised first-pull volume from 21.41 to 53.93 for the even wipe and from 18.77 to 68.44 for the edge wipe. The longer marks grew broader and stronger early. The late strokes still had almost no strong color. At 0.72 pressure on the even wipe, turning the ferrule through ±45° twice reduced late color-pattern correlation from 0.520 to 0.146. Gross release was 96.47 and 97.36 respectively. Strong color still covered less than 1% of the late band. The edge wipe at the same pressure kept about 5% strong color and a correlation of 0.806 through the turns. The engine can vary track continuity through rotation before it can reliably supply substantial, interrupted dry tracks. [Pressure, rotation and successive-pull measurements](evidence/exterior-contact/pressure.json)

![Pressure and turn comparisons from one wiped charge on prepared ground](evidence/exterior-contact/Pressure-and-turn.png)

```sh
python3 bench/exterior_funnel.py
python3 bench/skim_footprint.py
python3 bench/skim_footprint.py --fine
python3 bench/local_exterior_contact.py
python3 bench/coat_placement.py
python3 bench/wiped_pressure.py
```
