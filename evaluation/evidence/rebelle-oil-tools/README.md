# Stationary Flat contact and the directional oil knife

The comparison uses native exports from Rebelle 8 Pro Trial 8.4.1, build 8004001.2. Each of the 12 fresh gestures and four historical knife controls was submitted to two independently initialized 320 × 260 white canvases at 254 dpi. The archive contains blank, unlit RGBA, finished color and native bump at full canvas size. The case registry binds those files to the recorded pose sequence, brush selection and command timing. Rebelle bump is compared in its encoded units. The knife used a privately saved Knife Smooth preset. Factory preset width parity remains unmeasured.

![Registered detail crops from the 40 px pressure pulse and the 63% knife](comparison.png)

## Stationary Flat contact

The 40 px Flat tests raise pressure from 25% to 79% and return to 25% before moving, or lower 79% to 25% and return to 79%. The matched controls hold constant pressure for the same time. In both Rebelle repeats, the pulse and control are identical in unlit color, finished color and decoded bump. The released Bristle Flat produces a visible spur in the low-pressure case. The travel-seated `oil-flat-v4` reproduces its own control exactly in native pigment, finish, thickness and amount for both pulses.

| 40 px study | Released v3 | Travel-seated v4 |
| --- | ---: | ---: |
| Low control | 95.40 | 95.32 |
| Low pulse | 84.30 | 95.32 |
| High control | 86.54 | 86.54 |
| High pulse | 86.96 | 86.54 |

The separately frozen 32 px trials test other pressures, barrel angles, travel directions and 230 ms holds. Rebelle misses the registered exact-equality gate on all four pulse/control comparisons. The 12% footprint has zero net area change in each comparison. Both the unlit pigment and total bump differences change sign between repeats. Across the four comparisons, the largest absolute whole-canvas difference is 0.87 equivalent opaque pixels of pigment and 0.99% total bump. The Bristle v4 whole-mark deltas versus v3 range from −0.13 to +0.34. Wide-angle contact and fine groove matching remain open.

## Directional oil knife

The registered prior rounded-film profile scored above the ordinary Bristle blade on all four upright knife cases. To improve the moderate-pressure heel, five physical parameters were varied over 120 sets. The 60% forward stroke was used for discovery. A candidate could lose at most 0.30 total points or 0.15 points on any component on the historical 65%, 69%, 74% and 84% controls. Five parameter sets passed. Of the qualifying sets within 0.01 points of the best 60% result, the selected set used the highest saturation pressure, 60%. Its discovery score rose from 90.80 to 95.22. [All model trials and guard results](knife-search.csv)

| Independent gesture | Ordinary blade | Rounded film v2 | Lighter heel v3 | v3 components passed |
| --- | ---: | ---: | ---: | ---: |
| 57% forward | 3.29 | 86.28 | 87.34 | 1 of 3 |
| 63% forward | 9.31 | 94.05 | 96.77 | 3 of 3 |
| 72% reverse, barrel turned | 10.84 | 84.37 | 84.37 | 0 of 3 |

Both repeats gave the same results in each held-out gesture. The lower-pressure and reverse results describe a local improvement with remaining footprint and groove differences. The ordinary blade serves as an existing-tool control. Use the version-to-version comparison to measure the heel revision itself.

## Reproduce the scores and journal output

```sh
python3 evaluation/rebelle_oil_tools.py work/rebelle-tools-candidate
python3 evaluation/rebelle_oil_tools.py work/rebelle-tools-released \
  --engine-root /path/to/original-checkout --released-only
```

Use NumPy, Pillow and the native build prerequisites. The runner verifies the archived bytes, opens each study as a journal, and replays each journal without a checkpoint. The output retains native RGB and float32 planes, both reference captures, and the 40/40/20 scores and component gates in `comparison.json`. The 16 measured arms for released v3 Flat and ordinary knife produced the same 96 field and image file hashes on release `4fe45f3` and the candidate. The historical controls reproduce the selected settings. The full parameter sweep used a separate research build.
