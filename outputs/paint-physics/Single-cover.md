# Picking up a freshly uncovered oil film

A clean flat used to pass over an uncovered wet film and carry away zero blue if the paint still occupied the engine’s lower wet layer. On the same simulated 16 µm film at 4× it now carries away **0.232 mg**. An identical film placed in the upper wet layer gives the same cell-by-cell exchange. A fully set control gives zero pickup.

![Signed blue exchange on the same simulated 16 µm film and donor masses on subsequent clean prints](evidence/single-cover/Blue-pickup.png)

The dotted lines bound the starting stripe. The brush moves upward. Blue on the map means it removed donor paint there. Red means it left some of the recovered blue farther along the stroke. The colors show signed mass. The chart on the right follows a separate gesture with two red covers and two remote prints.

## Blue through one red pass

The prescribed stripe spans 13.0 × 5.2 mm on the existing analytic ground. Each trial counts blue leaving each canvas cell, blue returning to it, blue on the brush, and blue collected by the wipe. The red flat carries 8 mg and follows the first cover from the saved wet-crossing study. The empty-brush control follows the same path without loading. Pressure, motion, bristles, ground and seed match across runs.

| Prescribed film | Blue on red brush at 1× (mg) | 2× | 4× | Summed absolute difference in the 1× and 4× pickup maps (mg) |
|---|---:|---:|---:|---:|
| 4 µm | 0.05052 | 0.05004 | 0.04881 | 0.00620 |
| 16 µm | 0.18007 | 0.18273 | 0.18221 | 0.01048 |
| 48 µm | 0.46925 | 0.46400 | 0.45716 | 0.04149 |

The 16 µm film initially contains 1.601 mg of blue. At 4× the loaded brush picks up 0.258 mg gross and puts 0.076 mg back. The local material balance closes to within 0.000002 µg per native cell across the uniform-film trials. Equivalent upper and lower starting films give identical net pickup maps at all nine thickness/grid combinations. Dividing each film equally between the two stores changes the whole map by less than 0.00007 µg in summed absolute difference. All mass maps are integrated onto common 0.2 mm squares before comparison.

Two further 16 µm mean films alternate bare ground with 32 µm ridges over the patterned part of the stripe. At 4×, pitches of 0.2 and 0.8 mm give 0.17838 and 0.17896 mg on the red brush. The uniform film gives 0.18221 mg. These regular ridges produce a small change in integrated pickup under this gesture. The maps preserve where that pickup occurs. [Trials and controls](evidence/single-cover/exchange.json) · [Signed donor maps](evidence/single-cover/net-pickup-mg.npz)

## Where the larger error enters a painted crossing

For each red cover, the receiver also crossed a bed made by actual simulated strokes. Copying a coarse bed onto a finer grid preserves each layer’s depth, pigment and age. This lets the crossing run at 4× before the bed itself is rebuilt at 4×.

| Blue removed by red brush (mg) | 1× bed and brush | Same 1× bed, 4× brush | 4× bed and brush |
|---|---:|---:|---:|
| First cover | 1.443 | 1.431 | 1.325 |
| Second cover | 1.099 | 1.080 | 0.929 |

On the first cover, refining the brush calculation over a frozen bed explains 0.012 mg of the 0.118 mg change. Rebuilding the blue stroke on the finer grid explains the remaining 0.106 mg along this refinement path. The same split for the second cover is 0.019 and 0.150 mg. The discrepancy is already present in how the blue stroke is prepared. [Stage exchanges](evidence/single-cover/painted-covers.json)

The decisive control fixes the red brush and grid at 4×, gives each blue stripe **2.939 mg** of fresh mobile pigment, and changes only the spatial distribution of that pigment. On the native fine film the brush removes **1.330 mg**. Averaging that same film over 0.2 mm squares while conserving volume raises pickup to **1.426 mg**. The independently painted coarse stripe, copied onto the same grid and matched in mass, gives **1.428 mg**. Averaging explains 98% of the coarse-versus-fine difference in this particular replay. The split between peaks and valleys inside a coarse cell materially changes how much oil the brush can reach.

![Transverse mobile-film thickness before overpainting and resulting pickup at equal initial mass](evidence/single-cover/Stripe-depth.png)

The section shows the original fields before matching total mass for the pickup trials. The footprint of a separate red-on-clean stroke defines a common 31.69 mm² region. A 30 µm depth cutoff retains 1.286 mg of mobile blue there at 1× and 1.231 mg at 4×. This cutoff describes the initial depth distribution. Actual contact varies by hair and time. All three controlled replays use fresh blue at the same age and omit previously bound material. [Profile, cutoff masses and matched-mass replays](evidence/single-cover/stripe-depth.json)

The first remote print now receives **3.688, 4.253 and 3.654 µg** at 1×, 2× and 4×. The second receives **3.114, 3.596 and 3.229 µg**. Agreement between the endpoints hides the 2× overshoot. Aging the undercoat, omitting the donor or wiping after pickup gave zero on both prints at 2×. [End-to-end ledgers](evidence/single-cover/crossings.json)

## Engine and calibration

Set `"pickup_layers": "workable"` inside a study’s `wet_rework` object. This enables contact with an uncovered lower layer and lets both previous wet strata support the sliding hair. Contact depth and any current cover still limit which pigment the brush can reach. The option is explicit so saved stroke documents retain their original exchange rule. The regression runs a journal fork, retry, export and fresh render with this option. [Regression receipt](evidence/single-cover/regression.json) · [Preceding release replay](evidence/single-cover/previous-journal.json)

Run `python bench/single_cover.py` and `python bench/cover_profile.py` with NumPy and a C++17 compiler, then `python bench/single_cover_plot.py` with Matplotlib to rebuild the figure. The prescribed film uses simulation dimensions and tracer density. Physical calibration still needs a registered wet thickness profile before and after a pass, the receiver’s pigment assay and repeated mass readings on the documented artist-oil setup. The existing force and wet-film studies supply separate comparisons on scuffed Mylar. [Measured trials and limits](Flat-brush-trials.md)
