# How much of a wiped mark comes from the brush, and how much from the film?

On the wiped pass at peak pressure 0.05, the bristles missed 1,573 of 2,001 sites in the center of the stroke. With pressure-driven displacement disabled, all 1,573 stayed empty. With recommended displacement, only 84 stayed empty. Those missed sites received **16.9% of the final paint volume** in the window. At peak pressure 0.20, the recommended solver left more than 1 µm of paint on 58 sites the bristles skipped. The 25 and 12.5 µm swept steps left none above that depth. These are simulation measurements.

## Direct landing, displaced film and two clean prints

Each arm begins from the same replayed set brown coat and wiped buff brush. Each subsequent clean print uses the recommended settings. The only intervention is on the buff pass. The swept solver also refines the sampling of moving tip deposits. The table counts the actual direct landings afresh in every arm. Material pitch is 50 µm throughout. The pressure-step distances describe movement. Stored native paint volume is conserved within the existing paint and pigment ledger tolerance.

| Peak pressure | Displacement | Sites skipped by brush | Empty at lift | Skipped sites above 0.1 µm / 1 µm | Share of window paint on skipped sites | Tagged paint on clean prints 1 / 2 |
|---:|---|---:|---:|---:|---:|---:|
| 0.05 | Off | 1,573 | 1,573 | 0 / 0 | 0% | 37.404 / 27.976 |
| 0.05 | Recommended | 1,573 | 84 | 150 / 0 | 16.9% | 37.406 / 27.978 |
| 0.05 | 25 µm step | 1,566 | 0 | 240 / 0 | 25.9% | 37.402 / 27.975 |
| 0.05 | 12.5 µm step | 1,565 | 0 | 253 / 0 | 26.8% | 37.401 / 27.974 |
| 0.20 | Off | 312 | 312 | 0 / 0 | 0% | 34.005 / 26.998 |
| 0.20 | Recommended | 312 | 0 | 171 / 58 | 7.6% | 34.014 / 27.005 |
| 0.20 | 25 µm step | 305 | 0 | 293 / 0 | 6.1% | 33.986 / 26.994 |
| 0.20 | 12.5 µm step | 304 | 0 | 292 / 0 | 6.3% | 33.984 / 26.993 |

At 0.05 pressure, only 186 skipped sites changed by more than five rendered code values in any channel with the recommended solver, although 1,489 received paint. The remaining brush inventories were 538.58 units for the recommended arm and 538.56 for the finest step. At 0.20 pressure, turning displacement off produced the strongest transverse height variation, 0.887 µm RMS across the mark. The recommended arm gave 0.786 µm and the finest step gave 0.685 µm. The difference is visible in the cropped bristle tracks below. [Deposits, thresholds, inventories and both receiver prints](evidence/scumble-reference/transport.json)

![Wiped strokes at two pressures with displacement disabled, recommended displacement and two finer step sizes, each with a nearest-neighbor crop](evidence/scumble-reference/Wiped-transport.png)

**The long tracks are already in the direct deposits.** I compared the cross-stroke thickness profiles 1 mm apart along the pull, subtracting each profile’s mean before computing correlation. At peak 0.05, direct deposits correlated at 0.90 across all four arms. The final film correlated at 0.86–0.90. At peak 0.20, the recommended direct profile correlated at 0.82 and the final film at 0.75. The finest swept arm gave 0.81 and 0.82 respectively. Pressure changes continuity and contrast, but switching it off leaves strong parallel tracks. The calculation measures pattern persistence on this simulated pass. An equivalent registered measurement on a fresh real mark would be needed to specify a target.

Keep the recommended pressure solver. The swept candidate remains experimental because the finer steps spread the very light pass and soften the loaded grooves seen in the earlier controlled study. Turning displacement off also removes the loaded brush’s ability to push a ridge. The next informative intervention is differential wiping of the tips and exterior at equal remaining total charge, followed by two pulls on the smooth and prepared grounds. This tests whether the initial distribution across the hairs can break up the direct tracks while keeping substantial local deposits. [Loaded grooves and displacement controls](First-wetting.md) · [Persistent handling workload and costs](Second-pull.md#recommended-journal)

## A light oil measured at five thicknesses

Pozo-Antonio and colleagues applied lead white in linseed oil to glass slides, with a month between coats. Table 2 gives dry thicknesses of 85, 110, 172, 214 and 303 µm. The thinnest specimen supplies a measured starting reflectance. A homogeneous two-flux layer fitted to the 172 and 303 µm specimens then predicts the two intermediate specimens excluded from fitting. Each of the three sampled wavelengths has its own absorption and scattering. This is a test of adding optical thickness to an existing film. It assumes that the specimens share the same first coat and that the added paint has constant properties. Aging and preparation may affect both assumptions. [Pozo-Antonio et al., Figure 2A and Table 2](https://doi.org/10.3390/coatings12050601)

| Wavelength | 110 µm measured | Predicted | 214 µm measured | Predicted |
|---|---:|---:|---:|---:|
| 500 nm | 0.565 | 0.535 | 0.649 | 0.641 |
| 550 nm | 0.595 | 0.554 | 0.687 | 0.679 |
| 600 nm | 0.608 | 0.567 | 0.712 | 0.698 |

Across the six reserved readings, the two-flux prediction has 0.028 RMS reflectance error. Linear interpolation between the measured fit depths gives 0.046. Both understate reflectance at 110 µm. Changing the figure-extraction window and threshold moved the readings by at most 0.0007. The larger discrepancy at the thinner held specimen limits extrapolation to a wiped brush depositing a few micrometres. [Figure checksum, readings, fit and interpolation](evidence/scumble-reference/comparison.json)

## A warm oil on a light and a dark card

Delft opacity card 861 contains a 33% French ochre 40030 tint with titanium white in boiled linseed oil. I fitted three existing optical laws to the white-backed paint’s RGB and the dark-backed paint’s green channel. Each law used four parameters. Red and blue on the dark backing were reserved for scoring. RGB here is a D65 reconstruction from the measured reflectance spectra. This previously inspected card is a development case. The two reserved channels test a specific color response, with no independent specimen. [Delft acquisition and source data](https://github.com/rubenwiersma/painting_tools)

| Dark-backed tint | Red | Green used for fitting | Blue |
|---|---:|---:|---:|
| Measured | 231 | 200 | 171 |
| Recommended attenuation law, refit to card | 188 | 200 | 179 |
| Equal attenuation across channels | 231 | 200 | 177 |
| Two-flux law with equal scattering | 223 | 200 | 179 |

The current law undershoots red by 43 code values. Local pixel variation on that channel is about half a code value. Equal attenuation recovers red here and still misses blue by six. The thickness series above uses a different paint and support. These tests establish separate constraints on a material model.

![Same wiped deposit over the same set brown, reprojected with three fits to the ochre opacity card](evidence/scumble-reference/Ochre-over-brown.png)

The warmed tint was projected onto the archived wiped-pass deposit over its original diffuse brown surface. The input hashes for both fields matched. With the card's nominal 200 µm applicator gap as the depth scale, the three models gave median RGB of (104, 64, 60), (106, 64, 57) and (108, 70, 65) in the central window. All three gave zero blue-dominant sites there, also at half and twice that depth scale. With the earlier RGB-only buff and recommended optical settings, 514 sites turned blue-dominant. The pigment and fitted optical depth both changed between those comparisons. The dry thickness of the ochre drawdown and the color of this tint at a few wet micrometres over brown remain unmeasured. Keep alternative optical laws experimental. [Previous buff replay and particle-size evidence](Feed-retention.md#the-lavender-cast-over-brown)

The Delft-derived card values are adapted from the TU Delft Painting Tools dataset under CC BY-NC-SA 4.0. Mané van Veldhuizen and Ruben Wiersma prepared the paintouts. Matthias Alfeld and Ruben Wiersma acquired the hyperspectral measurements. [Data license](https://creativecommons.org/licenses/by-nc-sa/4.0/)


## Replay

Run the following with the research Python environment from the repository root. The optical benchmark reads the authors’ original institutional PDF. It verifies the PDF and figure checksums before sampling. The material comparison uses the saved study without external inputs. The ordinary public render reproduced the archived image SHA-256 `dd5cfc99fe3bada19a436576e111d351c69f760f3f1a39ff5cd03711d94cf317`. [Archived gesture](evidence/feed-retention/wiped-on-set.json) · [Original article](https://doi.org/10.3390/coatings12050601)

```sh
python3 bench/wiped_transport.py
python3 bench/scumble_reference.py /path/to/pozo-antonio-oil-reflectance.pdf
python3 paint.py render outputs/paint-physics/evidence/feed-retention/wiped-on-set.json wiped.png
```
