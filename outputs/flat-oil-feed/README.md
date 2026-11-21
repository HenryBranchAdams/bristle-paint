# How a flat brush spends its load

The headless brush can now carry paint in two connected places inside each bristle. Sliding meters the amount available at the tip. Paint deeper in the tuft can reach the tip while the brush moves or rests. Wet paint picked up on the outside has its own path back to the canvas. The three previously approved color swatches reproduce byte for byte under their original settings. [Original swatch and public replay checks](evidence/controls.json)

![Registered oil scan, previous engine and metered flat](Brush-feed.png)

## What changed on the oil strokes

Thirteen of Princeton’s red-over-blue pairs include a separate scan of the blue before the red brush touches it. Both simulations start from the same recorded paths, colors, charges, seed, pressure schedule, ground and camera. The underlying scans supply the paths and appearance. Force, initial wet length and paint mass on the real brushes are unknown. Both replays use the same procedural ground.

| Across thirteen scans, 2× | Scanned oil | Previous brush | Metered brushes in the figure |
| --- | ---: | ---: | ---: |
| Pale samples in the last 9% | 11.6% | 45.3% | 16.1% |
| Mean absolute RGB error in that ending, 8-bit levels | — | 73.8 | 42.7 |
| Blue signal ⅛ to one brush width past the stripe | 0.400 | 0.389 | 0.307 |
| Blue signal one to two widths past the stripe | 0.333 | 0.226 | 0.169 |

The later tracks retain color. In study 27, the pale fraction at the end fell from 78% to 15%, against zero measured. On study 14 the previous brush was already closer to the scanned ending, and the new brush overshoots the improvement. The trial also leaves a regular grid of bare points in the blue and too little visible blue downstream. For the far window, the fraction of native paint volume with the donor tag rises from 19% to 27% even as the visible blue weakens. This makes wet thickness and composition separate physical measurement targets. [Thirteen complete results](evidence/discharge-crossings-2x.json) · [1×](evidence/discharge-crossings-1x.json) · [4×](evidence/discharge-crossings-4x.json) · [RealBrush study and data](https://gfx.cs.princeton.edu/pubs/Lu_2013_RPW/index.php)

## How the brush settings were chosen

1. Eight blue development strokes gave a tip working length of one brush width and an internal recharge time of 0.16 s. Their absolute donor-profile RMS fell from 0.191 to 0.173. The first version printed almost every unit of picked-up blue back immediately. The corrected version limits the internal paint flow independently of the amount of exterior paint touching the canvas. [Fit](evidence/development.json) · [Initial failed crossings](evidence/exterior-control/first-trial.json) · [First version in Git](https://github.com/HenryBranchAdams/bristle-paint/commit/ac1949d668551cd2673e650f1ee51e969001b04a)
2. Four brush swaps isolated the blue depositor from the red receiver. With the **exact previous wet blue stripe** under the revised receiver, far blue rose to 0.487 across the thirteen marks. Applying the common metering to both brushes gave only 0.071. A visibly similar isolated blue mark can supply very different amounts of mobile paint. [Matched material and per-bristle histories on three strokes](evidence/donor-split.json) · [All thirteen with the fixed stripe](evidence/receiver-crossings-2x.json) · [All thirteen with the common feed](evidence/crossings-2x.json)
3. Giving the blue brush its own effective working length, fitted to four development crossings, selected 0.375 brush widths. On the other four red crossings the joint RMS of donor profile and wake fell from 0.180 to 0.169. Omitting different training marks selected each of the three candidate lengths at least once. The thirteen regression strokes also lost far blue under that fit. [Fit, exclusions and four reserved red marks](evidence/paired-fit.json) · [Thirteen-stroke result](evidence/paired-crossings-2x.json)
4. For the pictured comparison, three independently weighed flat emulsion brushes selected the shorter blue setting of 0.125 widths. The selection repeated with each head left out. Even the largest predicted discharges on heads D, E and F were 5.09, 5.56 and 5.38 g against 5.1, 6.3 and 6.4 g measured. The red receiver kept the original one-width setting. These are effective settings for a trial. Physical calibration of the two oil brushes requires their own wet charges and discharges. [Selection rule](bench/discharge-design.json) · [All predictions](evidence/discharge-fit.json) · [Physical measurements](https://patents.google.com/patent/US3344457A/en)

## Mechanical and numerical checks

Taylor's ideal rigid semicircular groove gives an entrained fraction of 4/π² of the filled cross section per unit travel. The native transport function gives 0.03183 cc/cm for five replenished grooves at 1 mm radius, against 0.0347 cc/cm measured in glycerine. Applied to a deforming brush, effective wet length and access to paint require separate checks. On one digital brush, the tip held 596 native volume units after the stroke, 816 after 0.16 seconds in air and 944 at equilibrium. Both pigment components were conserved while another brush moved. [Taylor’s paper](https://doi.org/10.1017/S0022112060001055) · [Compiled native and replay controls](evidence/controls.json)

A separate robot study recorded four 750 mm pulls from one dip. Under the common feed, the average fourth pull rose from 0.8% to 29.4% of the first entry's contrast. The physical heads gave 24.6% and 46.7%. The simulated first entry also lightened from 0.837 to 0.429 on the absolute contrast scale. These brushes carried waterborne paint on glossy paper. [Four pulls, absolute and normalized](evidence/four-pull-result.json) · [Source photographs](https://patents.google.com/patent/US20240197066A1/en)

The same common flat completed A–F and the absent, wiped and set controls at 1×, 2× and 4×. Two wet receiving contacts contain tagged donor, including under a thin skim. The absent, wiped and set controls return zero on both receiving coupons. Total wet volume at rest repeats to within two parts per million over 60 seconds. The 13.5 mg partly filled brush is a serious failure on the joined numerical trial. Its 0.21-pressure straight pull deposited effectively zero against 1.067 mg in the earlier model. At 192 ms, 77 hairs reported contact while their mean tip fill stayed at 25.8%. The previous brush had 80 hairs touching and a mean tip fill of 50.2%. A flat synthetic ground reproduces the failure. A matched physical pull should measure the starting distribution along the tuft, normal force and transferred mass. [A–F and both receiving coupons](evidence/gestures) · [Joined straight and crossing](evidence/joined/2x/result.json) · [Pressure and planar-ground controls](evidence/partial-charge.json) · [Capture protocol](../paint-physics/Registered-capture.md)

The following release adds a public loading-position control and a readout for the actual volume in the tips, belly, outer coat and space between hairs. It reproduced the pictured full-load oil replay. [Headless tip loading and the partial-charge experiment](../flat-oil-tip-load/README.md)

## Replay the pictured stroke

From the repository root, use Python 3 and a C++17 compiler. The recorded study contains both brush feeds. The native renderer also accepts older replay documents. Named brushes can receive different settings under `brush_feed.by_brush`. A single `brush_feed` with `wet_length_widths` and `recharge_seconds` applies to every configured brush. Existing documents use their original feeding behavior.

```sh
PAINT=outputs/flat-oil-feed/agent/paint.py
STUDY=outputs/flat-oil-feed/evidence/discharge-crossing-14.json
python3 "$PAINT" render "$STUDY" crossing.png
python3 "$PAINT" trace "$STUDY" crossing-trace.zip --at 4
```

The analysis scripts use Python 3.11+, NumPy and Pillow. `bench/public_controls.py` runs from the tracked studies and compares the registered photograph crop, forked fourth action and historical journal. `bench/figure.py` rebuilds the figure from the saved images. To recompute the scan fits from scratch, place the original RealBrush archive at the path in the repository README and run `development.py`, `paired.py` and `discharge_fit.py`, followed by `crossing_trials.py 2 --version discharge` from this release's bench directory.
