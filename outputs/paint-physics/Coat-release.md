# What a wet flat leaves on its next two strokes

The same blue brush made two impressions on smooth and prepared ground. The largest change came from putting fresh red underneath it. On the prepared panel the lightly coated flat picked up 63.17 native volume units of red on its first landing. Its first mark looked pale even though blue reached every sampled point in the body. The moving brush removed much of the red. Treating the pale area as exposed canvas would misdiagnose the mark.

## The receiving surface

![Two successive prints from each blue brush on bare, wet red and set red, on smooth and prepared panels](evidence/coat-release/Receiving-surfaces.png)

Each pair starts with the same hair geometry and paint inventory. A clean 3 mm flat slid 3 mm through a blue stripe on the prepared proxy. A stripe painted with a 0.95 charge left 85.80 blue units on the flat. A stripe painted with a 0.20 charge left 23.56. We transferred the entire brush to each panel and replayed the same two gestures. For overpainting, an untagged red film initially followed the relief at a uniform 8 µm in both the wet and set arms. Bare arms received no undercoat. These trials use the starter's contact and color settings at 50 µm pitch, with resting flow disabled and a long open time to isolate the contact. All volumes and thicknesses here are simulated. [Surface replay and material accounting](../../bench/printing_surface.py) · [Twelve panel measurements](evidence/coat-release/receiving-surfaces.json)

| Receiving panel | Light brush, blue on prints 1 / 2 | Loaded brush, blue on prints 1 / 2 |
| --- | ---: | ---: |
| Smooth | 0.49 / 0.47 | 12.26 / 2.66 |
| Prepared | 0.49 / 0.47 | 12.95 / 3.22 |
| Smooth, wet red | 1.22 / 2.39 | 16.63 / 10.06 |
| Prepared, wet red | 1.31 / 2.48 | 16.81 / 10.06 |
| Smooth, set red | 0.50 / 0.47 | 13.24 / 2.78 |
| Prepared, set red | 0.50 / 0.47 | 13.82 / 3.32 |

In the fixed body window on bare prepared ground, the light and loaded impressions both contained blue throughout. Mean blue depth was 0.049 and 2.38 µm respectively. The light impression changed the original surface by only 1.9 RGB levels per channel on average. The loaded impression changed it by 60.8. On wet red the light brush instead reduced mean red depth from 8 to 1.44 µm and left 0.22 µm blue. On set red it picked up zero red. The corresponding two-print inventories and heights are recorded alongside the images. The difference in RGB is sensitive to both removal and deposition. The earlier black/white backing comparison measures the separate contribution from transparency. [Matched backing contrast and total relief](Loaded-body.md#does-the-ground-show-through-because-paint-is-missing)

The artist study embeds the prepared relief, pitch, contact and optical settings. Its primer fill and tooth remain assumed. The older cotton reconstruction supplies the cloth geometry. A physical comparison needs one identified primed canvas, its registered bare-ground height map and a sealed smooth control. Use the same brush, paint lots, gesture and weighed loads for a substantial pull and a light pull on each. Repeat on measured wet and set coats. Weigh the brush at lift and after each clean print. Image the same patch under diffuse and raking light and record height before and after contact. Include the wet donor left behind so that removal, lateral displacement and later release can be distinguished. [Artist setup](../../studies/artist-oil.json) · [Working-surface roadmap](Roadmap.md#the-working-surface-and-the-light-it-returns)

## Why the light blue nearly disappears on a clean panel

![Original and two experimental release calculations on the same clean panel at native scale](evidence/coat-release/Coat-prints.png)

The light flat held 23.56 units, but its sliding bristle flanks released zero on the first smooth print. Tip transfer, peeling and the other transfer channels accounted for its 0.49-unit mark. On the loaded first print the flanks supplied 10.50 of 12.26 units. Removing only the per-hair cutoff reproduced the original image and transfer totals exactly. Removing only the local surface threshold raised the first light print to 3.63 units. Removing both raised it to 6.99. These are causal tests of the release calculation at fixed incoming inventory. [Per-phase channel totals and incoming brush fingerprints](evidence/coat-release/prints.json)

Three alternatives test whether different parts of a coating can release at different depths. With a mean thickness proxy of h and a local pinning depth g, a hypothetical exponential distribution leaves a mobile fraction exp(−g/h). The other two assume a coating thickest in the middle of each bristle's elliptical contact. One spreads the predicted mobile volume over the full footprint. The other releases only where local thickness exceeds g. Their first light prints were 1.47, 1.13 and 1.13 units. Their second light prints were 0.96, 0.71 and 0.71. The within-hair thickness distributions and the threshold lack measured equivalents on the target oil brush. These mechanisms remain confined to the benchmark. [Release experiment](../../bench/coat_release.py) · [Integrated coating footprint](../../bench/coat_contact.hpp)

## Comparison with photographed oil

![Whole oil smudges 04 and 08 and source-resolution details beside three brush replays](evidence/coat-release/Oil-smudges.png)

The stronger release darkens individual tracks. In both photographed marks the picked-up paint forms a dense central band that later breaks apart. The replays separate into long parallel lines much earlier. Concentrating the film within each bristle leaves a substantial deficit in the middle of the tuft and excess signal near its edges.

| Median error on 12 development scans | Original | Distributed depth | Mean clipped coat | Spatial clipped coat |
| --- | ---: | ---: | ---: | ---: |
| Near-donor optical profile | 0.365 | 0.337 | 0.338 | 0.337 |
| Occupied width at 5% contrast, brush widths | 0.060 | 0.290 | 0.263 | 0.256 |
| Occupied width at 22% contrast, brush widths | 0.356 | 0.123 | 0.150 | 0.141 |

Profiles use the change from the before image relative to each image pair's donor contrast. The near band spans 0.125–1 brush width beyond the donor. Width is the fraction of transverse samples above threshold multiplied by the sampled width. The center is the middle half brush width. For the spatial trial its median signed center error improved from −0.676 to −0.601, while its median signed outer-edge error increased from +0.006 to +0.037. The two native-image crops use 50 µm simulated cells and area reduction to register to source pixels. The score table uses 100 µm cells and reduced scans. The twelve smudges are previously inspected development data. Source marks describe visible transport. Their contact tool, actual handle motion, force, film thickness and substrate are insufficiently specified to fit a physical release law. [Princeton RealBrush project and dataset](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php) · [Per-mark optical profiles](evidence/coat-release/smudges.json) · [Two finer-grid comparisons](evidence/coat-release/scan-details.json)

## Numerical checks and decision

The integral of the clipped footprint agreed with the analytic mobile fraction to within 0.000020 across 60 translated, stationary and swept cases. Single and coincident bristles conserved paint and pigment in both directions. The first light spatial print spanned 1.128–1.136 units across 100, 50 and 25 µm receiver grids and two movement spacings. At 100 µm the loaded second spatial print changed from 8.18 to 6.80 units with fourfold finer movement spacing. That sensitivity matters for successive strokes even when the first looks stable. The blank control produced zero on both prints. The public replay regression passed on arm64 with zero pixel differences for the three archived strokes. [Sampling and overlap measurements](evidence/coat-release/sampling.json) · [Public regression](evidence/coat-release/verification.json)

The recommended flat keeps its current release calculation. The next engine comparison should hold total blue, normal force and receiving surface fixed and vary which bristle groups carry and contact the film across the tuft. Compare the central band and outer tracks on the first and second prints. A physical interrupted slide with an underside view and weighed impressions can distinguish a central concentration of paint on the brush from a narrower area of contact. Reserve fresh specimens for prediction once settings are frozen.

## Reproduce

Run from the repository root with the benchmark Python environment and the authors' RealBrush archive.

```sh
python3 bench/printing_surface.py
python3 bench/coat_release.py
python3 bench/coat_sampling.py
python3 bench/coat_release.py --archive /path/to/RealBrush.zip
python3 bench/coat_release.py --archive /path/to/RealBrush.zip --detail
python3 paint.py regress --strict-reference --output outputs/paint-physics/evidence/coat-release/verification.json
```
