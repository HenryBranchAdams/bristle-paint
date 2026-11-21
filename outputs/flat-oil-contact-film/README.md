# A wet flat carrying blue through a red stroke

The revised brush keeps Henry’s preferred pigment rendering and changes the paint a loaded hair collects and prints. The full stroke and both close-ups show the same registered part of the scan and the two replays. The real stroke enters at the upper right and exits at the lower left. [Matched comparison](Wet-blue-crossing.png) · [Replayable stroke](evidence/wet-crossing-14.json)

The new backing test follows the same paint deposit on dark and light ground. Across thirteen scanned oil crossings, 11.6% of the lift samples are pale. The current renderer gives 45.3%, and an independently fitted optical trial gives 47.1%. The long-pull close-up shows where the brush runs thin before it leaves the surface. [Matched lifts and full experiment](Optical-lift.md) · [Comparison sheet](Lift-and-backing.png)

## What changed in the mark

At the 2× simulation grid, the first brush-width after the stripe now carries 0.389 visible blue, against 0.249 previously and 0.400 in the oil scans. A score of zero corresponds to unblended red or ground and one to the blue donor. Between one and two brush-widths the signal increases from 0.155 to 0.226, with 0.333 measured. Each of the thirteen strokes contributes equally. The old and new replays use identical starting RGB, load, pressure history, path, seed, ground and camera sampling. The archival scans supply the path and endpoint geometry. The photographs do not supply real forces, brush charges, wet densities or film thicknesses. [All 2× comparisons](evidence/score-2x.json) · [Source images and method from Lu et al.](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php)

| At the common camera grid, 13 marks | Scanned oil | Previous engine | Revised engine |
| --- | ---: | ---: | ---: |
| Blue signal, 0.125–1 brush-width beyond the donor | 0.400 | 0.249 | 0.389 |
| Blue signal, 1–2 widths | 0.333 | 0.155 | 0.226 |
| Pixelwise blue-signal error, near | — | 0.220 | 0.184 |
| Pixelwise blue-signal error, farther | — | 0.217 | 0.186 |
| Difference across neighboring bristle tracks, near | 0.071 | 0.138 | 0.117 |
| Visible ground in the last 9% of the annotated path | 11.6% | 43.4% | 45.3% |

Pixel error decreased on nine of the thirteen strokes in the near region and ten farther out. Some tracks still have too much contrast. The example’s ending has white gaps where the scan shows continuous, dark red-blue paint. Each ending was sampled over the central 60% of the nominal receiving brush width. The table uses a 12% contrast threshold and positions beyond the original donor. The underlying report also evaluates 6% and 24%. The real timing of the lift is unknown. [Stroke endings and threshold sensitivity](evidence/stroke-ends.json)

## Why the blue travels differently

Previously, the external paint on a loaded tuft could lose much of its contact with the ground simply because a large inventory of fresh paint still occupied the belly. The new option estimates the depth of paint already on each bristle’s exposed side from its local inventory and contact area. That paint can print alongside the tip. A moving, already-wet hair can also lift part of the mobile bed swept by its diameter. Each withdrawal is limited by the paint available on the support and the room on the hair. The effect follows wet material of either color. Turning off donor tagging gives an identical RGB render. [Native transfer](agent/src/bristle.cpp) · [Journal and color checks](evidence/public-checks.json)

The model uses a symmetric half-split for the portion of a wet interface it intercepts. This is a trial assumption. Controlled liquid-bridge experiments show that surface wetting also affects transfer. Contact length and the film-depth scale for this brush still need calibration. [Chen, Tang and Amirfazli, liquid transfer experiments](https://pubmed.ncbi.nlm.nih.gov/24647865/)

Tracing every transfer in example 14 shows that the receiving brush collected 910 donor-volume units and laid down 846 during the red stroke. The previous brush collected 765 and laid down 631. The revised brush finished with 63 donor units on its hairs, against 134 previously. During the last 9% of the motion it deposited 12.5 donor units, close to the previous 13.3. Most of the additional blue lands earlier. These are native material volumes. [Donor amounts by bristle contact and release phase](evidence/example-transfers.json)

The end of the mark separates surface coverage from optical visibility. On the revised replay, an average 45.3% of the sampled ending reads as ground, but only 4.3% of the sampled native area has zero paint. Shortening the modeled lift from 9% to 3% of travel reduces visible ground to 37.4%. Doubling only the receiver’s capacity and initial dose reduces it to 18.1%, while its farther blue signal falls to 0.204. Neither altered input was used in the comparison sheet. A tared charge and a wet thickness measurement in the same ending would distinguish a thin, transparent deposit from insufficient release or an incorrect handle motion. [One-input controls](evidence/ending-sensitivity.json)

## Resolution and the next two prints

At 1×, the thirteen-stroke near score is 0.409. At 4×, on the three designated examples, the scan gives 0.307, the previous replay 0.204 and the revised replay 0.388. On that subset the mean near pixel error increases from 0.173 to 0.188 at 4×. This is a real failure of the comparison. The three-case figures describe a different sample from the full thirteen-case averages. [1×](evidence/score-1x.json) · [Three 4× examples](evidence/score-4x.json)

Keeping the same three marks and the exact same eligible scanner pixels at every resolution gives a more direct comparison. The revised near signal is 0.438, 0.402 and 0.388 from 1× to 4×. On those same marks the previous results were 0.299, 0.239 and 0.204. The revised farther signal is 0.235, 0.216 and 0.208 against the scan’s 0.224. [Same pixels at all grids](evidence/same-pixels-across-grids.json)

The separate joined test fixes a 13.5 mg starting straight-pull load, a capacity weighing, two wet densities and one registered depth scale. Both engines give the same straight result at a given grid. The wet crossing changes what is available to the next two receiving areas. At 2× the old brush prints 0.378 mg and 0.186 mg of donor on those receivers. The revised brush prints 1.118 mg and 0.482 mg. At 4× the revised amounts are 1.111 mg and 0.478 mg. These are manufactured specimens. No physical receiver assay accompanies these masses. [1×](evidence/receivers/1x/result.json) · [2×](evidence/receivers/2x/result.json) · [4×](evidence/receivers/4x/result.json)

Comparing the shape of each receiver deposit at 1× and 4× also exposes a cost. After normalizing each deposit to unit mass and registering the grids, 5.0% of the first blue print and 3.2% of the second would have to move to match the other resolution. The previous brush gave 4.0% and 2.8%. This test measures where the simulated paint landed and complements the two mass readings. [Registered receiver maps and total-variation distances](evidence/same-pixels-across-grids.json)

At 1×, 2× and 4× the fresh straight pulls, pressure-and-lift contact samples, no-reload depletion series and resting height fields reproduced the prior controls exactly. The turn and reversal changed where the brush retraced wet paint. Wet crossings and crossings through a thin coat printed donor on both later landings at every grid. With the donor absent, wiped off the brush after crossing, or left to set for 900 simulated seconds before crossing, both landings were clear of donor. The largest relative paint or donor balance discrepancy across the controls was 0.000054%. [Three-scale gesture and inventory checks](evidence/gesture-checks.json)

## Replay the stroke headlessly

Run these commands from this directory. The study carries the original actions and selects `"wet_exchange": "film_split"`. Earlier saved studies keep their original transfer convention. Both modes use the same pigment and optical functions. The preferred loaded pull and dry tail reproduce byte for byte even with the new transfer convention enabled. The saved three-swatch baseline can still be replayed in full. [Saved color choices and render hashes](evidence/public-checks.json)

```sh
python3 agent/paint.py render evidence/wet-crossing-14.json /tmp/wet-crossing.png
python3 agent/paint.py measure evidence/wet-crossing-14.json /tmp/wet-crossing-fields.zip --layers
python3 agent/paint.py serve /tmp/blue-crossing.sqlite --study evidence/wet-crossing-14.json
```

The last command starts the editable journal. The red stroke is revision 4. Revisions 1–3 prepare the blue stripe and load the red brush. Forking at 3 gives an agent exactly the same starting paint and wet canvas for a handle-path or lift edit. [Public tool](agent/paint.py) · [Comparison design](bench/comparison.json) · [Source and scoring script](bench/crossings.py)
