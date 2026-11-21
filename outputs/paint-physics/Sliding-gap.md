# How far does a sliding flat carry wet oil?

Sliding the wetted part of a bristle now moves a tagged film forward. The portion of the tip in contact with paint matters. Driving the full tip disk filled every dry opening on a depleted pull. Restricting drag to the wet footprint kept 255 of 423 openings bare and moved a thick film farther than a thin one. The real oil scans still have darker, less regular endings. The recommended oil flat keeps pressure routing. The new option is experimental.

![Real oil at left, gap pressure in the middle, and gap pressure with sliding at right. The lower parts of each row show registered endpoint details.](evidence/sliding-gap/Oil-endings.png)

## What moves under a sliding hair

The engine follows each tip between consecutive wet or solid contacts. It seats the rounded tip on firm relief and intersects its underside with the estimated free paint surface at each grid face. On a face shared by several hairs, it averages wall travel only over the overlapping intervals. Each parcel moves once per transport step. The moving-wall calculation uses half the wall displacement as the mean film displacement for a fully wetted, uniform-viscosity film with no slip. The native tests recover this result along both axes for a broad wall, including duplicate or opposing contacts. Lifted, newly entering and set controls are included across the tests. The contact approximation and the no-slip assumption still need measurements on an oil-loaded flat. [Prior isolated sliding calculation](Brush-displacement.md)

| Matched experiment at 50 µm | Gap pressure alone | Sliding across the full disk | Sliding within the wet footprint |
| --- | ---: | ---: | ---: |
| Fourth quarter-load pull, bare sites out of 423 skipped | 343 | 0 | 255 |
| 4 µm film, forward centroid shift over a 20 µm ridge, mm | <0.000001 | 0.628 | 0.009 |
| 40 µm film, same ridge and motion, mm | <0.000001 | 0.574 | 0.077 |
| Wet crossing, pile ahead of the brush, nL | 0.031 | 0.122 | 0.070 |
| Blue in next two clean prints, modeled µg | 5.62 / 4.60 | 7.82 / 5.75 | 6.35 / 4.99 |

The first row forks the same incoming bristle inventories. Even with sliding, none of the skipped sites in the quarter-load pull held more than 1 µm of paint. The next two rows move overlapping disks at 40 advances/mm across a tagged stripe. Mirroring the wet-footprint runs changed the forward centroid shift by at most 0.000081 mm. The last two rows replay a persistent crossing from the same prepared donor. At 100 µm the shallow pass carried 2.06 and 2.00 µg onto the next two prints, compared with 5.74 and 4.48 µg after a deep pass. Wiping or setting the donor gave zero on both prints. Across wet-footprint crossing tests, the largest final ledger discrepancy was below 0.000001 mg.

## Real marks and sampling

On five previously examined red-over-blue scans, sliding changed mean absolute crossing-width error from 0.076 to 0.073 brush widths. The visible blue error increased from 0.198 to 0.202 close to the donor and from 0.202 to 0.207 farther along. On the six isolated endings, both gap versions still match only two of 953 dark regular-oil samples and none of 84 thick-oil samples in the last quarter brush width. At whole-stroke size both simulated bodies show parallel bands, while the photographed thick oil narrows to a darker, more broken tip. These scans constrain appearance. Motion, load, exact support and wet height were unavailable. [Princeton RealBrush source](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php) · [Scan scores](evidence/sliding-gap/scanned-oils.json) · [Endpoint observations](evidence/sliding-gap/registered-oils.json)

Subdividing the recorded fourth-pull input gave identical depth and RGB on each of three material pitches. Refining the internal mechanics of the prescribed ridge test exposed a separate sensitivity. With sliding alone the 40 µm film moved 0.272 mm at 10 advances/mm and 0.262 mm at 320. Adding gap pressure changed those values to 0.124 and 0.062 mm. At the finest three spacings the coupled values were 0.070, 0.065 and 0.062 mm. How pressure and sliding share a moving footprint still affects the measured travel. [Spacing sweep](evidence/sliding-gap/pose-spacing.json)

## A covered pigment reveals the next error

A second flat-wall test tags either the two-unit lower coat or the three-unit upper coat of an otherwise uniform wet film. With both materials equally viscous, velocity grows linearly from zero at the ground to the moving wall. For 0.30 cell of wall travel, averaging that velocity across the lower coat gives 0.06 cell and across the upper coat gives 0.21. The live transport gave **0.00 below and 0.25 above**. The volume-weighted mean was correctly 0.15 and both pigment ledgers balanced. Sliding currently withdraws its entire flux from the topmost workable paint. This isolates a pigment-order error even on a single motion step with a known solution.

Next distribute the sliding flux through the wet depth and retain the order of arriving pigment. Test each tracer's centroid on one and many steps and reverse the colors. Then repeat the wet crossing and two receiver prints. For a physical comparison, use two distinguishable, rheologically matched layers of measured wet thickness. Record the imposed travel, resisting force and side-view motion of each layer against stationary fiducials, first between parallel surfaces and then under the flat on prepared ground. Ranquet measured yield with a vane to suppress slip artifacts and measured high-shear viscosity of oil with 25 mm plates at a 0.5 mm gap. Those tests constrain material properties. Predicting layer travel under a real bristle also requires a measurement at that interface. The integrated brush validation still needs a documented flat, two formulations and repeated force, mass and wet-profile observations. [Ranquet, experimental methods, pp. 34–36](https://publikationen.bibliothek.kit.edu/1000162025/151394380)

## Replay

One fresh-process render of the five-stroke starter on this Mac took 16.1 s with recommended pressure, 11.1 s with gap pressure alone and 15.9 s with wet-footprint sliding. Peak resident memory was about 103, 96 and 96 MiB, respectively. These single observations describe this small study. [Host and render timings](evidence/sliding-gap/render-cost.json)

Use the saved study to try the experimental flat. The setting is `wet_rework.squeeze_routing = "sliding-gap"` with a squeeze depth and physical ground map. The saved gesture lays down blue, wipes, then crosses and continues through three more pulls on one red load.

```sh
python3 paint.py render outputs/paint-physics/evidence/sliding-gap/study.json sliding.png
python3 paint.py regress --strict-reference
python3 bench/sliding_gap.py
python3 bench/sliding_gap.py --flooded
python3 bench/sliding_gap.py --spacing
python3 bench/relief_oils.py /path/to/RealBrush.zip --sliding
python3 bench/squeeze_oils.py /path/to/RealBrush.zip --sliding
```

[Whole persistent stroke sequence](evidence/sliding-gap/Oil-flat.png) · [Saved gesture](evidence/sliding-gap/study.json) · [Wet-footprint results](evidence/sliding-gap/results.json) · [Full-disk comparison](evidence/sliding-gap/flooded/results.json) · [Prior gap-pressure comparison](Moving-gap.md)
