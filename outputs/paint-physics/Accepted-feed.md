# Why more tip paint leaves the same parallel tracks

The wiped flat delivered 7.92 units directly from its interior tips when their finite supply was shared across the cells they actually reached. The recommended rule delivered 1.92. The extra paint made the mark fuller, yet the interior produced no strong-blue sites and the tracks became slightly more persistent. Matching the first deposit by volume nearly erased the visible difference. **Keep the recommended oil flat.** The alternative helps loaded coverage and weakens variation across loaded grooves.

![Filmed fourth oil lift, recommended brush and experimental delivery. Each full mark sits above the same native window enlarged twice.](evidence/accepted-feed/Filmed-lift.png)

## Delivery, ridges and the next stroke

A moving hair first resolves its ground and wet-layer contact. The trial totals its interior requests after grain acceptance, crown filling and the exterior allocation. Each site receives a proportional share of that hair's distance-limited tip budget, bounded by local demand and remaining stock. Flank, lift and pickup retain their usual routes. A coupon compiled with the same two-pass traversal and the recommended allocation reproduced every prior pull reading, the photographed flick baseline and the wet control. Runs share starting inventories, path, pressure and material grid within each comparison.

| Prepared ground | Paint on pulls 1 / 2, native units | First-pull 95th percentile wet thickness | First-pull strong blue in the central window |
|---|---:|---:|---:|
| Wiped, recommended | 9.17 / 6.30 | 2.45 µm | 0% |
| Wiped, proportional | 14.61 / 10.71 | 4.49 µm | 0% |
| Wiped, first deposit matched | 9.17 / 6.48 | 2.42 µm | 0% |
| Loaded, recommended | 364.76 / 229.28 | 27.26 µm | 77.3% |
| Loaded, proportional | 437.35 / 264.06 | 34.81 µm | 82.8% |
| Loaded, first deposit matched | 364.92 / 201.05 | 27.51 µm | 75.8% |

Wiped pulls use 0.20 peak pressure, loaded pulls use 0.58. The 95th percentile, strong blue and track scores refer to the same 6.6 × 1.05 mm body window. Visible blue uses normalized chroma above 0.75. Each matched control fits one budget fraction on the first pull alone and carries it into pull two. Wiped and loaded cases on prepared ground required 0.219 and 0.557 respectively. The substantial shortfall on the matched loaded second stroke rules out treating the two allocations as equivalent after a single gain adjustment. On smooth ground the wiped first deposit increased from 9.92 to 14.53, again without any strong-blue sites. [Whole pulls and matched close-ups](evidence/accepted-feed/Pulls.png) · [All dry and wet readings](evidence/accepted-feed/comparison.json)

With resting flow disabled, I subtracted signed local brush exchange from the final field to isolate pressure redistribution. In the central loaded passage the prepared side bands gained 4.85 units under the recommended rule and 5.15 with proportional delivery. Their 99th-percentile accumulated heights were 4.27 and 4.57 µm. The bands include the outer quarters of each directly painted section and the area beyond them. Both zero-pressure-displacement controls recovered the deposited field to rounding. No measurable net pile survived beyond the furthest direct deposit at lift. This final field cannot establish the transient front pile during the stroke. [Surface residuals on prepared and smooth lanes](evidence/accepted-feed/ridges.json)

A red brush crossed the same wet blue stripe. Proportional delivery changed blue pickup from 73.55 to 73.22 units and subsequent clean prints from 20.70 / 7.43 to 20.50 / 7.64. On thirteen photographed development crossings the mean far blue fraction rose from 0.168 to 0.172 against 0.342 observed. On four loaded filmed lifts, whole-mark RMS improved on two and worsened on two. In the fourth lift the visible gradient energy across the main grooves fell from 2.04% to 1.28%, with roughly 10% in the film. The tail dropped from 27 to 22 scored rows. Unknown physical load and motion limit the interpretation. [Four filmed marks and receiver prints](evidence/accepted-feed/filmed.json) · [Thirteen photographed wakes](evidence/accepted-feed/loaded-crossings.json)

With overlapping tips, refining the movement step from 0.10 to 0.05 changed downstream donor from 0.6681 to 0.6647 under the candidate, and from 0.6600 to 0.6566 under the recommended rule at 4× material resolution. Reversing the mirrored stroke changed the candidate measurement by less than 0.000001 unit at that resolution. Material pitch still matters. At the finest movement step the candidate printed 0.8133, 0.7267 and 0.6647 units at 1×, 2× and 4×. These are controlled numerical comparisons. [Complete direction, pitch, overlap and conservation checks](evidence/accepted-feed/comparison.json)

## Which hairs keep a track going?

At each native site I assigned the direct tip-route deposits to the hairs that delivered them. The comparison weights each pair of sites 1 mm apart by the lesser of their direct volumes and requires at least 0.1 µm of direct deposit at both. In the first wiped pass the same hair dominated 90% of the paired weight on prepared ground. The average leading hair supplied 86% of the site's direct paint. With the proportional rule those figures were 91% and 85%. In the loaded passage several tips overlapped, but 91% of the source mixture was still common between paired sites. The trace identifies the depositing hairs in the simulation. A photograph alone cannot assign those identities. [Bristle identity map](evidence/accepted-feed/Bristle-tracks.png) · [Both supports, both pulls and three thickness thresholds](evidence/accepted-feed/hair-sources.json)

I also measured the central body of every isolated specimen in the RealBrush regular-oil and thick-oil sets. I sampled original image pixels along the supplied curved mesh. The primary comparison uses transverse luminance profiles separated by one third of the local median stroke width. Both profiles must lie inside the authors' tight mask and have at least two RGB codes of luminance standard deviation. Each eligible mark contributes one score to its group's median. The sample includes previously inspected specimens and different gestures. [Source and dataset](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php) · [Sample registration on six marks](evidence/accepted-feed/Scan-registration.png)

| Body-profile persistence | Native image | After blur at 2.5% of width |
|---|---:|---:|
| Regular oil, median | 0.14 (38 marks) | 0.56 (34 marks) |
| Thick oil, median | 0.28 (18 marks) | 0.38 (18 marks) |
| Recommended wiped pull, prepared ground | 0.80 | 0.92 |
| Recommended loaded pull, prepared ground | 0.89 | Below the contrast threshold |

At native sampling the medians stayed below 0.21 for regular oil and 0.29 for thick oil when the band moved a tenth of the width either side of the spine. Five relatively straight regular-oil bodies gave 0.17 at center. Only one thick-oil specimen met that straightness check. Blurring away fine spatial variation increases persistence, especially in regular oil. Some difference can come from scan noise, lighting and path registration. The regular-oil widths were 64–122 pixels, thick-oil widths 25–66, and the simulated flat 60. Brush force, charge and ground are unpaired. Treat the distributions as an appearance reference. [All 56 marks, offsets, contrast, curvature and filter sensitivity](evidence/accepted-feed/oil-scans.json)

## An artist can move the weight across a straight pull

The sixth pose coordinate controls lean across the ferrule. I kept the centerline, pressure, roll, speed and charge fixed, varied lean between −0.45 and +0.45 through the body, and returned to level before lift. On the prepared wiped pass, reversing the lean sweep reversed the shift of the direct deposit's transverse center from +1.28 mm to −1.24 mm. The level control shifted +0.14 mm. After that first pass all three brushes made a level second stroke from their remaining paint. These deposited 5.75, 6.01 and 6.30 units respectively. With a full charge the first shifts were smaller (+0.25 and −0.35 mm). Fourfold subdivision of the gesture knots reproduced the same shifts and deposits. The engine's internal movement-step sensitivity is tested separately above.

Even after aligning transverse sections by their paint centroid, the loaded direct profiles correlated at 0.95 and 0.91 with opposite lean sweeps, against 0.98 level. Lean is useful for steering the mark. It only modestly changes the pattern inside that band. The included public two-pull replay reproduced the native RGB digest. [Replayable wiped flat and level return](evidence/accepted-feed/lean-and-return.json) · [Whole marks](evidence/accepted-feed/Lean-and-return.png) · [Lean measurements](evidence/accepted-feed/lean.json) · [Fourfold knot subdivision](evidence/accepted-feed/lean-subdivision-4.json)

## Next comparison

Test lateral displacement of individual contacting tips separately from the common motion of the tuft. The current ground response samples a smoothed grade at the bundle center. Compare the common-grade response with hair-local contact on the same relief and its mirror, and use the smooth support as a zero-relief control. Register the actual tip paths and repeat at substeps that stabilize pressure displacement. A useful change should break or redirect particular loaded tracks while preserving the artist's ability to steer the band and carry paint through the next two contacts. The physical capture plan already calls for synchronized tip motion, relief and weighed pulls. Those measurements would distinguish local slip, changing contact and paint running out.

To reproduce this comparison, run the following from the repository root with NumPy and Pillow. The film replay also uses FFmpeg. Use the original film and the authors' RealBrush ZIP for the reference checks.

```sh
python3 bench/accepted_feed.py
python3 bench/accepted_feed.py --ridges
python3 bench/accepted_feed.py --film /path/to/thurman-original.mp4
python3 bench/accepted_feed.py --crossings /path/to/RealBrush.zip
python3 bench/track_ownership.py
python3 bench/oil_track_persistence.py /path/to/RealBrush.zip
python3 bench/lean_pull.py
python3 bench/lean_pull.py --subdivision 4
python3 paint.py render outputs/paint-physics/evidence/accepted-feed/lean-and-return.json lean.png
```
