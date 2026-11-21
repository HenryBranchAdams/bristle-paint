# Where the blue changes between a crossing and two prints

A clean flat crosses blue under two fresh red strokes, turns through 78°, then prints twice on separate clean patches. An earlier replay found that the first print lost 1.182 µg of blue when all three stages ran at 4× instead of 1×. Most of that difference showed up as paint leaving the outside of the hairs. To locate its origin, this experiment changes the grid independently at stripe preparation, pickup and printing. [Original gesture and controls](Ferrule-turn.md)

## Print the same loaded hairs

Each row below starts with the same receiver on three clean canvases. The copy includes the tip, belly, outside coating and paint between hairs, their pigments, and the mechanical state of every hair. The two printing gestures run in sequence. Each number is the blue mass in the first / second print, in µg.

| Grid used to prepare and cross the stripe | Print at 1× | Print at 2× | Print at 4× |
|---|---:|---:|---:|
| 1× | 4.383 / 3.191 | 4.387 / 3.190 | 4.388 / 3.191 |
| 2× | 3.872 / 3.332 | 3.876 / 3.332 | 3.879 / 3.332 |
| 4× | 3.198 / 2.900 | 3.200 / 2.900 | 3.202 / 2.899 |

Across both the turning and fixed-angle receivers, changing just the printing grid changed first-print blue by at most 0.0071 µg and second-print blue by at most 0.0026 µg. The diagonal reproduced both prints from the end-to-end replays within 0.0000001 µg. These checks concern integrated mass. Fine streaks with equal mass can have different widths and positions.

## Cross the same wet stripe

A second exchange freezes the bed just before the crossing. Each finer child cell inherits its parent’s paint depths, pigment mixtures, ages and contact history. The receiving grid keeps its own sampled ground relief and tooth. This preserves total material and the blue tracer while allowing the contact calculation to run on a finer grid. Coarse cells become flat patches within the finer representation. Every pair below prints on the same 4× grid.

| Stripe preparation | Crossing grid | Blue on bed before crossing (mg) | First print (µg) | Second print (µg) |
|---|---:|---:|---:|---:|
| 1× | 1× | 0.4211 | 4.388 | 3.191 |
| 1× | 2× | 0.4211 | 4.047 | 3.011 |
| 1× | 4× | 0.4211 | 3.852 | 2.864 |
| 2× | 2× | 0.6201 | 3.879 | 3.332 |
| 2× | 4× | 0.6201 | 3.753 | 3.193 |
| 4× | 4× | 0.6797 | 3.202 | 2.899 |

Along this refinement path, changing the crossing from 1× to 4× on the frozen 1× bed removes 0.536 µg from the first print. Rebuilding the bed at 4× with the crossing still at 4× removes another 0.650 µg. For the second print the same two changes give −0.327 and +0.035 µg. These are conditional changes in a nonlinear system. The finer bed starts with more blue yet yields less blue on the first print.

## Weigh the stripe after each pass

All three gestures start with a 38 mg donor charge. Weighing the canvas after each stroke locates the first large divergence.

| Blue on canvas (mg) | 1× | 2× | 4× |
|---|---:|---:|---:|
| Initial blue pull | 2.984 | 2.962 | 2.953 |
| After first red cover | 1.541 | 1.607 | 1.628 |
| After second red cover | 0.421 | 0.620 | 0.680 |

The 4× initial pull left 0.031 mg less blue than the 1× pull. The first red brush removed 0.118 mg less blue at 4×, and the second removed 0.172 mg less. Both red strokes therefore contribute to the excess blue on the finer bed. Only the later clean receiver uses the pressure-driven displacement option in this study. The two covers expose a grid-sensitive exchange even before that option comes into play. The next controlled comparison should replay a single red cover over the same blue thickness profile and record its local donor uptake and remaining mobile depth.

## Reproduction

Run `python bench/brush_exchange.py` with NumPy and a C++17 compiler. The benchmark builds a temporary copy of the production kernel with two test-only state import functions. It checks the clean receivers, starting brush inventories, regional donor mass against recorded transfer events, and conservation through the final wipe. The tables report simulated masses. A matched physical trial would weigh or assay the donor remaining after each cover, then measure each clean print separately. [Full measurements](evidence/brush-exchange/exchange.json) · [Benchmark](../../bench/brush_exchange.py)
