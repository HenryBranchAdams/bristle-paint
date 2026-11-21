# Why the loaded flat left comb-like bands

A loaded bristle used to narrow its entire tip deposit as soon as it carried a wet exterior coat. This produced deep, regularly spaced grooves even when most of the charge was still inside the tuft. The recommended oil flat now weights that narrowing by the share of available paint carried on the outside of the local bristle group. The operator still controls the mark by loading, moving, pressing and lifting. The new setting is saved with each painting. [Artist setup](../../studies/artist-flat.json)

![The real fourth flick, a smooth control, and the prepared surface with the previous and revised wet tip. Direct bristle transfer and the resulting thickness are plotted across the same middle section.](evidence/flick-sections/Sections.png)

[Whole stroke and registered close-up beside the two public renders](evidence/flick-sections/Oil-and-flat.png)

## Where the bands originate

We followed all 23 simulated tips across three horizontal sections through the fourth moving flick. Each section spans up to 30 native pixels along the ferrule. Its center comes from the median position of the mechanically contacting tips. The earlier filmed mark masks out part of two sections. For every site we saved the actual tip crossings, direct net exchange, final paint depth, bare and painted relief, and rendered contrast. Subtracting a Gaussian-smoothed profile (σ = 3 wide-shot pixels) measures variation within the band separately from its mean. The comparison forks from identical bristles and paint fields at the start of the release interval on each support. [Coordinates, profiles and controls](evidence/flick-sections/sections.json)

| Middle section | Fine variation in visible contrast, RMS | Fine variation in deposited thickness, RMS |
| --- | ---: | ---: |
| Earlier tip on smooth ground | .20 | 8.25 µm |
| Earlier tip on prepared ground | .213 | 8.45 µm |
| Prepared, squeeze displacement disabled during release | .255 | 8.95 µm |
| Prepared, relax bundle compression during release | .164 | 7.79 µm |
| Prepared, fully round wet-tip trial | .124 | 5.58 µm |
| Prepared, exterior-fraction tip | .131 | 6.00 µm |

On prepared ground the earlier final thickness profile correlated .98 with direct transfer and .87 with local tip density in the middle section, after subtracting the broad profile. The corresponding bare-relief correlation was .40. Disabling squeeze made the grooves stronger. Changing the width of the depositing tip reduced their amplitude on both grounds, even though the bristles continued to travel in groups. Residual paint motion, including displacement and later leveling, is available as final thickness minus net direct exchange. The heights in this table use the engine’s assumed depth scale.

## What the camera resolves

![The same fourth flick in the moving shot and the later close-up. Short white ticks bracket the three registered sections. Both crops retain their source pixel sampling.](evidence/flick-sections/Filmed-closeup.png)

The artist shows the completed marks more closely at 20.5 seconds. We registered that frame to the 13.55-second view using neighboring completed marks, leaving the fourth flick out of the fit. The fitted magnification was 2.20× in both principal directions. In the middle section the moving shot gave .048 fine contrast. The registered close-up gave .069 after averaging over each original pixel, or .074 at half-pixel spacing. Re-fitting on two separate neighboring regions gave median shifts of 2.2 and 5.5 close-up pixels. Shifting the middle section up to six wide pixels in any direction gave .044–.093. The earlier model's .213 exceeds that range, as does the revised .131 at the standard movement sampling. Twice-finer movement sampling gave .160 and .090. Camera registration and simulation sampling both affect the visible comparison. Neither image measures paint height, normal force or the oil held in the tuft. [Camera registration and shift sensitivity](evidence/flick-sections/closeup.json) · [Original footage](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4)

One texture defect grew even as the grooves got shallower. After aligning the first and third sections by the median bristle travel, fine-contrast correlation over 30 image rows rose from .81 to .89. The close-up gave .46 on those 21 matched sites. Across just the first 15 rows the close-up gave .82, compared with .09 in the moving shot. The real oil can maintain a streak locally. Both alignment and sampling affect its apparent persistence. Test how long each hair continues to deliver a distinct film through the turn and release. Widening a deposit alone can leave the same bands running too far. [Registered profiles and ±2-pixel sensitivity](evidence/flick-sections/closeup.json)

### Which tips keep supplying the bands?

The replay records each deposit and its contributing hair. Six three-pixel-wide cross-sections follow the loaded passage into the lift. Within each section we sum direct tip volume per hair and normalize to one. The common share between two sections is the sum of the smaller share from each corresponding hair. This compares which hairs supplied the paint and includes the full painted width. The camera comparison above measures visible brightness in a smaller registered window.

On the prepared support the common share between rows 75 and 105 was 95.4% with the earlier loaded flat and 95.8% with the revised flat. The revised light flat gave 79.2% on prepared ground and 92.3% on smooth ground. The revised wet and set overpainting runs began with the same stripe height within 0.001 µm on each support. Their common shares on the prepared surface were 96.8% and 95.4%. On the wet stripe the direct tip deposit at row 120 was only 0.10 native volume units, against 0.44 on set paint. This accounting excludes the flank, the film between hairs and displacement. It describes one gesture. [Per-hair volumes on both supports](evidence/flick-sections/tip-duration.json)

The loaded brush kept drawing on nearly the same hairs through the body under both tip rules. All 23 depositing tip centers could be tracked across both body sections. On prepared ground they traveled 26.05 camera pixels to the left on average, with only 0.82 pixels RMS deviation from their common travel, weighting by the smaller of the two deposit shares. The earlier rule also gave 0.82 pixels. The adjusted width softened the bands while the centers followed almost the same paths. At the end of the lift the effective number of contributing tips (inverse sum of squared volume shares) fell from 21.7 at row 105 to 7.4 at row 150 with the revised flat on prepared ground. The next question is whether neighboring loaded hairs move sideways relative to one another enough during the turn. Capture their wet footprint and newly exposed paint together. The source film shows the finished streaks but does not resolve individual hair identities.

## What changed in the artist brush

The brush already tracks exterior coating and paint between neighboring hairs, along with paint in the tips and bellies. The new `wet_tip_shape: "exterior_fraction"` uses the ratio of exterior to total group paint when forming each wet tip footprint. A brush supplied mostly from inside can leave a broader passage. An exterior-dominated group can still print a narrow streak. The existing dry-tip narrowing remains active during depletion. Earlier studies that omit the setting select the earlier tip law. An eight-action journal created on the preceding build reopened and forked with its original revision identity. Rendering its saved study on each build gave identical pixels and tracer accounting. [Implementation](../../engine/src/bristle.cpp) · [Prior-journal verification](evidence/flick-sections/prior-journal.json)

Running the revised rule from the first contact reduced whole-mark contrast error on all four filmed flicks, by .0002 to .0036. The fourth body rose from .693 to .710 against 1.025 filmed. Its broken tail stayed at 27 pixels against 22 filmed. The second tail shortened from 38 to 37 against 51. The main visible gain is in the loaded interior. Its periodic bands and pale lower film remain evident. These four gestures come from one recording and have been inspected during development. [Four whole strokes, contact sampling and two-print results](evidence/flick-sections/followthrough.json)

On the loaded prepared crossing through fresh blue, the revised flat picked up 45.28 native volume units of donor, compared with 46.75 before. Its two subsequent prints contained 24.64 and 11.06 units, compared with 25.03 and 11.48. Those paired runs held the painted donor stripe fixed. Using the revised law to lay down the donor as well as to cross it gave 45.97 units carried and 24.87 / 11.19 on the two prints. The equal-height set donor yielded zero. On the lightly loaded crossing, the two models each carried about 49.95 units of wet blue away. The isolated two-hair crossing also retained a sampling dependence. At 50 µm grid pitch, reducing travel per sample from .4 to .1 native length units changed downstream blue from .656 to .635 for the revised brush. Paint and pigment balanced within .000012 native volume units across 48 single-hair, coincident-hair, mirrored, grid and travel-step controls. [Transfers and controls](evidence/flick-sections/followthrough.json)

With the revised tip, the registered loaded tail patch contained paint throughout on both grounds. Remaining backing contrast was 39.8% on smooth and 41.9% on prepared, with surface-height spans of 3.27 and 54.64 µm. In the prepared body, remaining backing contrast was 3.9% loaded and 39.1% lightly charged. The wider tip therefore changes local thickness and hiding power while the underlying relief can still show through a continuous coat. [Matched bare, fresh and set coupon fields](evidence/flick-sections/coupon-lift.json) · [Full marks and ending details](evidence/flick-sections/Coupon-lift.png)

## Separate photographs and operating checks

On thirteen previously studied Princeton red-over-blue oil pairs, we fixed the donor pass, supplied the receiving brush with the same charge, and changed its wet tip law. Far-wake apparent blue rose from .153 to .165 against .342 photographed. Mean per-mark far-wake RMS error fell from .252 to .248, improving nine marks. Mark 18 regressed from .128 to .139. Near-wake error improved on eleven. These scores use reduced registered images and cover pigment appearance on clean parts of the wake. The twelve separate clean-brush smudges had identical near and mid error scores under the two laws. A clean receiving brush does little to distinguish how a charged core releases. [Loaded pairs](evidence/flick-sections/loaded-crossings.json) · [Clean smudges and their profile errors](evidence/flick-sections/smudges.json) · [Native smudge details](evidence/flick-sections/Smudges.png) · [Princeton RealBrush](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php)

The original and revised configurations ran the same straight pull, pressure ramp, turn, depletion, overpainting and 60-second rest with the A–F physical-scale fixtures. On the 1× run the revised no-reload pull left 386.1 native units in the first 15 mm and 34.7 in the last 15 mm. Fresh donor reached both receiving prints, including through a thin intervening coat. Wiped, absent and set donors gave zero on both. In the prepared artist sequence the same two-print donor totals changed from 15.096 / 5.483 to 15.100 / 5.485. The resting field conserved total material to within .000002 native units in the revised 1× case. The stored absolute profiles and resolution spread are simulation results. [1× suite and artist sequence](evidence/flick-sections/suite-1x.json) · [2×](evidence/flick-sections/suite-2x.json) · [Strict replay regression](evidence/flick-sections/regression.json)

### Resolution of the standard gestures

Both tip rules completed all ten A–F cases on the raw-cotton fixture at all three material pitches. The table shows the revised tip. The two receiver footprints began free of donor. The wiped, absent and genuinely set controls left zero donor on both prints at every pitch. The strict version/replay report also reproduced exactly on this host. [Full 4× runs](evidence/flick-sections/suite-4x.json) · [All scales with the preceding tip](evidence/flick-sections/scale-comparison.json)

| Material pitch | Straight deposit | Final 15 mm of the no-reload pull | Blue on two clean prints | Resting top-surface span at the midpoint, 0 → 60 s |
| --- | ---: | ---: | ---: | ---: |
| 200 µm | 24.67 | 34.69 | 24.21 / 11.64 | 151.9 → 143.6 µm |
| 100 µm | 25.19 | 39.25 | 25.47 / 12.31 | 164.9 → 161.4 µm |
| 50 µm | 25.50 | 41.90 | 25.95 / 12.65 | 186.0 → 173.9 µm |

Paint amounts are in native volume units. The fine grid leaves 21% more paint in the depletion tail than the coarse grid, and 9% more blue on the second print. The preceding tip showed a similar tail difference. The material pitch is part of the configuration a painting must save.

Resting relief is the 5th-to-95th percentile span over a full transverse section of the *top* of the paint, obtained by adding thickness to the sampled ground at each site. The section lies at x = 7.500, 7.550 or 7.525 mm on these grids. At 50 µm pitch the local film-thickness span rose from 26.9 to 40.9 µm while the top became flatter, consistent with paint accumulating in valleys. The whole field lost less than one millionth of a native unit during that wait. The bare-ground span itself rose from 144.5 to 184.5 µm across the three grids. Even after averaging the fine top profile into 200 µm row intervals its final span was 156.8 µm. These numerical results leave the physical time course on a particular primed specimen open.

## Where to measure a real pull

A matched-charge simulation gives a specific place to look. The 3 mm flat starts with 2 mg at an assumed density of 1.25 mg/mm³, presses at command .65 and travels at 20 mm/s. The trials vary the amount offered to the outside (5% or 40%), internal tip loading, support, and a 0 or .16-second delay. Every comparison begins with the same realized inventory for both laws. Each tip width below is the RMS lateral distance of direct tip deposits from that hair’s centroid on each sampled row, weighted by deposited volume. The logged physical units depend on the assumed material scale. [Matched charges, stores and prints](evidence/flick-sections/matched-charges.json)

| Prepared pull with 40% offered outside, measured from touchdown | Earlier effective radius | Revised effective radius |
| --- | ---: | ---: |
| 0.8–1.8 mm | 37.3 µm | 60.3 µm |
| 3.9–5.4 mm | 37.6 µm | 39.3 µm |
| 7.15–8.15 mm | 34.0 µm | 34.1 µm |

This immediate tip-first load actually places .76 mg at the tips, .44 in the belly and .80 outside. Across 100, 50 and 25 µm material pitches the predicted early increase was 20.2, 22.9 and 23.7 µm. The two models left 1.523 and 1.521 mg on the brush at the end of the 50 µm trial. With 5% offered outside, their early widths differed by less than .02 µm. End weights and mid-stroke profiles alone would be poor ways to select the tip law.

One laboratory example gives a way to measure this directly. Banerjee deposited silicone-oil stripes on lithium niobate, using a dipped PTFE fiber for lower-viscosity oils, and tracked the cross-section as the stripe spread. The study reports typical initial contact widths of 0.1–0.2 mm across its deposition experiments. That edge-to-edge width and our per-hair RMS radius measure different quantities. Retain the wet profile, acquisition time and bare-surface registration so both width measures can be computed for the same artists’ oil. [Banerjee, §§3.9 and 4, deposition and interferometry](https://irep.ntu.ac.uk/id/eprint/40619/1/10183047.pdf)

For a physical test, weigh a tip dip and a belly-loaded brush to the same gross charge on smooth and documented primed coupons. Record the loaded tuft before landing and the footprint under steady pressure and through lift. Register the first two millimeters of the painted band to the bare ground at a sampling pitch fine enough to resolve a roughly 20 µm width difference, then compare the later section and two receiver prints. In regions where hairs overlap, compare the observable combined wet-height profile. Per-hair widths require resolved hair positions and distinguishable transfer. The oil film’s broad bands, sharp grooves and late breakup remain the physical target. [Registered capture procedure](Registered-capture.md)

Reproduce from the repository root in the benchmark Python environment. The filmed comparison checks the movie digest. The Princeton tests use the authors’ RealBrush archive.

```sh
python3 bench/flick_sections.py /path/to/thurman.mp4
python3 bench/flick_closeup.py /path/to/thurman.mp4
python3 bench/flick_section_smudges.py /path/to/RealBrush.zip
python3 bench/flick_section_crossings.py /path/to/RealBrush.zip
python3 bench/flick_track_duration.py
python3 bench/weighed_tip_sections.py
python3 bench/weighed_tip_sections.py --export /tmp/early-band.json
python3 paint.py render /tmp/early-band.json /tmp/early-band.png
python3 bench/flick_section_suite.py 1
python3 bench/flick_section_suite.py 2
python3 bench/flick_section_suite.py 4
python3 bench/flick_scale_summary.py
python3 paint.py regress --strict-reference
```
