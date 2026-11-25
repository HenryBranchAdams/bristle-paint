# Registered prepared-ground comparison

The saved ground in *Cutbank at Dusk* and *Last Tack* is the same 600 × 300 raster in the prepared-oil starter. The audit reconstructs it byte for byte from the repository's 300 × 300 cotton relief and reflects the second half across the 15 mm boundary. The recipes in the receipt carry the float32 raster and configuration hashes, the lateral pitch, the vertical datum, the canvas axes, and the mechanical and appearance roles. The smooth control replaces the samples with zero at the same datum and retains the ground settings, paper color, seed, brush settings and action sequence.

## What catches the light in Last Tack

![The sail and sky rendered with full, ground-only and paint-only relief. Below, the simulated and measured oil surfaces are lit in gray at the same physical scale.](evidence/prepared-ground-audit/last-tack-surface-origins.jpg)

The top row uses the finished revision 61 color in all three views. Only the height supplied to the renderer changes, from the native free surface to the bare ground and then to the difference between them (deposited paint thickness). The ground alone reproduces the distinctive pits in the sky and water. The paint alone shows finer tracks in the sail. At 50 µm spacing, the centered x and y slopes of the full surface correlate with the bare-ground slopes at 0.92 in the sky and 0.95 in the water. The native rectangles, given as x, y, width and height, are (48, 18, 198, 58) and (48, 225, 198, 55). The median deposited thickness is 22 and 23 µm respectively. [Revised painting and journal](../../paintings/last-tack/revision-30/README.md)

The lower panels each span 30 × 15 mm. Both use uniform sRGB gray (156), the same material, the front-on camera and the same key light (218° azimuth, 32° elevation) in the CPU relief renderer with `current-v1`. The right panel uses the central 600 × 300 samples of Ji and colleagues’ measured finished oil on canvas paper, starting at (900, 1350) in `fgp1.png`. The 95th-percentile slope magnitudes are close in these particular areas (0.52 simulated, 0.54 measured). Where the real mark bends and tails off, the highlights follow it. In the simulation the repeating ground carries through much of the image. The measured sample has a different support and gesture, and the authors filtered out large-scale curvature. It provides a visual reference for relief at this scale. [Scan and physical units](Measured-underpaint.md) · [Ji et al.](https://hinczlab.org/PDF/Ji2021.pdf)

A separate test scaled the starting ground heights about their datum to one quarter of their saved values, then replayed all 61 actions. Most of the pits receded. The broad color bands persisted even on a perfectly smooth control. Four sky passes and three main water passes cross the full width with the same 5.75 mm flat and constant pressure of 0.8. The quarter-height ground is an experimental sensitivity check. Choosing a physical ground amplitude requires a primed support of the intended kind at the intended scale. [Saved gestures](../../paintings/last-tack/revision-30/study.json.gz) · [Ground preparation](Prepared-canvas.md#provenance-and-scale)

To revisit the finished painting, capture the last state once. A new light or crop only needs the second command and a new output filename.

```sh
python3 paint.py relief-replay capture paintings/last-tack/revision-30/study.json.gz work/last-tack-surface/original --after 61 --at 61
python3 paint.py relief-replay still work/last-tack-surface/original work/last-tack-surface/still.png \
  --cpu --long-edge 1200 --light 218 32 --output-profile srgb-still-v1
```

## A quieter ground and a moving brush

![Matched sail details, thin drags, loaded turns and a close-up of the stroke edge before and after refining the ground and pressure sampling.](evidence/prepared-ground-audit/oil-surface-swatch.jpg)

Each of the six upper panels covers 14 × 9 mm at 50 µm native spacing. The two blue marks use the same 3 mm flat, blue paint and turning, lifting gesture. Only the load changes, from 0.16 to 0.90. The sail uses all 61 saved actions. The paired stills use the same front-on FFrames camera, exposure, material and lamp at 218° azimuth and 32° elevation. The bottom details hold the revised ground fixed and change the pressure calculation alone.

**How much of the ground could this paint cover?** In the stock sky and water windows above, the mean film is 23.4 and 24.0 µm. Even allowing paint to travel anywhere within each window, bringing a level film up to the 99th-percentile ground height would take 56.5 and 65.4 µm respectively. The calculation fills hollows up to a common level until the measured volume is exhausted. This gives the minimum possible surface variance for a fixed, rigid bed and nonnegative paint. In the measured 3.5 mm oil-on-linen section from Duivenvoorden et al., the same calculation admits a level surface with the observed 91.5 µm mean coating. The real coating still has relief. That specimen was applied by drawdown and first imaged ten days later. [Measured ground and oil surfaces](Prepared-canvas.md#how-a-thick-coat-changes-the-ground-pattern)

**Which peaks matter?** The new preparation suppresses narrow high points in the original cotton reconstruction, then applies the existing primer and tooth recipe. It uses a grayscale opening with a disk of 0.10 mm radius on the 50 µm grid. This radius is a trial choice. Broad relief, measured as RMS after Gaussian smoothing with a 0.20 mm standard deviation, is 6.56 µm on the stock ground, 6.68 µm on the new one and 1.64 µm on the quarter-height control. The highest prepared site falls from 682 to 57 µm. In the sky the revised painting still lays down a mean 23.5 µm of paint.

**Where do the dots along a loaded edge come from?** A straight pull on smooth ground has a 0.142 mm repeat at both 50 and 25 µm material pitch. The nominal distance between brush updates is 0.144 mm. At 50 µm pitch the ripple in the 5–9 cycles/mm band measures 2.08 µm RMS. Sweeping only the tip footprint gives 1.21 µm, disabling pressure gives 0.67 µm, and solving pressure and exchanging paint along the travel at intervals of at most 50 µm gives 0.025 µm. The last change shifts total paint on the panel by 0.26%. On the finer grid, intervals of 50 and 25 µm give 0.56 and 0.020 µm RMS. The swatch uses the existing swept-pressure setting at one native cell. [How the pressure calculation works](Swept-pressure.md)

**What is still missing in the brush?** Three registered cross-sections of Nic Thurman’s fourth oil stroke provide a separate photographic check. The fine bright and dark lines in the filmed stroke have a correlation of 0.46 between the first and last sections, after following their sideways travel. Using the recorded path and the prior fixed-angle reconstruction gives 0.87 on stock oil-fast and 0.84 with the new ground and pressure. Adding the change in shaft direction seen in the film gives 0.67. The real stroke carries distinct clumps of paint into a broken end. The simulated tracks remain more continuous and the end fades. The camera supplies projected shaft direction and photographed color. The individual bristle loads, axial brush rotation and wet height at these sites are unknown. [Registered oil close-up](evidence/flick-sections/Filmed-closeup.png) · [Registration and angle checks](Groove-direction.md) · [Swatch measurements](evidence/prepared-ground-audit/oil-surface-swatch.json)

New studio journals use this prepared surface and one-cell pressure stepping. The newer brush lift is compared on four filmed strokes. [Studio oil comparison](../../paintings/lemon-in-blue/README.md)

Run the historical controls with NumPy, SciPy and Pillow. Add `--painting` to replay the full painting and save the revised editable study. The blank starter works with an ordinary painting journal. [Benchmark](../../bench/oil_surface_swatch.py)

```sh
python3 bench/oil_surface_swatch.py work/oil-surface-swatch
python3 paint.py serve work/swatch-painting.sqlite --study work/oil-surface-swatch/blank.json
```

## What the peaks are made of

The largest saved *Cutbank* site, at (87, 119), maps directly to Figure 5a cell (87, 119). The sharp *Last Tack* sail site, at (332, 124), maps back to source cell (267, 124). Both peaks are present in the digitized, area-averaged figure before waviness subtraction and primer modeling. The registered stencils in the receipt show the raw digitization, high-pass cotton relief, modeled preparation, native ground, paint thickness and final surface. Local peak contrast subtracts the mean of the eight surrounding cells. Positive and negative heights are relative to the recorded datum. [Earlier Cutbank capture](../../integrations/web-viewer/README.md#apple-silicon-acceptance) · [Earlier sail capture](../../paintings/last-tack/revision-30/relief-peaks.json)

The true bare-ground amplitude at these points cannot be established from the published color figure. Figure 5a is a legend-encoded plot, decoded at about 2.62 µm per legend pixel before rebinning. The original instrument raster, invalid-pixel mask and per-peak measurement uncertainty are unavailable. The registry's paint and rendering comparisons cannot adjudicate whether a narrow source excursion is a fiber, a profilometer outlier or part of the figure encoding. The ground preparation uses a 0.20 mm Gaussian envelope, at least 12 µm conforming primer before tooth, a nominal 55 µm mean coat, and a 3 µm RMS modeled tooth at 0.05 mm smoothing. Those parameters describe the proxy. The 55 µm reference came from a different specimen and measures a section's primer thickness. [Cotton provenance and license](../flat-oil-ground/README.md#physical-references) · [Prepared proxy](Prepared-canvas.md#provenance-and-scale)

The slope tables report absolute x and y gradients and slope magnitude, expressed as rise/run. Bands use the existing registered, line-detrended Hann estimator along each axis and preserve the number of valid lines and frequency bins. The receipt separates ground-aligned gain from unaligned surface variation. At 50 µm, 100 µm is the native Nyquist wavelength. The mirror has duplicate edge values and reverses direction across the center, leaving a change in slope and repeating the same features in reverse order. The independent scan area is 15 × 15 mm, half of the 30 × 15 mm canvas.

The saved ground spans −23.95 to +32.12 µm over the central 90% of sites. The 99.9th percentile is +128.58 µm and the maximum is +682.02 µm. Ground slope magnitude has 0.244 RMS, 0.883 at the 99th percentile and a maximum of 6.70. About 0.74% of sites exceed a slope of one. Across the mirror seam the height jump is exactly zero, while the mean absolute second difference there is 11.53 µm versus 6.91 µm over the canvas. The strongest retained x band by RMS is 0.4–0.8 mm at 8.66 µm. The strongest y band is 0.8–1.6 mm at 12.79 µm. These are bands of the reflected raster and include its narrow peaks.

The reported *Cutbank* peak is 739.49 µm above datum with 682.02 µm of saved ground and 57.47 µm of paint. The ground contributes 576.46 µm of its 580.14 µm prominence relative to the eight-neighbor mean. The digitized source cell is already 1,378.18 µm in the figure's elevation reference and +724.81 µm after waviness removal. At the *Last Tack* reported site the corresponding source values are 1,160.70 and +484.39 µm. The primer recipe lowers the extrema relative to the ground datum while retaining the narrow structure. Reflecting the patch relocates the sail example to the right half and leaves the source-cell amplitudes intact.

At revision 32, the *Last Tack* sail peak measures 480.70 µm above datum, including 442.96 µm of ground and 37.74 µm of paint. Under the audit's eight-neighbor stencil, ground explains 458.24 µm of 463.12 µm of local rise. The older sail receipt reports 458.36 and 462.73 µm of local rise. Both give the same peak location and agree on the dominance of the ground. The steepest *Cutbank* ground slope occurs beside its tallest peak, at (86, 119). Its sharpest painted site is at the reflected copy, (512, 119), with 583.34 µm of prominence, of which 576.46 µm comes from the bare ground. Its steepest free-surface slope is 6.86 at the adjacent (513, 119).

## Matched views and readouts

The coupon uses the prepared-ground bench's 3 mm flat and 550 ms pose. Bare, light-charge, depleted, loaded, wet-overpaint and set-overpaint arms use the same physical target. The depleted arm runs two laterally offset pulls before the target with a single light charge. All are simulated. The final native field includes substrate and deposited paint. Thickness comes directly from amount × 40 µm and is checked against free surface minus ground. The wet and set overpaint controls check for positive pickup and zero pickup respectively, and accounting includes brush, tool, canvas and wipes.

Each panel places a whole view, a native crop and a nearest-neighbor 2× crop side by side. It shows unlit sRGB, the CPU native 18° rake and paired-backing contrast. The rake uses existing full-canvas height gradients and the same light for both supports. The backing row normalizes the coated light-minus-dark linear luminance to the local bare contrast, with nominal reflectances 0.053 and 0.75. It is a modeled visibility diagnostic. A dark backing-response cell can still carry a ground-aligned free-surface profile. A pale response can occur over a positive but thin film. The receipt distinguishes exact zero paint, positive film through 1 µm and loss of at least 95% of backing contrast. The 1 µm and 95% thresholds are descriptive.

The painting comparison uses the complete archived *Cutbank* actions and the revised *Last Tack* sail passage at revision 32 and completed painting at revision 61. Smooth replays are counterfactuals with matched actions. They can legitimately differ in paint transport, inventory distribution and resulting color. The paired backing replays within each arm validate identical pigment and brush state. The panels await independent visual review.

| Body at 50 µm | Smooth film, µm | Prepared film, µm | Smooth backing contrast remaining | Prepared backing contrast remaining |
| --- | ---: | ---: | ---: | ---: |
| Bare | 0.00 | 0.00 | 100% | 100% |
| Light charge | 5.59 | 5.64 | 57.6% | 56.5% |
| After two pulls | 1.39 | 1.41 | 86.3% | 85.9% |
| Loaded | 19.27 | 19.12 | 21.7% | 21.8% |
| Over wet blue | 28.39 | 28.20 | 5.0% | 5.1% |
| Over set blue | 40.55 | 40.27 | 2.2% | 2.2% |

In the prepared body after two pulls, the incoming brush carried 365.16 native load units, down from 540.41 at light charge. The mean film was 1.41 µm and 77.2% of sampled sites held a positive film no thicker than 1 µm. In wet and set overpaint, 68.1% and 89.2% of body sites hid at least 95% of backing contrast. Within those sites the prepared ground and native free surface had Pearson correlations of 0.89 and 0.71. In the registered *Cutbank* passage, the prepared and smooth arms retained only 0.48% of backing contrast on average. In the prepared arm the ground/free-surface correlation across obscuring sites was still 0.56. In the revision-32 *Last Tack* sail crop, both arms retained about 3.2% of backing contrast on average, and the prepared arm's ground/free-surface correlation at obscuring sites was 0.83. At revision 61, the corresponding values were 2.7% and 0.65.

The Mac integration repeated all six painting arms and 24 coupon runs. Both reported peak locations and saved ground heights matched the cloud figures exactly. Selected body and tail metrics matched within 0.001 in their respective units.

## Sampling and missing physical observations

The 25 µm coupon replays double material resolution in each axis while holding physical poses and the 50 µm mechanical source raster fixed. This tests refinement of modeled placement with the same known ground. The nested detector diagnostic also area-averages the very same 25 µm thickness field over 50 µm cells and counts cells with samples on both sides of the 1 µm threshold. It isolates the effect of observation sampling from changes in the native simulation. The existing independent detector control additionally checks nonnested cells, masks and independent height/optics rasters. [Registered detector protocol](Registered-capture.md#pair-wet-thickness-with-backing-visibility) · [Independent flat-brush trials](Flat-brush-trials.md)

In the prepared light-charge coupon, 23.8% of the detector's area cells straddle the descriptive 1 µm threshold on the finer field. For the depleted coupon this is 13.8%. Prepared light-charge tail gaps rise from 8.9% at 50 µm to 13.1% at 25 µm. Prepared depleted tail gaps rise from 3.2% to 7.4%. Prepared loaded tail gaps rise from 0.7% to 2.9%, while the loaded body mean changes from 19.119 to 19.132 µm. The comparison is sensitive to resolution when counting fine openings near lift.

The 600 × 300 native representation contains 180,000 sites. A paired RGB8 and float32-height payload is 1.26 MB before transport overhead. Four float32 planes use 2.88 MB. At 25 µm the counts and byte budgets quadruple to 720,000 sites, 5.04 MB and 11.52 MB. Output enlargement uses the original samples. The audit receipt records replay, readback, native rake and two-backing replay as separate wall-time intervals. For the three painting checkpoints, the prepared rake took 29.6–40.4 ms and the smooth rake 25.1–26.9 ms per 600 × 300 CPU image. These single-run CPU timings include contention from concurrent verification and omit PNG packaging, display and GPU costs. Across the five painted prepared coupon arms, median replay rose from 0.61 s to 3.14 s and median native rake from 27 to 91 ms at the finer pitch. No extra appearance texture or render pass was introduced.

The existing Last Tack capture lane reproduced all 18 paired samples in three independent journal/study comparisons, with the same timeline hash as the historical receipt. Median journal and study capture wall times were 23.47 s and 14.61 s, respectively, on this cloud host. Those timings include replay and output in fresh processes and are advisory. The parallel audit and coupon verification shared the same host.

A physical comparison still needs the actual smooth and prepared coupons, preparation and lot IDs, independent bare scans of each field across several weave repeats, warp direction, a datum witness and registration with independent check points, and timed wet rescans at release and after rest. It also needs the instrument's lateral and vertical response, validity and uncertainty masks, same-brush force/pose and before/after mass, donor assay or single-source pickups, fixed-light linear diffuse images with acquisition windows, and independent repeats. Kuge's Mylar film means and robot paper coverage constrain different observations. The primed-linen cross-sections and small AFM examples do not provide registered fine normal or roughness fields for this prepared cotton. The audit therefore uses the saved mechanical surface and existing native lighting. A finer appearance asset remains deferred pending a representative measured residual and a test of its spatial registration. [Physical validation](Physical-validation.md#what-the-existing-evidence-can-score) · [Primed sections and AFM comparison](Prepared-canvas.md#how-two-real-grounds-follow-the-fabric)

## Retained evidence

[Quantitative receipt](evidence/prepared-ground-audit/audit.json) · [Evidence hashes and verification](evidence/prepared-ground-audit/manifest.json) · [Manufactured independent-detector check](evidence/prepared-ground-audit/manufactured-detector-check.json)

| Comparison | Smooth | Prepared |
| --- | --- | --- |
| Cutbank, complete at revision 51 | [Views](evidence/prepared-ground-audit/cutbank-51-smooth.png) · [Native crop](evidence/prepared-ground-audit/cutbank-51-smooth-crop.npz) | [Views](evidence/prepared-ground-audit/cutbank-51-prepared.png) · [Native crop](evidence/prepared-ground-audit/cutbank-51-prepared-crop.npz) |
| Last Tack, sail at revision 32 | [Views](evidence/prepared-ground-audit/last-tack-32-smooth.png) · [Native crop](evidence/prepared-ground-audit/last-tack-32-smooth-crop.npz) | [Views](evidence/prepared-ground-audit/last-tack-32-prepared.png) · [Native crop](evidence/prepared-ground-audit/last-tack-32-prepared-crop.npz) |
| Last Tack, complete at revision 61 | [Views](evidence/prepared-ground-audit/last-tack-61-smooth.png) · [Native crop](evidence/prepared-ground-audit/last-tack-61-smooth-crop.npz) | [Views](evidence/prepared-ground-audit/last-tack-61-prepared.png) · [Native crop](evidence/prepared-ground-audit/last-tack-61-prepared-crop.npz) |
| Bare coupon | [Views](evidence/prepared-ground-audit/coupon-smooth-bare-4x.png) · [Native crop](evidence/prepared-ground-audit/coupon-smooth-bare-4x-crop.npz) | [Views](evidence/prepared-ground-audit/coupon-prepared-bare-4x.png) · [Native crop](evidence/prepared-ground-audit/coupon-prepared-bare-4x-crop.npz) |
| Light-charge coupon | [Views](evidence/prepared-ground-audit/coupon-smooth-thin-4x.png) · [Native crop](evidence/prepared-ground-audit/coupon-smooth-thin-4x-crop.npz) | [Views](evidence/prepared-ground-audit/coupon-prepared-thin-4x.png) · [Native crop](evidence/prepared-ground-audit/coupon-prepared-thin-4x-crop.npz) |
| Depleted coupon | [Views](evidence/prepared-ground-audit/coupon-smooth-depleted-4x.png) · [Native crop](evidence/prepared-ground-audit/coupon-smooth-depleted-4x-crop.npz) | [Views](evidence/prepared-ground-audit/coupon-prepared-depleted-4x.png) · [Native crop](evidence/prepared-ground-audit/coupon-prepared-depleted-4x-crop.npz) |
| Loaded coupon | [Views](evidence/prepared-ground-audit/coupon-smooth-loaded-4x.png) · [Native crop](evidence/prepared-ground-audit/coupon-smooth-loaded-4x-crop.npz) | [Views](evidence/prepared-ground-audit/coupon-prepared-loaded-4x.png) · [Native crop](evidence/prepared-ground-audit/coupon-prepared-loaded-4x-crop.npz) |
| Wet overpaint coupon | [Views](evidence/prepared-ground-audit/coupon-smooth-wet-4x.png) · [Native crop](evidence/prepared-ground-audit/coupon-smooth-wet-4x-crop.npz) | [Views](evidence/prepared-ground-audit/coupon-prepared-wet-4x.png) · [Native crop](evidence/prepared-ground-audit/coupon-prepared-wet-4x-crop.npz) |
| Set overpaint coupon | [Views](evidence/prepared-ground-audit/coupon-smooth-set-4x.png) · [Native crop](evidence/prepared-ground-audit/coupon-smooth-set-4x-crop.npz) | [Views](evidence/prepared-ground-audit/coupon-prepared-set-4x.png) · [Native crop](evidence/prepared-ground-audit/coupon-prepared-set-4x-crop.npz) |

Each NPZ crop gives its canvas rectangle, pitch and datum alongside ground, native free surface, paint amount, tagged amount, thickness and backing fraction. The 25 µm results retain numerical summaries and can regenerate the full replays from the same source.

## Suppress isolated peaks in the prepared proxy

An experimental ground recipe replaces a source cell with its eight-neighbor median when it rises more than 250 µm above that median. Detection and replacement both read the original raster. On the reflected 600 × 300 proxy this changes 18 sites and lowers the maximum bare height from 682.02 to 266.18 µm. The recipe is specific to this digitized proxy. The cutoff is a sensitivity control and has no measured physical calibration.

At the two reported sites, painted prominence relative to the mean of the eight surrounding cells drops from 580.14 to 5.78 µm in *Cutbank at Dusk* and from 463.12 to 1.56 µm in *Last Tack*. The visible needles disappear in the matched near-edge-on browser views. Lower peaks are still visible. The comparison changes the actual saved ground and replays the same gestures. The browser uses the ordinary paired native color and height, with tilt 80°, azimuth 90°, zoom 5 and the camera aimed at each reported site. [Grazing-angle comparison](evidence/prepared-peak-control/grazing-comparison.png) · [Viewer receipt](evidence/prepared-peak-control/viewer-receipt.json)

In the matched three-pull sequence across the *Cutbank* peak lane, the light third pull deposited 2.679 versus 2.677 native units at 50 µm pitch and 2.694 versus 2.692 at 25 µm. The finer light crop had 5.11% bare area in both runs. In the wet crossing the tagged pickup changed from 70.500 to 70.519 units and the second clean print changed from 7.259 to 7.257. The set control retained zero tagged pickup. Changes to exact float fields can propagate beyond the reconstructed sites. This earlier recipe isolates the contribution of the largest individual needles. The studio ground now treats narrow crowns before priming. [Ground, paint and carry measurements](evidence/prepared-peak-control/report.json)

The comparison script still generates the earlier 18-site repair for historical replays. Standard new journals use the preparation described above.

```sh
PYTHONPATH=engine:bench python3 bench/prepared_peak_control.py work/peak-control-blank.json --starter
PYTHONPATH=engine:bench python3 bench/prepared_peak_control.py work/peak-control-comparison
```

## Reproduce

Run from the repository root with NumPy, Pillow, jsonschema and the local C++ engine prerequisites. Use a fresh output path. The audit writes lossless comparison PNGs, registered float fields for the pictured arms, public measurement ZIPs for the painting arms, and a JSON receipt. The retained evidence uses lossless panels and a subset of the full native fields. The command regenerates all of them.

```sh
python paint.py build
OPENBLAS_NUM_THREADS=1 python bench/prepared_ground_audit.py work/prepared-ground-audit
python outputs/paint-physics/bench/registered_backing_checks.py work/detector-grid-check.json
python evaluation/evaluate.py run work/prepared-cutbank-eval visual-cutbank
python evaluation/evaluate.py run work/prepared-tack-eval last-tack-capture
python evaluation/evaluate.py run work/prepared-material-eval native-material
python -m unittest discover -s evaluation
```
