# Wet ridges on a steep ground

The headless engine can now calculate capillary pressure from the full slope of the wet surface. This matters where paint crosses the steep sides of a canvas thread. The new release also lets a saved stroke expose its pressure field and lets the solver choose its timestep from neighboring cells that can exchange paint. Both changes are selectable in a gesture document. [Headless brush](agent/paint.py) · [Ridge solver](agent/src/ridge.hpp) · [Replayable cotton study](evidence/graph-faces/scanned-pull.json)

## What happened on the same brushstrokes

![Earlier and new paint depth on the same measured cotton, a common transverse section, and the two donor landings](evidence/Ridges-and-pickup.png)

The 50 µm comparison uses the same mapped cotton, flat, load, motion and 60-second rest. The wet surface’s RMS slope after that rest was 0.340 with the small-slope equation and 0.350 with full curvature. Along the section 7.425 mm from the coupon edge, a local difference in paint depth reached about 33 µm using the assumed paint-depth scale. On a separate crossing, the wiped brush left 124.69 and 83.46 units of donor on its following two landings with the earlier model. The new model left 124.52 and 83.40. The tests with a missing donor stripe, an intervening wipe or a set stripe all returned zero donor at both landings. [Six gestures at three resolutions](evidence/stroke-summary.json) · [Before](evidence/small-peak/rest-4x.npz) · [After](evidence/graph-faces/rest-4x.npz) · [Wet, overcoated and negative controls](evidence/graph-faces/landings-4x.json)

On the full cotton square at 50 µm, the summed absolute change in the 60 s paint-depth field was 4.38% of deposited volume. Both solvers also act during the pull, so their surfaces already differ at release. The earlier pull and rest took 192,331 explicit steps and 1,149 CPU seconds. The new mode took 54,226 steps and 345 CPU seconds on the same arm64 host. A long fine-grid session remains expensive. [Earlier 4× run](evidence/small-peak/rest-4x.json) · [New 4× run](evidence/graph-faces/rest-4x.json)

The cotton heights are measured. The paint scale of 40 µm per depth unit, effective normal brush travel and material parameters in this gesture are assumptions. The engine still pins the outside of a deposit when the neighboring cell is dry. The finer grid also resolves steeper thread walls and different bristle marks. The wet RMS slopes at 60 s were 0.180, 0.243 and 0.350 at 200, 100 and 50 µm spacing. Fixed-resolution replay is reproducible. A grid-independent wet profile and a registered oil-on-canvas prediction remain open. [Cotton source and preparation](../flat-oil-ground/README.md) · [200 µm](evidence/graph-faces/rest-1x.json) · [100 µm](evidence/graph-faces/rest-2x.json) · [50 µm](evidence/graph-faces/rest-4x.json)

## What changes after pickup

![Two successive simulated donor footprints and the spatial changes from curvature and grid resolution](evidence/Donor-after-crossing.png)

I saved the whole donor field on each landing and reproduced the original wet-crossing totals at every checkpoint. At 4×, changing curvature and timestep shifts the distribution of 0.37% of the first landing’s donor and 0.16% of the second landing’s donor after normalizing each mark to the same mass. Changing the new engine from 1× to 4× shifts 4.08% and 5.61%, even after the fine cells are averaged into the identical 200 µm areas. On the second landing, the length containing the central 90% of donor changed only from 9.34 to 9.40 mm. Similar reach hides a larger difference in the tracks. These are repeatability measurements. A physical crossing with a registered donor map and two weighed receiving surfaces is still needed to establish which tracks are closer to real oil. [Spatial results, widths and amounts](evidence/pickup-shape.json) · [New 4× donor fields](evidence/donor-graph-4x.npz) · [Earlier 4× donor fields](evidence/donor-small-4x.npz)

## A physical test for the leveling law

![Measured and predicted coating waviness, including an independent formulation and shorter ridge spacings](evidence/Timed-coatings.png)

Wang and colleagues measured fresh ridges left by a spiral applicator on acrylic panels. I digitized selected plotted means for waviness, film height, wavelength, viscosity and solvent content. Their model formulation S2 and commercial formulation used the same nominal 3.7 mm spacing. The authors obtained viscosity separately on solvent-matched samples after a prescribed shear history. Their optical measurement takes about 15 seconds, long enough to matter during the fastest part of leveling. The plotted points and their acquisition time limit the accuracy of an inferred early rate. [DTU publication](https://orbit.dtu.dk/en/publications/leveling-kinetics-of-coatings-with-solvent-evaporation-and-non-ne/) · [Thesis, chapter 7](https://backend.orbit.dtu.dk/ws/portalfiles/portal/163009977/PhD_Thesis_Xueting_Wang_final_version_for_print_fil_fra_trykkeri_1.pdf) · [Figure 7.8 marker positions and units](evidence/wang-timed-coatings.csv)

The native solver started each coating at its own first measured waviness and mean thickness. A model with viscosity but no yield used the first S2 interval to fit one mobility coefficient. A second model used the first two intervals, ending around 45 s, to fit mobility and a yield threshold. Each used measured thickness and viscosity changes to update the speed of flow. I froze the fitted parameters before scoring the remaining S2 times and the separate coating. This is a retrospective split of published curves. The table gives mean absolute error in Wa on the 64-cell grid. The S2 score uses eight later points. The commercial score uses nine points following its starting observation. [Native predictions and refinement](evidence/timed-coatings.json) · [Fitting code](bench/coatings.py)

| Model | Later S2, µm | Commercial coating, µm |
| --- | ---: | ---: |
| Fixed initial viscosity and thickness | 1.32 | 12.23 |
| Measured viscosity and thickness histories | 1.30 | 7.69 |
| Measured histories with fitted yield | 0.18 | 10.82 |

S2 rose from about 1.19 µm at 91 s to 1.56 µm at 376 s. The yield-limited prediction kept falling and reached 1.13 µm. At 338 s on the commercial coating the same parameters predicted 2.14 µm against 15.28 µm measured, with about 1.10 µm replicate standard deviation read from the figure. The chart includes whiskers wherever both caps can be distinguished from the printed marker. The fitted threshold describes part of one relaxation curve. An independent yield measurement is necessary to identify the mechanism. Both industrial formulations lose solvent and can develop structure. The native comparisons use a spatially uniform mobility history proportional to `H(t)³/η(t)`. The numerical film conserves volume and holds the yield threshold fixed within each run after scaling for its initial depth. Predicting solvent loss or the change in mean film thickness would require additional material state. [Model assumptions and results](evidence/timed-coatings.json) · [Published comparison](https://doi.org/10.1016/j.porgcoat.2019.03.033)

An independent wavelength check used a third formulation, S1, with the same 300 µm target wet thickness and three repeats at each spacing. I allowed the entire observed 3.7 mm curve over the first 68 seconds to set the rate, then predicted the 2 mm and 1 mm ridges from their own measured starting heights using zero yield stress. At 68 s the calculation gave 0.11 and less than 0.01 µm. The measured values were 5.71 and 1.99 µm. Doubling the grid resolution or using 250 µm for the mean film depth leaves that discrepancy. [Figure 7.5 data](evidence/wang-wavelengths.csv) · [Held-out wavelength predictions](evidence/wavelength-predictions.json)

The 1 mm ridge spacing is only about three times the nominal mean film depth. An independent calculation used the no-slip finite-depth Stokes solution for small Newtonian ripples. With the same long-wave measurements, it predicted 1.30 µm at 2 mm spacing and less than 0.01 µm at 1 mm spacing. Accounting for film depth explains some of the over-leveling at 2 mm. Different measurement filters, initial profile shape, material recovery and the instrument floor can now be investigated with the paint-specific capture. [Gilormini and Teyssèdre, equations 7 and 12](https://sam.ensam.eu/bitstream/handle/10985/7394/PIMM-ProcA-Gilormini-2013.pdf?isAllowed=y&sequence=3) · [Finite-depth implementation](bench/wavelengths.py) · [Capture plan](../paint-physics/Registered-capture.md)

The physical comparison can now account for what the scanner sees while paint is moving. The headless exporter samples paint depth at requested times after release. The scorer reads a registered scanner line forward, backward or with only an acquisition window known. An 18-second synthetic sweep produced a 2.20 µm RMS error when scored entirely at its midpoint. The sample-time calculation recovered the known surface to roundoff. [Exporter](bench/predict_profiles.py) · [Public scoring and capture method](../paint-physics/Registered-capture.md) · [Timing control](../paint-physics/evidence/scan-timing-check.json)

## Numerical behavior and headless replay

The graph option uses the negative divergence of the normalized surface slope. It includes ground, bound paint and both mobile coats. Each shared face has one normal. One-cell halos supply the transverse derivatives at the active border. Paint flux, wall shear and the existing Bingham threshold then use that pressure. The pressure export carries model depth per squared lateral unit. Multiplication by surface tension and the physical depth unit divided by the squared length unit converts it to pascals. Replacing the curvature operator leaves the shallow-layer velocity approximation in place. [Production implementation](agent/src/ridge.hpp) · [Film geometry in a lubrication model](https://doi.org/10.3390/fluids10020030)

The optional timestep uses the largest cell sum of the neighboring wet-face mobilities, including faces that currently have zero flow. The step size comes from a conservative bound for the linear small-slope problem with frozen Newtonian mobility. An isolated, immobile drop then has no effect on the timestep of a distant wet pool. The nonlinear update retains its donor outflow limit and has separate refinement tests. On the thick stripe with 0.10 s of rest at 4×, keeping graph curvature and changing just the clock reduced 11,136 steps to 9,021. Final paint-depth fields differed by 0.00011% of deposited volume in summed absolute cell differences. Changing just the curvature under the old clock gave 1.94%. A further halving of the timestep moved the result toward the quarter-step reference on all three grids. [4× factorial comparison](evidence/clock-4x.json) · [2×](evidence/clock-2x.json) · [1×](evidence/clock-1x.json)

Manufactured checks exercise an axial and an oblique ripple, a dry border, a border touching two walls, a flat wet interface over a corrugated bed, partial yield, full arrest and an isolated wet drop. On the sealed, striped film, relative volume drift was below 10⁻¹² and tracer drift below 6 × 10⁻⁸. The pressure used by the solver matched its exported pressure throughout the active region and halo. On the public scanned study an independent stencil matched the pressure plane within 4.8 × 10⁻⁷ in model units. A journal restart and a fork replayed the same complete measurement byte for byte. Earlier unmodified A–F gestures matched saved material fields and profiles at 1×, 2× and 4×. [Native film controls](evidence/solver-controls.json) · [Journal and crop tests](evidence/journal-controls.json) · [Legacy 4× replay](evidence/unmapped-4x.json)

For an agent feedback test, two strokes forked after loading the same flat. The second turned toward the edge 7.96 mm earlier in the same path. Its visible paint band reached half width 8.0, 7.8 and 7.8 mm earlier at 1×, 2× and 4×. Width counts the marked portions across each section, excluding gaps. The narrowing must persist for 0.8 mm of travel. At the 1 µm assumed depth threshold the corresponding shifts were 8.0, 7.0 and 7.8 mm. The measured contact-width shift in the simulation was 7.96 mm on every grid. Each branch reproduced its own material fields after restart. Physical footage of this gesture and an artist’s preference remain open. [Pose schedules](evidence/edge-gestures.json) · [1×](evidence/edge-feedback-1x.json) · [2×](evidence/edge-feedback-2x.json) · [4×](evidence/edge-feedback-4x.json)

## Reproduction

From this directory, use the public tool with Python 3 and the included macOS arm64 binary, or build the native C++17 library on the host. A mapped ground supplies the ratio of paint-depth to lateral units for graph curvature. For an unmapped study, supply a positive `leveling.depth_to_length`. Select `curvature: "graph"` and `step_control: "face_mobility"` in `leveling`. `timestep_fraction` between 0.000001 and 1 refines the time step. Existing studies retain the small-slope equation and peak-based clock by default. Prior native releases stay alongside this one for their journals.

```sh
python3 agent/paint.py build
python3 agent/paint.py render evidence/graph-faces/scanned-pull.json pull.png
python3 agent/paint.py measure evidence/graph-faces/scanned-pull.json pull.zip --trace-ms 15
```

The research checks were run with Python 3.12, NumPy, Pillow, Matplotlib and a C++17 compiler. Figure extraction also uses Poppler’s `pdfimages`. The adjacent ground and earlier engine directories provide the shared data and compatibility studies. The digitizer checks the two embedded figure panels by their decoded pixels. Individual fields, times, coordinates and results are included beside the charts.

```sh
python3 bench/controls.py
python3 bench/verify_replay.py
python3 bench/read_wang.py /path/to/wang-thesis.pdf
python3 bench/coatings.py
python3 bench/wavelengths.py /path/to/wang-thesis.pdf
for scale in 1 2 4; do
  python3 bench/series.py rest --geometry small --clock peak --scale "$scale"
  for group in pulls depletion landings rest; do
    python3 bench/series.py "$group" --scale "$scale"
  done
  python3 bench/clock_comparison.py --scale "$scale"
  for geometry in small graph; do
    python3 bench/pickup_shape.py --scale "$scale" --geometry "$geometry"
  done
  python3 bench/edge_feedback.py --scale "$scale"
  python3 bench/verify_replay.py --legacy "$scale"
done
python3 bench/summary.py
python3 bench/pickup_shape.py
python3 bench/report.py cotton
python3 bench/report.py coatings
python3 bench/report.py pickup
```
