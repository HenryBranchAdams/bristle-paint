# How much of a loaded groove comes from bristle bend?

A shared bend limit brought the directional texture score on one loaded flick close to the filmed oil, but moved the tips about nine image pixels away from their original path. After bringing the tips back, the apparent improvement disappeared. Giving the individual hairs different bend limits retained a smaller improvement. The standard oil flat remains the recommended setup. The per-hair variant is available in the experiment.

![Filmed oil and four replays. The bottom row shows a later registered camera close-up and the same native window in each replay.](evidence/pair-motion/Loaded-flick.png)

## Motion and coverage in the same window

The test replays four previously inspected flicks from Nic Thurman’s oil demonstration. The fourth uses a 23-hair flat, a 50 µm material pitch and a loaded passage across the prepared-ground proxy. The filmed handle supplies an image-plane gesture. Normal force, actual hair spacing and brush charge were unmeasured. The existing bend control accumulates tangential displacement while a hair presses on the firm surface. The experiment gives each hair either the same displacement limit or a limit proportional to its existing flexibility. Both distributions have the same mean limit across the flat. The 0.2 and 0.6 mm settings are sensitivity tests. Earlier water-wetted nylon deflection measurements motivate a retained bend, while its magnitude for this oil flat remains open. [Nic Thurman’s demonstration](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4) · [Earlier brush measurements and model](Retained-bend.md)

The path correction uses two iterations. At each commanded time it adjusts the handle’s x and y by the difference between the centroids of the bent and starter tips. Pressure, angle, paint, timing and ground are held fixed. Only simulated positions enter the correction. On the fourth flick the centroid error fell from 9.31 to 0.55 pixels for the common limit and from 9.26 to 0.50 for the per-hair limit. The saved public replay includes the corrected common-limit gesture and its two subsequent prints.

| Fourth flick on prepared ground | RMS change in adjacent spacing, px | Weaker-axis share of fine texture | Weaker-axis gradient amplitude | Whole-mark RMS error |
| --- | ---: | ---: | ---: | ---: |
| Filmed oil, later close-up | Unmeasured | 10.11% | 0.01317 | — |
| Recommended flat | 0.90 | 2.04% | 0.00723 | 0.3307 |
| Common 0.6 mm, same handle | 2.50 | 8.98% | 0.01352 | 0.3586 |
| Per-hair 0.6 mm, same handle | 3.30 | 7.36% | 0.01264 | 0.3553 |
| Common 0.6 mm, matched tip path | 1.11 | 1.37% | 0.00604 | 0.3313 |
| Per-hair 0.6 mm, matched tip path | 1.23 | 3.85% | 0.00770 | 0.3268 |

Spacing uses the same 22 pairs of neighboring roots whose tips cross rows 75 and 105 in firm contact. Each pair contributes the difference between its signed x spacings on those rows. These measurements describe the replay. Texture uses before/after paint-color contrast at 390 registered sites. The weaker-axis share divides the smaller image-gradient eigenvalue by total gradient energy. Its amplitude is the square root of that eigenvalue in normalized contrast per source pixel. The matched per-hair run nearly doubled the *share*, while raising the actual amplitude by only 6.5%. The tracks remained too parallel and the simulated band too pale at normal size. [Per-pair spacings, contact intervals, shifts and texture](evidence/pair-motion/comparisons.json)

With the path matched, the per-hair trial slightly reduced whole-mark RMS on all four development flicks. On the fourth flick its broken tail nevertheless grew from 27 to 31 rows, against 22 filmed using the same scorer. At twice the movement sampling, the absolute weaker-axis shares of the starter and matched per-hair variant dropped to 0.80% and 1.56%. The relative result survived this change. The share of firmly contacting neighbor-pair time in which their projected tip disks overlapped fell from 85% to 72%, with similar values at the finer sampling. On smooth ground the corresponding texture shares were 2.24% and 4.10%. On the lightly loaded prepared flick they were 7.32% and 10.55%. These load and surface comparisons hold the corrected gesture frozen. The real oil reference only supplies the loaded mark.

## Footprint shape and delivery along each hair

An offline exchange isolated how each tip printed from how much it supplied. For each hair and image row, we kept either the starter’s recorded deposit footprint or the matched per-hair footprint. We independently selected which run supplied its volume. Both runs were normalized to the same total direct-tip deposit in each row. At a missing footprint the source deposit stayed in place. That fallback affected at most 0.014% of the compared volume in the per-hair exchange.

| Tip footprints | Volume distribution among hairs | Weaker-axis gradient of deposited tip thickness, µm per image pixel |
| --- | --- | ---: |
| Starter | Starter | 0.275 |
| Starter | Per-hair bend | 0.305 |
| Per-hair bend | Starter | 0.322 |
| Per-hair bend | Per-hair bend | 0.335 |

Both path and supply contributed to the thickness variation. The recorded footprint includes the stamp’s position, width and internal distribution. This exchange reproduces the measured row and hair totals in the digital stroke. It does not simulate a second pickup or rerun the paint displaced under a modified tip. [All four exchanges with both bend laws](evidence/pair-motion/delivery-swap.json)

In the live coupled replay, the matched per-hair trial increased the weaker-axis gradient in actual direct-tip depth from 0.275 to 0.344 µm per pixel. Including all contact transfers gave 0.317 to 0.387. After displacement and leveling the final thickness gradient went from 0.381 to 0.446. The albedo gradient increased from 0.00696 to 0.00770 in normalized color contrast, and the rendered gradient from 0.00723 to 0.00770. Thus the variation survives into deposited height. The visible gain is smaller than the 17% gain in final thickness variation. A registered pigment drawdown and wet-height profile would test the optical response independently.

## Which samples change the mark?

The material grid, brush path and optical settings stayed fixed. One control subdivided the commanded handle movement before the engine updated the tuft. The second subdivided a moving hair’s stamp along the track between two such updates. Increasing just one factor lets the same loaded gesture expose which sampling decision changes the visible band.

| Handle / tip-track sampling | Direct-tip gradient | All contact transfers | Final thickness gradient | Rendered contrast gradient |
| --- | ---: | ---: | ---: | ---: |
| 1× / 1× | 0.275 | 0.317 | 0.381 | 0.00723 |
| 1× / 2× | 0.135 | 0.191 | 0.335 | 0.00613 |
| 2× / 1× | 0.124 | 0.188 | 0.157 | 0.00361 |
| 2× / 2× | 0.131 | 0.192 | 0.160 | 0.00374 |
| 4× / 4× | 0.109 | 0.181 | 0.138 | 0.00278 |
| 8× / 8× | 0.117 | 0.190 | 0.142 | 0.00279 |

The first three columns of measurements give weaker-axis amplitudes in µm per image pixel. Rendered contrast uses normalized color per image pixel. At fixed 2× tip-track sampling, doubling the handle samples changed the contact-transfer gradient only from 0.191 to 0.192, but cut the final thickness gradient from 0.335 to 0.160. The starter’s visible amplitude was similar at 4× and 8×, yet remaining brush volume fell from 1505.29 to 1497.96 native units. Matching one image statistic does not establish material convergence. At 8× the path-matched per-hair trial gave 0.00374 visible amplitude against the starter’s 0.00279. Both are well below the registered oil.

**Pressure-driven displacement accounts for most of this sensitivity on the loaded flick.** At fixed 2× tip-track sampling, changing the handle from 1× to 2× dropped the final thickness gradient by 52%. Disabling only the pressure-driven squeeze gave 0.19008 and 0.18954 µm per pixel, a 0.3% change. Disabling only ridge leveling left a larger drop, from 0.40121 to 0.15317. With both mechanisms disabled the final field equaled the signed contact deposits to within 0.001 µm RMS. These controls identify where to work on the numerical cadence. Real oil is displaced under pressure, and switching off squeeze also removes that part of its handling. Keep it in the artist setup. [Twelve matched displacement and leveling controls](evidence/pair-motion/transport.json)

The next engine test should follow two overlapping tips sweeping a known film. Preserve the physical path, velocity, indentation and initial thickness while subdividing movement. Record the area occupied by both tips from one pose to the next, the volume expelled on each update, the pile ahead and at the sides, and paint carried away. A held press and two nonoverlapping tracks give independent controls. The single loaded flick can then test whether an improvement in swept displacement preserves native detail and both downstream prints. Physical calibration still needs the footprint and wet profiles of the actual oil flat.

## The first exposed paint

![The working flat during the fourth filmed flick, at five timed positions.](evidence/pair-motion/Moving-tuft.png)

The moving shot shows the edge of the orange tuft and the newly exposed band. Individual hairs and the instant a liquid filament breaks cannot be registered reliably in these crops. Three orange-silhouette thresholds gave the same first clear frame, 397, including a seven-pixel collar around the analysis patch. The weaker-axis gradient amplitude was already 0.01187 there. It was 0.01263 ten frames later, 334 ms after the patch cleared, and 0.01317 in the later registered close-up. The angular share changed from 27.1% to 19.4% in the wide shot. Projected color RMS between the first and last frame was 0.036 in the paint and 0.019 in the upper bare-ground control. The film establishes that fine variation was visible at release. Illumination, focus and encoding limit any inference of changes in physical wet height during those frames. [Frame sequence, clear-patch test and untouched ground](evidence/pair-motion/uncovered-film.json)

## What happens to the next prints

On a fresh blue stripe, the starter carried away 46.18 tagged native units and released 24.85 and 11.24 on its next two prints. The matched per-hair run recovered 43.85 and released 21.16 and 12.48. With that exact post-crossing state, bypassing the bending term on the two receivers gave 24.50 and 10.65. The altered print footprint accounts for much of the first-print difference even after fixing the incoming paint. The matched set-undercoat trials carried away zero donor. The maximum absolute paint or donor accounting residual across the filmed-gesture runs was 0.00075 native units. [Brush stocks and both clean landings](evidence/pair-motion/comparisons.json)

The separate thirteen Princeton oil crossings used identical donor and receiving-brush states within each mark. The unchanged handle with the per-hair 0.6 mm limit increased mean downstream blue from 0.1680 to 0.1710 against 0.3416 photographed. Mean per-mark downstream RMS fell from 0.2458 to 0.2447, improving eight of thirteen. The 0.2 mm variant improved ten of thirteen by smaller amounts. These repeatedly inspected scans at 0.32× support a bulk-color comparison. Their brush pressure and force history are unknown. [Crossing scores, prefix hashes and paint accounting](evidence/pair-motion/loaded-crossings.json)

## Replay

Run `python3 paint.py render outputs/paint-physics/evidence/pair-motion/matched-tip-path.json flick-and-prints.png` from the repository root. Add `--at 2` to stop after the first stroke. Its native RGB crop reproduces the common-limit matched-path trial. [Replayable gesture and two prints](evidence/pair-motion/matched-tip-path.json) · [Decoded frames and public paint accounting](evidence/pair-motion/public-replay.json)

With NumPy, Pillow, FFmpeg and the native compiler available, run `bench/flick_pair_motion.py --film MOVIE`, `bench/flick_uncovered.py MOVIE` `bench/flick_pair_motion.py --transport MOVIE` and `bench/flick_pair_motion.py --crossings RealBrush.zip` with Python. The per-hair branch builds in a temporary directory. The zero-limit run reproduces the previous checkpoint's four film scores and thirteen scanned crossings.
