# Measuring a flat brush through pickup and two landings

This headless build adds area integration where an individual bristle touches a canvas cell. The experiment follows the paint on each bristle from a wet stripe through two separate receiving coupons. It compares numbered hairs, paint mass and registered marks, and it reruns twelve photographed oil smudges. [Six-gesture results](evidence/stroke-suite.json) · [Physical smudges](evidence/Real-oil-smudges.png) · [Engineering roadmap](../paint-physics/Progress.md)

## What the brush picks up and what it prints

Each grid lays its own donor stripe and makes its own wiped-brush crossing. At stroke boundaries the experiment can exchange the complete brush between the coarse and fine replays. This includes each hair's position, four paint stores and their composition. Each recipient keeps its canvas, clock, previously painted coupons and untouched receiving area. Every exchange balances the explicitly imported and exported stock. An ordinary same-grid replay reproduced the preceding release's two saved donor fields cell for cell on all three grids. The current diagonal runs also agree with the ordinary wet-crossing ledger. [Native interchange fixture](bench/exchange.cpp) · [Reproducible branching experiment](bench/interchange.py) · [Stored control replays](evidence/center/exchange.json)

The coarse, medium and fine pitches are 200, 100 and 50 µm respectively. The fine cells are averaged into the same 200 µm rectangles, preserving area and volume. To compare *where* the donor went, each landing is then given unit total. Half the sum of absolute cell differences gives the fraction of donor that would have to move between cells to match the two shapes. Comparing actual mass separately exposes changes hidden by normalization. The first landing is measured just after it prints and again after the second landing. [Donor fields and all grid paths](evidence/current/exchange/donor.npz) · [Amounts, footprints and bristle states](evidence/attribution.json)

The crossing contributes changes in the source stripe and in the paint leaving on the brush. A landing contributes contact with its receiving terrain, paint release, local pickup and any leveling during that interval. To partition the net difference, the analysis changes one stage at a time and averages the signed cell changes over every possible order. It also reports each individual switch with the other stages fixed. A contribution can cancel one from a different stage. [Calculation](bench/compare.py) · [Spatial comparison](evidence/Where-donor-moves.png)

| Coarse against fine on measured cotton | Earlier rule | Integrated contact |
| --- | ---: | ---: |
| First landing shape difference at release | 4.07% | 4.03% |
| Second landing shape difference at release | 5.61% | 5.55% |
| First landing donor amount, fine relative to coarse | +0.74% | −0.05% |
| Second landing donor amount, fine relative to coarse | +3.08% | +2.10% |
| Total donor carried out of the crossing, fine relative to coarse | −0.89% | −1.62% |

With the new rule, the crossing accounts for 52% of the first mark's net shape difference and the first landing for 48%. On the second mark, 46% traces to the crossing, 4% to the intervening landing and 50% to the final landing. The direct per-bristle trace locates the most affected strip at 8.0–8.2 mm across both coupons. Two central hairs, 74 and 75 in ferrule order, account for most of its signed change. The medium-to-fine comparison on the second mark slightly worsens, from 3.91% to 3.94% on common 200 µm cells. [All single-stage switches](evidence/attribution.json) · [Per-bristle transfer totals](evidence/stroke-suite.json)

Keeping the new contact rule, seed and gesture fixed, a flat support gave first- and second-landing differences of **0.38% and 1.60%**. Retaining the cotton relief up to 1 cycle/mm and tapering it to zero at 2 cycles/mm gave **1.18% and 2.11%**. The full digitized relief gave **4.03% and 5.55%**. These figures compare the first coupon after both landings and the second at release. They show sensitivity to fine weave geometry. Smoothing also changes the physical terrain presented to the donor and receiving brush. [Terrain experiment](bench/ground_bandwidth.py) · [Ground measurements and controls](evidence/current/terrain/smoothed-4x.json)

I also replayed the exact same hair paths over two samplings of the bare ground, holding the film height and commanded pressure fixed. On the first landing the coarse relief put hairs 74 and 75 in solid contact throughout their sampled travel. The 50 µm relief put them in contact for 92.2%. The corresponding deficit on the second landing was 4.1 percentage points. These are calculated tip/interface decisions on a measured weave. The next native test should retain fine solid heights beneath a coarse paint cell and sample finite contact over the crests and valleys. Repeat against the flat and filtered controls, then measure whether contact on a particular primed canvas actually changes at those positions. [Fixed-path control and uniform-film variants](evidence/fixed-path-contact.json)

Extending the check over a finite nominal tip gives the same direction. On the first landing the fine relief supports approximately 96.6% of hair 74's weighted footprint and 91.4% of hair 75's. The coarse relief gives 100.0% and 99.5%. The calculation integrates the parabolic contact weight on each identical moving disk. It also repeats the calculation with a uniform 5 or 20 µm height added to the interface and with two numerical quadrature densities. This isolates geometric contact before applying the brush's transfer and color laws. [Component calculation](bench/crest_contact.py)

## Integrating the contact area

The earlier rule evaluates the pressure footprint at each cell center. A subcell tip can miss all centers or hit one near its maximum. The opt-in rule integrates the same compact tip, elliptical flank, peeling sheet and wet-foot shapes over the cell. It integrates the strip between hairs with a separable triangular footprint. Interior polynomial moments are exact. At an elliptical boundary it integrates vertically to the contact edge and applies four-point quadrature over horizontal intervals split at the axis and edge intersections. Paint supply, surface acceptance and the distance a hair travels still bound transfer. A footprint partly off the support loses the off-support contribution. [Native contact rule](agent/src/footprint.hpp) · [Brush and canvas exchange](agent/src/bristle.cpp)

For a circular tip of radius 0.36 material units on the coarsest grid, moving the center through 81 subcell positions made the previous integrated weight range from zero to 4.68 times its analytic value. The area rule's worst relative error on that tip was 0.026%. Tests also exercise narrow oblique flanks, peeling sheets, centered half-footprints and contacts just outside the canvas. A separate dense two-dimensional sampler checks the distribution inside individual cells. The earliest trial used one four-point interval across a whole narrow diameter and missed its integral by 0.159%. Splitting the integration at the axis corrected that failure. [Analytic and dense-sample controls](evidence/quadrature.json)

## Comparison with physical marks

Mark 04 in the RealBrush oil collection spans 0.736 brush widths at the registered 12% contrast cutoff. The previous and candidate modes give 0.788 and 0.787. Mark 08 spans 0.403 in the scan and 0.781 and 0.783 in the two replays. Mark 11 spans only 0.129 in the scan and about 0.75 in both replays. Across twelve marks, mean absolute width error rose from 0.173 to 0.174 brush widths. Mean near-stripe color-profile error decreased from 0.159 to 0.158. The benchmark keeps assumed pressure, load, path and optics fixed between the two modes. The photographs record visible color. Their individual starting mass, contact patch and wet thickness are unknown. [Registered before and after](evidence/Real-oil-smudges.png) · [All twelve candidate marks](evidence/current/smudges/all-1x.json) · [RealBrush paper](https://gfx.cs.princeton.edu/pubs/Lu_2013_RPW/Lu_2013_RPW.pdf)

On the slow filmed lift, a dark rim appears on 18 of 29 eligible sections. Both engine modes give 29 of 29. The Bizarro slow sample was too faint to yield eligible sections. On the quick lift the real mark had zero dark sections out of 29 and the new engine zero out of 24. The footage and Bizarro captures are registered at nominal brush width. [Same endpoints side by side](evidence/Filmed-lift.png) · [Measurements](evidence/current/lifts/rim-measurements.json) · [MoMA studio demonstration](https://www.youtube.com/watch?v=r7sJ_WNiSrs&t=535s)

Gülzow and colleagues observed a residual bend in four sizes of water-wetted nylon brush after pressing, holding for ten seconds and retracting. Median offsets from the tool axis were about 1.05, 1.80, 2.25 and 1.95 mm. I projected the approach onto the native surface and swept four normalized pressures at two resolutions. Reversing the approach direction changed the simulated tip positions during contact. At release, all hairs in each mirrored pair returned to the same lateral positions. The physical measurement used calipers at the brush tip. The simulation measures direction-dependent displacement per hair and at the tuft centroid. A free-length rule fitted on the three smaller brushes predicts 2.80 mm for the largest brush against its 1.95 mm median. The target oil brush needs its own unloaded shape, time off the surface and first new footprint. [Published experiment, Appendix A](https://graphics.uni-konstanz.de/publikationen/Guelzow2020RecentDevelopmentsRegarding/paper.pdf) · [Digitized measurements](evidence/guelzow-deflection.csv) · [Mirrored native strokes](evidence/deflection-model.json) · [Held-out brush sizes](evidence/deflection-size-check.json)

## All six gestures and the agent replay

The matched straight pull, increasing pressure and lift, turn and reversal, depletion pull, wet crossing and timed ridge rest ran at 1×, 2× and 4×. On the 4× light pull, 59.45% of deposited paint in the measured strip went to the highest quarter of the weave and 1.37% to the lowest quarter. The pulse and reversal both released every pressed tip. The no-reload pull delivered 939 native volume units in the first 15 mm and 108 in the last 15 mm. Because the brush enters the mark during the first interval, the second interval received the most paint. [Straight, lift and turn](evidence/current/gestures/pulls-4x.json) · [Ten depletion intervals](evidence/current/gestures/depletion-4x.json)

At 4× the two receiving coupons got 124.56 and 83.41 donor units after a direct wet crossing, or 33.71 and 20.68 through a thin intervening coat. Omitting the donor, wiping after pickup or waiting 900 simulated seconds before pickup gave zero on both coupons at all three grids. Eight- and sixteen-band donor experiments preserved the passive-label complement and kept bulk material and visible color invariant to which bands were tagged. During the separate timed rest the peak paint depth on one selected cross-section rose from 100.8 to 112.1 assumed µm as paint redistributed across the measured weave. A single cross-section can grow while other ridges flatten. [Five crossing controls](evidence/current/gestures/landings-4x.json) · [Rest fields at 0, 10 and 60 seconds](evidence/current/gestures/rest-4x.npz) · [All controls, both rules](evidence/stroke-suite.json)

Forking a loaded brush and instructing it to turn onto its edge 7.96 mm earlier shifted the visible narrowing 7.80 mm earlier at all three resolutions. At the assumed 2 µm depth threshold, the shifts were 8.2, 7.0 and 7.8 mm. Both branches reproduced exactly after a journal restart. Artist preference and physical accuracy are separate observations to collect on these stroke-specific edits. [Saved original and edited gestures](evidence/current/edge-gestures.json) · [4× fork result](evidence/current/feedback-4x.json)

## Scoring a physical crossing

The paired-coupon scorer accepts actual before/after weighings and, when available, a quantitative donor map aligned to the same physical rectangle. It uses the frozen volume scale from a separate development specimen, reports total and donor errors separately and compares shapes on whole common cells. A synthetic crossing from the public engine supplies both a perfect map and an equal-mass map displaced by 0.4 mm. The scorer detects the second discrepancy. It also reports missing field coverage and unknown donor fractions. The 40 µm per native depth unit used in these cotton runs remains an assumed scale. A held-out prediction of a particular oil requires independently measured density, force, source film, surface preparation and deposition. [Capture and scoring instructions](../paint-physics/Registered-capture.md) · [Manufactured control and measured quantities](evidence/paired-coupon-control/scored.json)

## Replay

From this directory, the native tool builds with a C++17 compiler. Rendering accepts a normal study. Add `"footprint": "cell_integral"` at the top level to opt in. Omitting the option preserves the center-sampled behavior. Three archived studies reproduce all their material fields and appearance on the public command. A journal restart and a fork replay the opt-in study exactly. [Public CLI and journal checks](evidence/public-controls.json) · [Gesture and saved configuration](evidence/current/gestures/scanned-pull.json)

```sh
python3 agent/paint.py build
python3 agent/paint.py render evidence/current/gestures/scanned-pull.json pull.png
python3 agent/paint.py measure evidence/current/gestures/scanned-pull.json pull.zip
```

The research scripts use NumPy, Pillow, Matplotlib and the earlier study fixtures in adjacent directories. The engine CLI uses Python's standard library. Run each command from this directory in the project's analysis environment. The two 4× wet-crossing groups take appreciably longer than the coarse groups.

```sh
python bench/quadrature.py
python bench/interchange.py --mode center
python bench/interchange.py --mode cell_integral
for s in 1 2 4; do
  for g in pulls depletion landings rest feedback stripes; do python bench/strokes.py "$g" "$s"; done
done
python bench/strokes.py smudges 1
python bench/scanned_marks.py
python bench/filmed_lift.py
for s in 1 4; do
  for m in center cell_integral; do python bench/landing_trace.py "$m" "$s"; done
  for g in flat smoothed; do python bench/ground_bandwidth.py "$g" "$s"; done
done
python bench/deflection.py
python bench/crest_contact.py
python bench/paired_coupons.py
python bench/compatibility.py
python bench/compare.py
python bench/study_summary.py
python bench/figures.py
```
