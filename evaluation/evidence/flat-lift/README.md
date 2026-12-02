# Moving withdrawal with a loaded oil flat

Keep Flat v4 for live use. The strongest trial that retained the sparse ending raised the full ending from 17.68% to 46.64% coverage. The film shows 91.60%. Its painted band still ends early, so the experiment missed the greater-than-65% gate. [Oil-flat investigation #111](https://github.com/HenryBranchAdams/bristle-paint/issues/111) · [Integrated base 3e42b32](https://github.com/HenryBranchAdams/bristle-paint/tree/3e42b325058755da70d37e4999ecc891d80b1f15)

![Four registered filmed endings beside the studio flat, Flat v3 and v4, and moving withdrawal trials](filmed-lifts.png)

## What changed on the canvas

The 50 px replays use the four original registered gestures and their common charge request, seed and prepared ground. The light and the 12% contrast threshold follow the oil review. The threshold is measured along each mark's photographed paper-to-body color axis. Coverage uses the last third of the registered down-frame extent. Each of the 24 trial settings applies to all four gestures. [Scoring method and film](../../OIL.md) · [Coordinate registration](../../../outputs/paint-physics/Flick-registration.md)

Mark 2's three body sections at rows 68, 85 and 100 contain 48, 43 and 42 visible pixels in the film. Flat v4 reaches 26, 27 and 27. At the corresponding poses, its firm hair centers span 12.93, 18.73 and 16.42 px across the frame. Its transfers reach 32, 41 and 44 sites at those sections. The body is therefore both narrow at firm contact and thin where some paint reaches the outer sites. Of 927 missed painted sites in the terminal window, 614 receive a direct transfer. The other 313 receive no direct transfer.

The first trial lets charged outer hairs seat under broadside travel and gradually recover in elapsed time. Shortening their effective setback raises mark 2's body coverage from 51.02% to 86.75%, against 89.02% in the film. Terminal coverage stays at 17.68%. A stronger recoil term lets those shoulders project toward the support as the ferrule unloads. The separate thickness trial multiplies the demand of the existing peeling sheet during moving contact. It draws from the existing per-hair wet stores and uses the same opacity. Four times the demand raises mark 2 to 21.36%. At 16 times the demand, mark 2 reaches 29.84% and mark 1 reaches 25.55%, over the sparse threshold.

The combined trials extend wet contact and thicken its parting film. The wide version recruits short hairs into Flat v4's sideways splay, leaving flared lobes across the pull. A follow-up progressively restrains the outer shoulder paths at half a nominal brush width on either side of the ferrule. The bounded wide trial raises coverage on mark 2 by 2.72 points over the wide version and reduces that flaring. At rows 113, 120 and 128 in the full ending its visible widths are 41, 13 and 0 px. The filmed widths are 43, 45 and 43 px. The sparse ending still has separated tracks. Increasing extension and recovery farther reaches 50.24% on mark 2 and also raises mark 1 to 26.32%. These large coefficients test sensitivity. The footage gives no measured pressure, wet brush inventory or contact line to calibrate them. [Trial parameters, section widths, transfer routes and balances](measurements.json) · [Native research patch](withdrawal.patch)

| Visible final third | Mark 1 | Mark 2 | Mark 3 | Mark 4 |
| --- | ---: | ---: | ---: | ---: |
| Filmed oil | 7.74% | 91.60% | 36.92% | 56.70% |
| Studio flat | 31.16% | 36.16% | 47.03% | 51.12% |
| Flat v3 | 14.45% | 17.52% | 27.23% | 23.53% |
| Flat v4 | 14.39% | 17.68% | 27.33% | 23.63% |
| Wet shoulders | 14.39% | 17.68% | 27.49% | 23.86% |
| Thicker sheet | 18.19% | 21.36% | 32.31% | 29.53% |
| Wide combined | 23.81% | 43.92% | 40.51% | 45.86% |
| Bounded wide combined | 24.58% | 46.64% | 41.85% | 47.02% |
| Bounded extension limit | 26.32% | 50.24% | 42.31% | 50.14% |

Both following prints transfer paint in each replay. On mark 2 the bounded wide trial puts 0.423 and 0.376 mm³ on the receiver prints with the trial head still enabled. Flat v4 puts 0.102 and 0.092 mm³ on the same gestures. The greater receiver deposits include the change to working contact on those prints. The largest absolute residuals over the four marks and both subsequent prints are 0.000304 for paint and 0.0003072 for tracer, within the 0.001 native-unit bound.

## Stationary pulses and a new withdrawal angle

The four 40 px cases replay the archived low- and high-pressure pulses and their matched holds. The two Rebelle exports for each comparison decode to identical unlit, finished and bump fields. In Bristle, Flat v4 and the sampled trial arms give exact pulse/control equality in RGB, thickness, amount and tracer. The bounded wide trial scores 95.32 on both low-pressure cases and 47.52 on both high-pressure cases. Flat v4 scores 95.32 and 86.54, respectively. The larger moving contact accounts for the high-pressure regression. [Archived stationary fixtures](../rebelle-oil-tools/README.md)

The separate native angle check turns the ferrule by −35° during moving withdrawal on the same prepared support. The bounded wide trial leaves 38.42% terminal coverage against 15.14% for Flat v4. The pose list is synthetic and provides an internal angle comparison. [Fresh angle image](fresh-angle.png)

## Reproduce

Run with Python, NumPy, Pillow, Git and the usual C++17 kernel build tools. The research runner applies the patch to a temporary copy of the native sources and calls an explicit per-brush setter. The released-only run uses the local kernel and versioned heads. All 22 corresponding control arms returned identical field hashes and scores across the two builds. Each output folder gets a numerical receipt, film and angle comparisons and hash-checked stationary reference fields.

```sh
python3 evaluation/flat_lift.py work/flat-research
python3 evaluation/flat_lift.py work/flat-release --released-only
python3 evaluation/evaluate.py oil work/flat-oil-review
python3 -m unittest discover -s tests -p test_versioned_flat.py -v
```
