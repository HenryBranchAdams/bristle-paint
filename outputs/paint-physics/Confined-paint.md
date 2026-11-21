# How far can a bristle push a finite film?

The current pressure solver can carry paint across empty space under a tool. It balances paint and pigment while depositing the right quantity in the wrong place. A new reference solver lets displaced liquid fill the available gap before it pushes liquid farther. It passes a finite-puddle test that the current engine fails.

## A wet edge with a known destination

A 0.60 mm radius puddle initially spans a 20 µm gap between parallel plates. The upper plate moves down to a 16 µm gap. Its nearest edge is 1.60 mm from the center, well beyond the liquid. In the ideal thin-gap model a circular, incompressible puddle has volume πr²h, so the final wet radius is 0.671 mm. This tests the final footprint at a prescribed gap. The time, applied force, meniscus, slip and yield behavior of a particular oil remain separate measurements. Moffatt, Guest and Huppert photographed viscous drops spreading between glass plates and derived this volume relation. [Theory and experimental photographs](https://www.damtp.cam.ac.uk/user/hkm2/PDFs/Moffatt2021c.pdf)

![Wet depth under the square plate after 32 equal downward increments, compared with the radius from the finite starting volume](evidence/relief-displacement/Confined-front.png)

| 50 µm cells, 32 equal increments | Radius containing 99% of the paint | Paint outside the plate |
| --- | ---: | ---: |
| Uniform filled-gap prediction | 0.668 mm | 0% |
| Current engine’s pressure solver | 2.810 mm | 21.1% |
| Gap-limited reference solver | 0.679 mm | 0% |

The native test calls the engine’s pressure routine with a prescribed flat contact. Dry cells underneath that contact currently transmit pressure, and its interior provides no place for incoming paint to stop. The solver delivers paint to the plate rim and beyond. A single downward increment at the same final gap already sent 21.1% outside. Splitting the movement increased how far the paint traveled after it arrived there. Both native paint ledgers balanced.

The independent two-dimensional solve gives every cell under the plate a capacity equal to the available gap. Pressure is nonnegative. Where a cell is partly filled it can accept liquid at zero pressure. Where the gap fills, excess liquid moves through its four shared faces. The pressure solve uses no target radius. A separate transport step carries the pigment along those face flows. The initial left half of the puddle was tagged. At 1×, 2× and 4×, with 1, 8 or 32 downward increments, total paint and tag were conserved and every result stayed beneath the plate. At 32 increments, error in the 99%-mass radius fell from 0.095 to 0.029 to 0.012 mm with refinement. This is an independent numerical reference for a filled gap. Coupling it to the moving tuft requires a local gap beneath each contacting hair. [Native pressure results](evidence/relief-displacement/finite-puddle.json) · [Reference results](evidence/relief-displacement/gap-projection.json) · [Reference solver](../../bench/confined_front.py)

## Dry tracks and a loaded crossing

Five variants of the current routing law were exercised before the finite-puddle test. They isolate the effect of a rise in the firm surface, existing wet paint on the receiving side, and the distance pressure can travel through thin open film. Each fourth pull started with the identical complete brush from the first three pulls. The wet crossing used a separate, matched paint bed, a deep pass, and two clean receivers.

| Pressure routing | Bare cells in the dry crop, of 5,760 | Median film at sites skipped by direct delivery, µm | Forward gain at wet crossing, nL | Blue on next two prints, µg |
| --- | ---: | ---: | ---: | ---: |
| Current | 0 | 0.105 | 0.926 | 2.639 / 2.459 |
| Limit uphill transfer at every face | 80 | 0.031 | 0.507 | 3.036 / 2.786 |
| Limit uphill transfer only into initially dry cells | 30 | 0.175 | 0.954 | 2.655 / 2.479 |
| Reduce the uphill barrier by the receiving film depth | 80 | 0.035 | 0.742 | 2.810 / 2.597 |
| Shorten pressure travel in thin open film | 0 | 0.035 | 0.117 | 2.692 / 2.520 |
| Combine the last two changes | 82 | 0.024 | 0.116 | 2.850 / 2.648 |

The straight pull used a quarter load on the 50 µm cotton-derived ground. The crop was 8 × 1.8 mm. With displacement off, the tips skipped 421 sites and all 421 stayed bare. The rule that limited every uphill transfer left 77 of those 421 bare and emptied three additional sites. The eased barrier reduced the number of skipped sites receiving more than one modeled micrometer of paint from 81 to 3. The thickness conversion is a simulation setting. The forward gain subtracts direct brush pickup and release from the change on the canvas. Each print measures the tagged blue that reached a clean receiver. Side piles, complete inventories and images are in the records. [Whole protocol and accounting](evidence/relief-displacement/trials.json) · [Matched native color and coverage crops](evidence/relief-displacement/Fourth-pull.png)

The finite-puddle test explains why choosing a barrier by its best-looking dry crop is risky. A further step test put a 20 µm rise directly beside a 4 µm wet film. At 4× a red precoat of only 10⁻⁹ native depth units changed the stock model’s blue delivery across the step from 1.674 to 1.037 native volume units. That numerical change opens a pressure path. The film-sensitive rule removed this jump at all three grid sizes, but at 4× it also cut the forward wet pile by 87%. None of the five options has earned the recommended configuration.

The step tests included duplicate overlapping tips and an identical held pose. Neither added displacement. Collinear subdivisions of the public pull replayed identically. Subdividing the *actual normal approach* exposed another difference. With the eased barrier at 4×, one step delivered 0.535 native blue volume across the rise, four delivered 0.101 and 64 delivered 0.008. In a registered crop at common physical coordinates the quarter-load tips skipped 0/360 cells at 1×, 15/1,440 at 2× and 423/5,760 at 4×. The one-pixel origin shift relative to the historic 4× crop lets all three grids cover precisely the same area. [Normal approach sweep](evidence/relief-displacement/normal-approach.json)

## What the real marks resolve

Six Princeton RealBrush scans served as a separate visual comparison after the five trial rules were specified. The three regular oils were marks 23, 24 and 25. The thick oils were 10, 14 and 17. Width and pigment estimates came from marks 00–03 on each sheet. Each rule replayed the same annotated centerline, load and assumed two-width lift on the same cotton-derived relief. The photographs document appearance. They supply neither the actual pressure and tilt nor a registered map of the bare support.

In the final quarter brush width, 953 samples in the regular oils and 84 in the thick oils crossed the dark-contrast threshold. All six routing modes missed all 1,037 of those locations. In the final *whole* brush width the eased barrier slightly improved mean contrast error for thick oils (0.262 to 0.260) and worsened it for regular oils (0.306 to 0.308). The registered samples share strokes. They carry no independent force or thickness information. [Numbers by specimen](evidence/relief-displacement/registered-oils.json) · [Lu et al., RealBrush](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php)

![Two physical scans and matched replays. Whole marks above, matching endpoint windows sampled at the original scan pitch below](evidence/relief-displacement/Oil-endings.png)

The recommended flat remains the version-two oil study. Next use the measured surface and overlapping tip geometry to estimate available gap inside the live brush contact. Check the finite puddle first, then a partially wetted contact moving across a ridge and the loaded wet crossing. For physical validation, measure the bare ground and the wet film at the same positions before and after the pass. The published detail of yellow and white oil skipping across textured, dried underpaint supplies a useful visual reference for the intervening gaps. [Van Ruytenburch’s sleeve, Fig. 2d/e/j](https://pmc.ncbi.nlm.nih.gov/articles/PMC12360951/)

## Reproduction

Run from the repository root with the project’s analysis dependencies and a C++17 compiler. The alternative native laws compile into a temporary benchmark library. The public renderer and stored journals use their versioned kernels.

```sh
python3 bench/relief_displacement.py
python3 bench/confined_front.py
python3 bench/relief_oils.py /path/to/RealBrush.zip
```
