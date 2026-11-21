# How the ground breaks a blue oil track

The physical mark narrows on the inside of its turn, carries a dark band up one edge and ends in a few blue dabs. The simulated flat follows the marked spine with a full charge and a two-brush-width lift. Its new color profile brings the blue closer through the thin passages. It still prints a broad ribbon around the bend, and the dark band is missing. Both views below use the 404 × 344 pixel frame of the authors’ extracted stroke. [Princeton RealBrush](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php) · [Registration and whole-mark color](evidence/track-ground/registration.json)

![Full physical oil stroke 06 and its registered synthetic replay](evidence/track-ground/Whole-stroke-06.png)

## Ground relief

Six strokes from the thick-oil sheet keep the prior gesture, two-width release, full load, pressure displacement, fixed pigment and lights. Four versions use the procedural ground, a plane at zero height, a measured plain cotton weave, and the same weave rotated 90°. The plane and both cotton trials use the same contact calculation. The three additional strokes 04, 06 and 08 were separate from the four development and three reserved strokes of the previous lift test. All share the sheet and acquisition. [Previous lift test](Lift-inputs.md) · [Four-way comparison](evidence/track-ground/Track-endings.png)

The cotton geometry comes from the prior digitization of a published 15 × 15 mm fabric height plot at 50 µm spacing. We reflected the swatch at its boundaries to cover the simulated support. The nominal flat is 3.11 mm wide under the assumed 0.2 mm per native unit. Full normalized indentation is 500 µm and a unit of deposited depth is 40 µm. These are study settings. The actual support, loading, pose, illumination and physical sampling of the blue marks are undocumented. [Matusiak and Kosiuk’s profilometry](https://www.mdpi.com/1996-1944/18/15/3636) · [Digitized ground and reconstruction checks](../flat-oil-ground/evidence/source-checks.json)

Each transect samples one scan pixel at a time across the mark and follows the spine through its last nominal brush width. A strong track here is a contiguous run above 65% of the development pigment-to-paper contrast. Track width counts the run across the stroke. Length counts the run along the stroke at a fixed transverse offset. Each stroke gets equal weight. The receipt includes 40% and 85% thresholds, stroke-level scores, occupancy, and gross transfer by mechanism. The physical measurements below use the native sheet. The authors’ extracted images provide an independent registration check on those same marks. [Track measurements](evidence/track-ground/tracks.json) · [Extracted marks and correspondences](evidence/track-ground/registration.json)

| Mean across 04, 06 and 08 | Oil scan | Simulated plane | Simulated cotton | Cotton rotated 90° |
| --- | ---: | ---: | ---: | ---: |
| Strong-track width, source pixels | 8.3 | 21.5 | 7.8 | 7.9 |
| Strong-track length, source pixels | 11.4 | 16.0 | 6.7 | 6.9 |
| Strong area in sampled strip | 21.0% | 27.4% | 24.1% | 24.4% |

The change in mean width hides different failures. On mark 04, cotton reduced width from 23.0 to 8.6 pixels against 13.8 observed and broke the real mark’s sustained dark bands. On 06 it reduced width from 20.8 to 6.2 pixels against 4.6 observed. The simulated strong tracks still occupied 21.1% of that strip, against 4.2% in the scan. On 05 the same cotton replay gave 15.8, 12.7 and 8.6 pixels of track width at 1×, 2× and 4×. The close-up still depends on render resolution.

Across all six endings only 1.8% of cotton sample sites had exactly zero paint, compared with 7.4% on the plane. Thin deposits therefore account for much of the breakup seen in color. Of the gross paint deposited at cells that ended pale, the broad film laid down by lifting bristles supplied an average of 66% on cotton and 91% on the plane. On cotton the liquid attached to the final contact points supplied another 23%. Paint displaced sideways after deposition can change the amount at those cells. The event tally records where paint first landed. [Deposits by mechanism, final thickness and grid sensitivity](evidence/track-ground/tracks.json)

## A color test on identical deposits

We used four development marks (00–03) to fit the green and blue response of the existing finite-layer renderer to the recorded RGB values at a given red return. The fixed development color was #0e48f6. Red retained the prior model’s optical depth at code 128 on white. Green and blue each received one relative attenuation rate. The comparison used six red-code bins between 32 and 224. Each mark and populated bin received equal weight. These three-band coefficients describe this scan series under an assumed sRGB response. Known-thickness wet paint over measured dark and light grounds would establish a material calibration. [Fitted profile](evidence/track-ground/blue-film.json) · [Per-channel results](evidence/track-ground/color.json)

![Original physical endings alongside two ground geometries and both color calculations on each deposit](evidence/track-ground/Color-and-tracks.png)

On the three additional cotton replays the mean absolute error of the median green channel, matched within each red bin, fell from **53.5 to 7.5 on a 0–255 scale**. On the level plane it fell from 53.5 to 7.5 as well. The palette changes the color return from the saved deposit. Bristle positions, transfer events and film depths are shared by both views.

The darkest parts of the real mark present a different problem. Among pixels with red below 128 on full stroke 06, **55.9%** of physical pixels had blue below 214, more than 32 levels darker than the estimated opaque pigment’s blue channel. The simulated mark had **zero**. That same fraction varies from 13% to 70% across the six physical strokes. A single homogeneous blue on white with the current lighting misses this observed range. The scans do not identify its cause. The controlled comparison needs the loaded tuft photographed across its width, a deposit on measured black and white grounds, and diffuse and raking-light views of the same wet track. The ferrule pose through the turn would also distinguish edge rotation from irregular per-bristle loading.

## Headless replay

The saved study contains the ground raster and timed stroke. Both commands replay stroke 06 with the same engine.

```sh
D=outputs/paint-physics/evidence/track-ground
python3 paint.py render "$D/cotton-lift.json" usual-blue.png
python3 paint.py render "$D/cotton-lift.json" fitted-blue.png --film-palette "$D/blue-film.json"
```

To reproduce the whole comparison, run `bench/track_ground.py`, `bench/track_color.py` and `bench/track_registration.py` in that order, each with the RealBrush archive path as its single argument. The ordinary renderer and artist-selected swatches retain their existing settings. [Strict regression](evidence/track-ground/regression.json)

Across the middle 80% of this turn, dark samples occupy 26.2% of the outer half and 27.2% of the inner half of the observation strip. Those measurements refine the initial visual description of a dark outer band. [Ferrule rotation and transverse loading](Ferrule-turn.md)
