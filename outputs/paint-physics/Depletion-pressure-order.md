# Does a pressure dip shorten the depleted flat’s tracks?

Tested on the release baseline `22d3a12cb9fa5692e81f10e816458cf44620356b`. Keep oil-fast for ordinary painting. The tested pressure changes are ordinary public stroke inputs.

The existing local-contact rule reads the charge at the working edge. Tip affinity and coat refill gave later firm pulls more paint while the light film stayed continuous. The Thaw lean controls showed that a lifted group can leave a channel that nearby tips and pressure flow partly fill. The earlier single positive pressure pulse also spent substantially more paint. This comparison isolates the order of a short dip and press on the same path. [Local light contact](Local-light-contact.md) · [Tip refill](Tip-refill.md) · [Coat supply](Coat-supply.md) · [Thaw contact](Thaw-contact.md) · [Pressure pulse](Linen-and-pickup.md#two-real-marks-and-a-pressure-pulse) · [Track takeover](Track-takeover.md)

Both edited gestures superimpose two equal triangular lobes of ±0.09 command pressure over the same interval centered on the midpoint of travel. Its endpoints are 0.6 brush widths to either side. The lobes have zero combined pressure-time area. Handle position, speed, ferrule angle, lean, touchdown and ending are the same functions of time. The original pressure can vary across the window on the crossing and receiver controls. The two edited arms share the same added knot times. Compared with stock, those knots can change where the solver samples the motion. The half-step control tests the sensitivity to that discretization. Each arm starts from its own identical replay prefix, then carries its own remaining charge between pulls. The three straight pulls use a 3 mm flat, charged once at 0.20 or 0.86, with prepared cotton proxy and the current oil-fast contact, surface and pressure settings. We also replayed the preceding 157 actions of *Thaw at Dusk II* and applied the two edits to action 158 on the narrow 0.85 mm edge brush. This is earlier than the three shoreline marks used for the prior Thaw contact comparison.

The audit reads geometric support, positive firm bearing, tip and coat stock, and actual direct delivery at resolved poses. The pressure diagnostic removes squeeze pressure for the dip-first light sequence. The same-site fill count requires under 1 µm of gain without pressure, at least 1 µm with pressure, no measured direct or other bristle deposit at that site, and a positive transfer residual. The residual subtracts signed brush exchange from the measured canvas change. The no-pressure sequence can alter later brush stocks, so the comparison is most direct on the first pull. The report distinguishes cells left exactly bare from cells with a submicron film. Both counts describe the modeled receiving surface. The matched-occupancy thickness run uses the thickest 25% of the same fixed body window at each pitch and expresses run length in brush widths.

Werner et al. photographed a lower linen mark that fades, regains color without widening appreciably, then fades again. Its pressure and charge were unrecorded. The colored lanes on the independent ArtStroke sheet also vary more than the simulated tracks in earlier comparisons. Those photographs conflate thin paint, pigment contrast, support and lighting. They offer an appearance reference for interruption and recovery. Local wet height and bearing would need separate registration. [Werner et al., figure and conditions](Linen-and-pickup.md#two-real-marks-and-a-pressure-pulse) · [ArtStroke figure and appearance measurement](Wipe-delivery.md#an-independent-published-oil-sheet)

## What changed

| Prepared ground, 50 µm | Stock | Dip first | Press first |
| --- | ---: | ---: | ---: |
| Light charge, three deposits in native volume units | 16.32 / 6.04 / 4.90 | 16.77 / 6.24 / 5.07 | 17.13 / 6.27 / 5.10 |
| Loaded, three deposits in native volume units | 362.69 / 228.93 / 175.70 | 383.48 / 260.91 / 208.49 | 387.74 / 272.13 / 218.08 |
| Wet crossing, blue picked up | 72.88 | 71.32 | 100.42 |
| Two clean prints, blue deposited | 20.51 / 7.37 | 19.79 / 7.39 | 26.86 / 11.56 |
| Thaw II passage, gross deposited | 121.34 | 113.78 | 112.51 |

The third light pull stays pale at ordinary size. The dip interrupts some thin tracks under magnification, and the following press thickens a short patch. The share of top-quartile thickness sites in runs of at least one brush width falls from 27.5% to 10.1% at 50 µm, from 20.8% to 5.2% at half motion steps, and from 16.0% to 10.0% at 25 µm. The median run shortening reverses at half steps. At every sampling, fewer than 0.1% of sites in the third body reach 5 µm in either edit. The ends retain their original gesture. The shorter long runs therefore describe pale paint in the body. [Three light pulls](evidence/depletion-pressure-order/Three-light-pulls.png) · [Third pull at 25 µm](evidence/depletion-pressure-order/Third-light-pull-native.png)

During the first half of the third dip-first window, 22–24% of audited hair samples bore against the firm bed. At a resolved pose, those hairs held about 16–17 units in tip and coat, against about 86 on unsupported hairs. Direct release across those two quarters totaled 0.41 units. The stock window had 37–38% firm bearing with roughly 29–31 units on those hairs and put down 0.75 units. In the two quarters with extra pressure, 60–62% bore and direct release rose to 1.53 units. The light baseline therefore includes weak release while bearing. The dip also strands more paint on hairs above the support. With squeeze pressure enabled, the first dip-first pull fills 0.19 mm² of the operational thin-gap sites at 50 µm, 0.06 mm² at half steps, and 0.47 mm² at 25 µm. Areas that were exactly bare without pressure account for 0.190, 0.058 and 0.461 mm², respectively. The existence of pressure-only filling survives refinement. Its extent varies with sampling.

The loaded third pull gains a conspicuously smoother and fuller trailing body. Its dose increases by 19% with dip first and 24% with press first. The dip-first crossing and two prints stay within about 4% of stock in tagged pickup and carry across all samplings. The lower-side peak height falls by 6–10% and the front peak changes by −2% to +5%. Press first raises tagged pickup by 36–38%. It raises carry on both receivers, including a 53–57% increase on the second. Both edits change the paint the loaded brush lays, and press first changes the wet crossing too much for this to serve as a general depleted-brush control. [Loaded third pull](evidence/depletion-pressure-order/Third-loaded-pull.png)

The previously untuned Thaw II passage transfers 6–7% less paint at both movement steps. Every site in the crop that gained paint already held paint, and about half of those sites were set. The passage remains a continuous dark band at ordinary scale, with a local change along the edge at native detail. At the half-size overview, each edit changes fewer than 150 of 165,000 pixels by at least five RGB codes in any channel. Keep the stock gesture here. The bench supports a deliberate pressure accent where the painter wants one. It supplies no reason to change the engine or choose a new versioned setting. [Native painted passage](evidence/depletion-pressure-order/Thaw-II-native.png) · [Public whole-painting views](evidence/depletion-pressure-order/Thaw-II-overview.png)

## Reproduce

```sh
PYTHONPATH=engine:bench python3 bench/depletion_pressure_order.py /path/to/output
python3 paint.py render /path/to/output/painting-dip-first.json /path/to/painted-prefix.png
```

The Python bench needs NumPy, Pillow and a C++17 compiler. It emits exact replayable studies, per-mark measurements and native comparison plates. Rows in each plate are stock, dip-first and press-first. The private audit build changes instrumentation and optionally the maximum pose step. The 50 µm runs use the ordinary maximum step of 0.72 engine units. The half-step runs use 0.36, and the 25 µm runs use finer material pixels at the original movement limit. Physical dimensions are fixed. The painted passage stays on the archived 50 µm grid with standard and half movement steps. All 12 public renders match their audited RGB at 50 µm. Across the audited sequences, the largest absolute paint error is 0.012396 native volume units, in the painted prefix and passage. The largest tagged-pigment error is 0.000374 units. [Measurements and public replay hashes](evidence/depletion-pressure-order/report.json) [Edited journal reopen and export](evidence/depletion-pressure-order/edited-journal.json) · [Archived journal reopen, fork and continuation receipts](evidence/depletion-pressure-order/archived-journals.json)

Re-run the released archive checks with the existing regression helper.

```sh
PYTHONPATH=engine:bench python3 - <<'PYTHON'
from pathlib import Path
from tempfile import TemporaryDirectory
from regression import recent_journals

with TemporaryDirectory() as folder:
    print(len(recent_journals(Path(folder))))
PYTHON
```
