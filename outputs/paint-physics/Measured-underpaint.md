# How the flat paints over measured relief

Ji and colleagues published optical height scans of finished oil paintings made on canvas paper and mounted on plexiglass for measurement. The scan used here is `fgp1.png`, sampled at 50 µm. It records relative surface heights after the authors removed large-scale curvature. Absolute layer thickness and the height of the original paper remain unknown at those sites. The replay treats the scanned relief as a solid receiving surface and gives it the same backing color as the controls. [Acquisition and height encoding](https://hinczlab.org/PDF/Ji2021.pdf) · [Archived height scan](https://osf.io/download/vfxyj/)

Four 12.8 × 5.6 mm windows centered at the scan's quarter positions were selected before replay. They measure spatial variation within this painting. Each input is converted to micrometres at the published pitch, centered by its mean height and passed through the same ground importer as a new studio scan. The synthetic smooth control and modeled acrylic primer over cotton occupy the same rectangle. [Importer](../flat-oil-ground/bench/pack_ground.py) · [Modeled primer](Prepared-canvas.md#provenance-and-scale)

Every support gets the same 3 mm flat, path, pressure, paint and light. The heavy and light loads go directly onto that support. The two overpainting arms first lay down the same simulated blue stroke, wipe the brush and load red. One receives red immediately. The other rests for 13 open-time constants with resting flow off before the same second pass. This keeps the starting relief fixed while changing the workability of the blue. The original oil scan supplies the solid shape beneath each test. [Reproducible gesture and measurements](../../bench/measured_surface.py)

## What the same brush did on each surface

All values describe simulated wet marks. Measured relief is the spread between the 5th and 95th height percentiles within the body window. Backing contrast is the fraction of a bare black-to-light backing difference that remains visible through the deposited paint. It is computed in diffuse linear light from two replays with identical material fields.

| Body and lift at 50 µm | Smooth | Modeled primer | Four measured oil regions |
| --- | ---: | ---: | ---: |
| Receiving relief, µm | 0 | 54.6 | 71.8–149.2 |
| Loaded body, mean fresh thickness, µm | 19.23 | 19.09 | 18.19–19.46 |
| Loaded body, remaining backing contrast | 11.1% | 11.2% | 10.9–12.3% |
| Light body, remaining backing contrast | 44.0% | 43.3% | 42.2–43.3% |
| Light lift, exactly open cells | 8.5% | 8.6% | 7.6–17.8% |
| Two passes with wet reworking, remaining backing contrast | 0.48% | 0.51% | 0.63–0.88% |
| Two passes with wet reworking, relief correlation with support in the hiding region | — | 0.92 | 0.95–0.99 |

The loaded and light body windows both contained paint in every cell, yet the light body revealed about four times as much backing contrast. The tip exposed actual bare surface during the light lift. Two wet passes hid the backing almost completely, while the free surface still followed the measured oil relief closely within the hiding portions. A single cutoff based on paint presence or preview brightness would combine those effects. One region has 1.36% of its samples at a height-encoding limit. The observed spread includes that region. [Material, optical and source receipts](evidence/measured-underpaint/surfaces.json)

![The same wet-overpaint crop shows solid relief, new surface height, paint thickness, diffuse color, side light and how much backing contrast survives](evidence/measured-underpaint/Material-detail.png)

At 25 µm, the mean fresh depth in every body window stayed within 0.8% of its 50 µm value. The light lift on smooth ground went from 8.5% exact gaps to 12.2%. The measured patches went from 7.6–17.8% to 12.5–22.7%. The distinction between film and actual gaps holds across both pitches. Compare gap fractions at a stated pitch and measured detection limit. Wet reworking picked up blue on every support. The set control picked up zero at both pitches. The new red film was thinner on wet blue than on the same initial relief after it had set. [Both pitches and the pigment balances](evidence/measured-underpaint/surfaces.json)

![Matched whole strokes and native detail on smooth, modeled primed and measured oil surfaces](evidence/measured-underpaint/Measured-surfaces.png)

The rounded lift cap and parallel body tracks remain visible on all three shown supports. Measuring primer texture will help calibrate local gaps and transmitted relief, while the lift still needs its own timed measurement of how much paint leaves each group.

## Check the recorded path and replay

The finer-grid test exposed a shared in-memory gesture being scaled twice when the same stroke was used for both passes. The regrid command now scales each action entry independently. A regression compares shared and independently decoded actions, then scales the result back to the original grid. The previously archived surface comparisons reproduced their 50 µm material fields exactly. A separate manufactured map with unequal x and y pitches reproduced the analytic cell averages to within 0.000001 µm at both material pitches. [Regrid fix](../../engine/material_grid.py) · [Regression](../../bench/regression.py) · [Mixed-pitch control](evidence/measured-underpaint/mixed-pitch.json)

One measured wet-overpaint study went through the public journal, export and render path with identical decoded pixels. The public backing comparison reproduced the same paint and donor fields as the measurement export. Both the study and the receipt retain the embedded ground identity and pitch. Oil-fast remains the recommended setup. An exposed, documented primed canvas scan and registered wet marks on that canvas are still needed to choose primer fill and tooth. [Portable journal study](evidence/measured-underpaint/overpaint.study.json.gz) · [Replay and field hashes](evidence/measured-underpaint/surfaces.json)

## Reproduce or substitute a measured scan

Use Python with NumPy and Pillow, plus FFmpeg for the original 16-bit PNG. The optional `.npy` input is a fully measured rectangle in micrometres. Its sample counts and lateral pitches must span 12.8 × 5.6 mm. The comparison subtracts a mean height for the common working datum. Preserve the registration and real contact measurements when using that input to check a physical stroke.

```sh
PYTHONPATH=engine:bench:outputs/paint-physics/bench python3 bench/measured_surface.py work/measured-oil
PYTHONPATH=engine:bench:outputs/paint-physics/bench python3 bench/measured_surface.py work/measured-primer \
  --scan primed-coupon.npy --pitch-mm .05 .05
```
