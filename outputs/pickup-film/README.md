# Wet paint picked up by a flat brush

The new headless brush lays down a connected blue film as it leaves a stripe of wet oil. V4 left gaps between the bristle tracks even where the real mark was nearly solid. The new brush improves the first brush width on all eight oil smudges held back from tuning. It still leaves too broad a mark when the actual swipe is weak. I would use this build to study wet pickup and keep v4 available for work that depends on a delicate fade. [Matched close-ups](Film-after-pickup.png) · [All eight uncropped scans and replays](Eight-oil-smudges.jpg)

## What changed in the brush

When a clean flat crosses a wet stripe, mobile paint can coat the sides of the hairs. Under pressure, the model lets the flanks of a sliding tuft print some of that coat across adjacent canvas fibers. How much it gives up depends on its outside coat, its internal paint supply, the local contact pressure, canvas relief, and wet paint already at that spot. Every deposit comes out of the brush inventory and enters the canvas at the time of contact. An agent can read this portion of the last stroke in `last_stroke.pickup_film_deposited`. The optics still approximate film thickness and color in three channels. [Native transfer calculation](agent/src/bristle.cpp)

## Where the marks match

| Median error on eight held-out oil smudges | Bristle Paint 4 | New film | Marks closer with new film |
| --- | ---: | ---: | ---: |
| Film profile, 0.125 to 1 width beyond the stripe | 0.348 | **0.132** | 8 of 8 |
| Change in contrast across neighboring samples inside the film | 0.220 | **0.040** | 8 of 8 |
| Film profile, 1 to 2 widths down the stroke | 0.204 | **0.145** | 6 of 8 |
| Occupied width at 12% contrast, in brush widths | **0.106** | 0.137 | 2 of 8 |
| Visible reach at 12% contrast, in brush widths | **0.297** | 0.3125 | 1 of 8 |

**Mark 04 shows the gain.** The real brush left a dense band as it cleared the stripe. V4 left deep gaps. Its normalized film-profile error dropped from 0.406 to 0.093 with the new rule. On the original development mark 10 it dropped from 0.422 to 0.122. [Native 1,696 × 2,792 render of mark 04](evidence/Mark-04-at-4x.png)

**Mark 08 shows the cost.** At the 12% cutoff, real oil covered 0.40 of a nominal brush width, v4 covered 0.56, and the new brush covered 0.78. The scan fades early while the simulated brush keeps a broad blue face. Development mark 11 was worse overall, with near-film error rising from 0.129 to 0.242. Across the eight held-out marks, the stronger interior improved while the faint outer edge spread too far. At a 5% cutoff v4 estimated width more closely on all eight. At 22% the new model estimated it more closely on six. [Per-mark and threshold measurements](evidence/per-mark.csv)

The paper's oil smudges come from one collection. The authors describe smudging with a clean brush or finger. The individual implement, original pressure, speed, paint charge and support are unknown. I used their recorded paths, estimated each nominal width from their annotations, and gave both engines the same blue donor, an empty flat, a primed ground and one pressure curve. The original four development marks were 00, 01, 10 and 11. The kernel, inputs and scoring code were frozen before opening 02–09. All twelve were included. The measured agreement describes optical appearance. [Princeton RealBrush data](https://gfx.cs.princeton.edu/pubs/Lu_2013_RPW/index.php) · [Original paper, sections 3–4](https://gfx.cs.princeton.edu/pubs/Lu_2013_RPW/Lu_2013_RPW.pdf) · [Protocol](bench/Protocol.md) · [Frozen hashes](bench/frozen.json)

For each mark I measured how much the image changed from before to after the stroke, relative to the original stripe's contrast. I sampled across the full width along the annotated spine, excluding the stripe itself, and compared averages in small areas. Each mark has equal weight. The texture measure is the mean absolute change between adjacent samples across the central 80% of the brush width. With the reference shifted sideways by 0.04 brush widths in either direction, the near-film result improved on seven or eight of eight. When both simulated brushes began lifting earlier, the candidate again beat v4 on all eight. [Scores and registration checks](evidence/scores.json) · [Measurement code](bench/smudges.py)

## How the mark changes with resolution

The new engine keeps brush width, hair count, paint supply, weave spacing and motion in the same material units as the canvas gains pixels. Each native cell simulates its own paint inventory and drying. The table gives the median change in the first brush width when replaying the same 12 gestures at a higher resolution.

| Native output compared at the same display size | Bristle Paint 4 | New film with material scale |
| --- | ---: | ---: |
| 1× to 2× | 0.207 | 0.007 |
| 1× to 4× | 0.219 | 0.008 |

These paired tests used a common smaller geometry to fit v4's 256-pixel brush limit at 4×. On mark 10, v4 changed the receiving brush from 68 hairs at 1× to 269 at 4×. The new engine kept all 68 hairs and the same paint supply. Disabling material scale on the new film gave a median 1× to 4× change of 0.072. [Matched resolution close-ups](Render-resolution.png)

At the working size used for the optical comparisons, up to 650 pixels along the longer scan dimension before padding, the new engine's median 1× to 4× change was 0.0068 across all twelve. An additional check at the original scanner dimensions gave 0.0065 for the four specimens that fit the public 4× canvas limit, including the weak mark 08. The receipt identifies the four measured marks and the eight that exceeded that limit. [Scanner-size results](evidence/scanner-resolution.json) · [Native 4× clean-landing detail](evidence/first-landing-native-4x.png)

## Loaded brush, real footage and clean landings

The loaded blue pass across wet yellow shows little change between v4 and the candidate. In the MoMA footage the slow lift has a strong dark rim in 18 of 29 sampled sections. Both engines produce it in all 29. The median rim-to-film darkness difference is 20.55 percentage points in the footage, 21.60 in v4 and 21.63 here. The quick release still fades too far. Bizarro’s live brush produces a lighter, broken trail on this gesture. Its automatic brush orientation and material differ, and its slow tip falls below the measurement threshold. [MoMA, v4, new film and Bizarro side by side](Loaded-crossing.png) · [Filmed stroke at 8:55](https://www.youtube.com/watch?v=r7sJ_WNiSrs&t=535s) · [Bizarro’s Brushes](https://brushes.bizar.ro/) · [Sampled sections](evidence/loaded-crossings.json)

A second control changed only the wet stripe from yellow to red. The new brush carried the donor color into two later marks on clean ground. At 1× the swap changed 1,852 and 740 pixels in the two landing areas by at least four RGB levels. After the underlying stripe aged, both landing areas matched the absent-stripe control byte for byte. Wiping the receiving brush before landing, or drawing in air, left bare ground. All controls passed at 1×, 2× and 4×. The v4 dry, edge-turn, lift, conservation, concurrency, and replay checks also passed. A 3× headless session produced identical pixels after a fork, restart and exported replay. [Control and scale measurements](evidence/scores.json) · [V4 regression suite results](evidence/v4-regressions.json) · [Public session receipt](evidence/scaled-session.json)

## Run the headless agent

From this directory, render the original blue pickup study or start a persistent agent session.

```sh
python3 agent/paint.py render studies/pickup-smudge-10.json smudge.png
python3 agent/paint.py serve wet-film.sqlite --study agent/studies/blank.json
```

To replay a gesture with more pixels, set integer `canvas.pixels_per_unit` to 2, 3 or 4. Multiply canvas dimensions, brush widths and pose X/Y coordinates by the same factor. Use the same seed, times, rotations, pressures and load amounts. Omitting the field selects 1×. Existing v4 gesture JSON can be rendered directly. For a saved v4 session, export its gestures with v4 and start a new database using this build. The native kernel ID is `28189ada51550673`. Python 3.9+ is sufficient for painting. A macOS arm64 library is included, and other supported systems can compile the supplied C++17 source.

The verification runner also uses NumPy, Pillow, the original v4 study and analysis bundle, a C++17 compiler, and the hash-checked Princeton archive. From this workspace run the command below. Pass `--fixtures`, `--archive` and `--work` to use other local copies. It builds both kernels from source and writes the raw gestures, ledgers, profiles and comparison panels. [Reproduction receipt](evidence/reproduction.json) · [Runner](bench/reproduce.py)

```sh
python3 bench/reproduce.py
```
