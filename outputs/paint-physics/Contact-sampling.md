# How much of a bristle track comes from sampling?

The prepared flat paints the loaded red entry too evenly. Refining the contact calculation removes numerical ripples, but the real paint has more variation than either render. Reducing total load recovers much of the variation and also makes the red too pale. Changing where the flat carries the same charge gives an artist a third, repeatable way to alter the mark.

## A moving tip with a known answer

A uniformly supplied circular bristle moves in a straight line on a level support at constant contact. In the interior, every transverse section should receive the same integrated amount. For the native parabolic footprint, integrating the demand over its area gives 0.402412 native volume per unit travel. We replenished exactly what the tip spent at each sample. We repeated the test with two coincident tips, two subpixel offsets, and material pitches from 200 to 25 µm. The overlapping tips deposited twice the single-tip amount within the test tolerance.

| Maximum tip travel per sample | Thickness variation at 50 µm pitch¹ | Peak-to-trough difference / mean |
| --- | ---: | ---: |
| 0.78 base units | 4.64% | 12.81% |
| 0.39 | 1.28% | 3.58% |
| 0.195 | 0.10% | 0.27% |
| 0.0975 | 0.01% | 0.03% |

¹Coefficient of variation of transverse integrated deposit at zero phase. One base unit represents 0.2 mm in the prepared setup. At the two finer steps both translation offsets and all four pitches recovered the analytic mean within 0.03%. Canvas volume and tagged pigment matched the replenished quantity within 0.002%. This test isolates moving-contact integration with a constant feed. [All 64 cases and measurements](evidence/contact-sampling/line.json) · [Native transfer fixture](../../bench/contact_line.cpp)

## The same red entry with separate tip and handle sampling

![Photographed oil and five whole-stroke replays, with the entry at original scan sampling](evidence/contact-sampling/Sampling.png)

The comparison uses the previously inspected red-over-blue oil crossing 14, the saved broadside path and a prepared-cotton proxy. The measured area is the red-only interior upstream of the donor. The scan and renders use the same 13,859 sites on a grid aligned to the mean red stroke direction, at one original image pixel per step. The statistic below counts lengths above 80 RGB levels of contrast from white in at least one channel. White-like samples are within 26 levels in all channels. Runs stop at the mask boundary. These are lengths of visible color, and the material fields give a separate gap count in simulation. [Per-arm statistics, scanned source identity and inventories](evidence/contact-sampling/trial.json)

| Crossing 14 | Mean strong run along / across, source px | Mean absolute RGB error in entry | RGB change per pixel along pull |
| --- | ---: | ---: | ---: |
| Physical oil | 56.9 / 34.6 | — | 7.14 |
| Original charge and sampling | 101.8 / 61.3 | 26.20 | 1.90 |
| Half charge | 62.8 / 37.4 | 37.15 | 5.90 |
| Quarter the tip step | 101.8 / 61.3 | 26.17 | 1.66 |
| Quarter both tip and handle steps | 102.7 / 61.3 | 26.20 | 1.27 |

A quarter tip step barely changed the mean red film (8.98 → 9.01 µm on the assumed scale). It did affect wet handling. On the artist sequence the two receiver regions held 15.10 and 5.48 native units of blue with normal sampling, and 14.27 and 5.05 with finer tip sampling. Refining both spacings gave 15.32 and 5.42. The calculation couples changing pose, deformation, paint exchange and displacement. The original charge, paths and seed were held fixed in these sampling comparisons. The stroke’s physical load, per-hair contacts and free-surface heights remain unknown.

## A controlled edit an artist can replay

Keep the original amount of red and halve the local loading fraction over a fifth of the ferrule. Redistribute the difference across the other hairs, using their measured engine capacities. The two placements span 25–45% or 55–75% of the ferrule. The model can express this edit with its existing range-load actions. The controls use a uniformly charged flat and a uniformly half-charged flat.

![Photographed crossing, uniform and half charges, then two placements of the partly charged band](evidence/contact-sampling/Load-distribution.png)

The full and redistributed red brushes started with 5,825.52 native units each. Placing the lighter band on either side shortened the strong along-stroke runs to 85.7 and 89.7 source pixels. Entry color error rose to 27.36 and 31.29. On the separate prepared artist sequence, both band placements carried blue onto the two receiver regions, with 14.47/5.40 and 14.47/5.56 units. [Range-load commands, four consecutive pulls, receiver prints and source metrics](evidence/contact-sampling/band-loads.json)

![Two natural-bristle oil marks on linen and the second simulated pull under four charging conditions](evidence/contact-sampling/Second-pull.png)

On the first straight pull, two matched 0.7 mm-wide strips carried 8.45 and 15.26 µm of simulated paint with the lighter band toward the low end of the ferrule. Mirroring the charge reversed the thicknesses to 16.25 and 7.09 µm. On pull two, with no reload, the same strips still read 3.60/8.65 µm and 9.05/2.98 µm respectively. These film heights use the starter’s assumed depth conversion.

Werner and colleagues’ photograph supplies a second physical check. Their two straight oil marks come from a natural-bristle sheet on linen. In the lower mark the transverse pattern persisted strongly through the middle and later body. In the upper mark it persisted weakly. In the second clean simulated pull, the right-band charge increased correlation at one quarter brush width from 0.71 to 0.85 in the 40–60% interval. The photographed marks gave 0.14 and 0.84 there. The actual charging pattern is undocumented. The physical reference establishes that both low and high persistence occur. [Original study, Figure 12a](https://doi.org/10.2478/ama-2025-0050) · [Registration of the natural-bristle sheet](../flat-oil-ground/README.md)

The recommended artist setup retains its current contact spacing and uniform loading. The band edit is available for a deliberate streak. The next physical comparison needs a known transverse charge or a registered underside image before contact, and a wet-height profile of the deposited band. The numerical follow-up is to integrate a moving footprint across each cell while controlling how often the same patch exchanges wet paint with the brush. Test that against the uniform moving tip, overlapping bristles and both receiver prints.

## Corrected identity of the sparse blue reference

The RealBrush archive identifies oil3 as oil applied with a sponge. Earlier notes treated its disconnected blue islands as a possible brush-contact defect. The source correction removes that inference. With deposition frozen, changing only the fitted pigment on mark 04 reduced RGB error in strongly colored sites from 106.6 to 32.2. The same change raised error on the pale sites from 15.7 to 122.8. Whole-body error worsened from 56.4 to 80.2. The pigment estimate improved the colored patches, while the tool itself explains why a flat need not reproduce the sponge's spatial distribution. [Material hashes and color scores](evidence/contact-sampling/sponge-color.json) · [Comparison image](evidence/contact-sampling/Sponge-color.png) · [Author archive and specimen manifest](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/Dataset.zip)

## Reproduce

The artist fork uses the embedded ground and requires no reference scans. Run from the repository root with the analysis environment described in the README.

```sh
python3 bench/partial_tuft.py artist left-band.json --band left
python3 paint.py render left-band.json left-band.png
python3 bench/contact_line.py
python3 bench/contact_sampling.py /path/to/RealBrush.zip
python3 bench/sponge_color.py /path/to/RealBrush.zip
python3 bench/partial_tuft.py compare /path/to/RealBrush.zip /path/to/werner-fig-003.jpg
```
