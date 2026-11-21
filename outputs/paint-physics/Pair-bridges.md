# What prints between the hairs as the flat lifts?

Most of the light flat’s interhair deposit came from pairs the engine classified as mechanically ungrouped. Requiring a grouped pair removed 94% of this route on prepared ground. The rounded ending remained visible. Changing the paint source alone had little effect on the first mark and changed how much paint reached the next two. The artist starter keeps its current brush and prepared support.

## Two hairs with known inventories

Two radius-0.5 tips traced parallel lines across a level panel. Each began with two units of red in its tip. The exterior of each carried zero, 0.025 or 0.25 units of tracer-tagged blue. The test held peeling contact and pressure fixed and prescribed the grouping flag independently of tip spacing. It called the actual interhair printing route with all other transfer routes disabled. The stroke swept 16 length units. Quantities below are native paint volumes.

At a center separation of 2.5, the starter printed **all four red units** with empty exterior coats, even with the mechanical group flag clear. At the same spacing and the largest coating, it printed 4.207 units, including 0.207 blue. In a trial that allowed only exterior stock to fund the print, it transferred 0, 0.05 and 0.50 as charge increased. The two tip stocks retained their four red units. At coincident centers both paths swept zero interhair area. Beyond the starter’s span cutoff there was also zero deposit. The cutoff is calculated from radii and peeling contact. These controls isolate an assumption about supply. They do not measure the separation at which oil breaks between real hairs.

The 168 combinations check paint and tracer conservation. An additional 36 paired forward/reverse runs include overlapping footprints, a positive clear gap, three material pitches and three movement spacings. Mirrored deposited amounts agreed within 0.000005 units. At overlapping center separation 0.5, the starter printed 1.360–1.469 units across the sampling settings. Removing internal supply exhausted the 0.50 exterior dose at all tested settings. [Pair controls and sampling results](evidence/pair-bridges/pairs.json)

## The same load through three landings

The four versions vary two choices independently. A pair can be required to share the tuft’s mechanical grouping flag. Its transfer demand can also be paid entirely from the two hairs’ exterior skin and pocket stores, in proportion to their contents. Group membership is computed by the existing model throughout all full-brush replays. Each print debits available stock. The exterior-only trial allows all accessible exterior paint to flow up to the demand, an intentionally generous supply bound.

![Light and loaded pulls on smooth and prepared surfaces, with one-to-one crops beneath each stroke](evidence/pair-bridges/Pulls.png)

| Prepared ground, 20% charge | Interhair deposit on first pull | Mean ending depth | Held after first pull | First clean print | Second clean print |
| --- | ---: | ---: | ---: | ---: | ---: |
| Starter | 5.398 | 0.141 | 403.46 | 16.93 | 15.53 |
| Require grouped pair | 0.314 | 0.131 | 407.93 | 15.31 | 13.66 |
| Draw from exterior | 5.392 | 0.140 | 403.50 | 16.68 | 14.58 |
| Apply both | 0.314 | 0.131 | 407.93 | 15.29 | 13.60 |

Of the starter’s 5.398 units, 94.5% printed from ungrouped pairs. Only 29.2% printed where the projected mid-step tip centers were farther apart than their combined nominal radii. Mechanical grouping, geometric overlap, liquid continuity and contact with the ground describe different things. This trace measures grouping, projected geometry and accepted paint. It cannot observe a liquid connection above the panel.

Requiring grouping reduced deposition specifically between hairs in the ending columns from 1.618 to 0.019. Mean final depth in the interior ending patch fell by only 7%. On the smooth control the corresponding interhair values fell from 1.689 to 0.019 and depth from 0.144 to 0.134. The loaded prepared mark changed even less, from 0.232 to 0.229 mean depth. Changing a single release route leaves substantial paint from other routes and subsequent motion.

In all four light prepared versions, one last pair was still printing at 533.5 ms of the 550 ms pull. Its projected center-to-center width across the stroke was 0.030 mm. With finer stepping, that last transfer occurred at 533.65 ms. This is the last accepted transfer from that pair of simulated hairs. Backlit video would be needed to time physical filament rupture.

With fourfold finer pose and tip stepping, the prepared starter’s light ending depth rose from 0.141 to 0.158. The grouped version rose from 0.131 to 0.144. The magnitudes still depend on movement sampling. The second and third landings in the table used the same transfer rule as the first. Their deposits reflect both the inherited brush inventory and the rule at landing. All six baseline coupon images and both clean-print amounts for each matched the preceding study exactly. Across these 24 three-stroke sequences the largest paint or tracer balance error was 0.00027 native units. [Per-stroke traces, material, RGB and print ledgers](evidence/pair-bridges/coupons.json)

A separate handoff gave the same brush state to each receiving rule. After the light combined trial on prepared ground, the brush held 407.93 units. Applying the starter rule to the two clean landings printed **17.44 and 15.58**, up from **15.29 and 13.60** with the restricted rule. The choice at the receiving surface accounts for much of the difference even when the amount and placement of paint on the brush are identical. The maximum ledger residual over the four handoff trials was 0.00034 units. [Common receiver controls](evidence/pair-bridges/common-receivers.json)

## Actual oil endings and the physical question

![Original scanned oil endings and registered replays using the starter and both trial restrictions](evidence/pair-bridges/Oil-endings.png)

Across three regular-oil development scans the light starter hit 36 of 1,049 observed dark samples in the registered ending. The combined restriction hit 23. At the heavier charge it hit 107, down from 116. Both versions missed all 78 dark samples in three thick-oil endings. The sharper loss of dark sites is visible alongside a much smaller change in average contrast error. At light load that mean error moved from 0.2147 to 0.2143 on regular oils. The actual force, load, substrate relief and hand motion for these scans are unknown. [Whole pulls](evidence/pair-bridges/Oil-pulls.png) · [Per-mark scores](evidence/pair-bridges/oils.json) · [RealBrush source](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php)

A direct observation shows why the next measurement needs both views. Duprat and colleagues placed 2 µL of silicone oil on two rigid glass fibers of radius 0.145 mm. The liquid formed a column, barrel and compact bridge at full clear gaps of 0.290, 0.435 and 0.725 mm respectively. A long wet band can shorten while liquid still joins the fibers. Those observations concern a deposited drop on glass. They give no oil-paint rupture threshold for a flat lifting from canvas. [Duprat et al., Figure 1](https://www.nature.com/articles/nature10779)

For the next discriminating test, track the last transfers from the individual peeling hairs and the separate contacts pinned to the support. Register their transverse width and separation from the ground over the same pressure release. Pair side and underside views of a flat with a known charge and an interrupted replicate weighed at lift. Track the last tip–ground paint filament separately from the last hair–hair bridge. Use a smooth control to resolve the silhouette and repeat on the documented primed coupon. The full-brush evidence gives priority to the shape and duration of those other two release routes.

To reproduce from the repository root with the benchmark Python dependencies installed, run the following command.

```sh
python3 bench/pair_bridges.py --archive /path/to/RealBrush.zip
```

Omit the archive argument to run the isolated and full-brush coupon controls alone.
