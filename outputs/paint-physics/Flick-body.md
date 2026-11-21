# What feeds the center and the margins of a moving flat

On the prepared proxy, drawing the withdrawing tips closer together removed 31% of the visible paint sites outside the photographed loaded band while keeping its center about as strong. Preventing the outer hairs from shedding their moving film also cleared the margin, but weakened the center substantially. The narrower fan still left a grayish, translucent body where the real brush left a warm, dense passage. Its time course is an imposed experiment. The recommended artist flat still uses its existing fan. [Recommended setup](../../studies/contact-clock-flat.json)

![Real oil flick beside the recommended simulation, withheld outer film, narrower and wider fan and a turning gesture. Light load above heavy load, with the same detail below each mark.](evidence/flick-body/Flick-body.png)

## Which paint reaches each region?

The reference is Nic Thurman’s filmed natural-bristle flick. The flat replays the estimated path at one render pixel per source pixel. The pale pigment and gray ground are sampled from the video. In rows 32–90 and columns 45–180 of the native crop, the photographed color change defines three fixed regions. The dense region exceeds 60% of the filmed mark’s 95th-percentile change along the ground-to-paint color axis. The margin falls below 10%. The 2,393 dense sites and 5,128 margin sites stay fixed across all replays. These are visible boundaries in a development image. The film conceals the wet contact patch and gives no brush force, charge, film depth or physical pixel scale. [Author’s footage](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4) · [Source crop, timestamps and filmed reveal](Pressed-flat.md)

At 86% charge on the prepared proxy, the modeled sheet of paint between each withdrawing bristle and the surface supplied 16.65 units to the photographed center and 5.86 to the margin during movement. Of that sheet, 6.74 and 5.21 units came through hairs rooted in the outer half of the tuft. The paint suspended between adjacent hairs supplied another 6.68 and 1.92 units respectively. The margin ended with 10.13 units of paint. Only 0.38 of that was net transport across the region’s boundary after accounting for direct deposit and pickup. All amounts are native model volume. Spatially resolved transfers identify the depositing hair or pair. A separate passive tag follows the charge originally loaded on outer hairs as it moves between stores and into the next two strokes. [Per-region material, transfer routes and tag ledger](evidence/flick-body/regions.json)

| Loaded prepared flick | Margin sites visibly painted | Mean center contrast (filmed 0.914) | Mean faint / strong width error, pixels | Paint on next two clean prints |
| --- | ---: | ---: | ---: | ---: |
| Recommended flat | 1,569 | 0.629 | 22.1 / 10.3 | 98.65 / 90.39 |
| Withhold outer hairs’ moving sheet | 1,002 | 0.563 | 15.5 / 12.9 | 99.63 / 90.99 |
| Withhold inner hairs’ moving sheet | 1,557 | 0.538 | 22.2 / 14.9 | 100.74 / 90.79 |
| Draw moving fan 25% closer to center | 1,081 | 0.628 | 16.7 / 9.4 | 99.04 / 90.57 |
| Spread moving fan 25% farther | 2,161 | 0.615 | 27.8 / 11.8 | 98.20 / 90.19 |

All branches share the paint and hair-state hash at 430 ms. The first two interventions withhold paint before debiting each hair and leave every other outlet active. The fan trials gradually change the lateral target of each active tip over the first 66 ms of withdrawal. Their existing springs, reservoirs, radius and transfer laws still operate. Two ordinary public gesture edits rotate the ferrule by +30° or −30° over the same interval. Neither rotation cleared the loaded margin. The same −30° gesture on the light brush left longer individual tracks and weakened average central contrast from 0.516 to 0.474. Paint retained during each fork remains available when ordinary operation resumes for the two clean prints.

The dense patch averaged RGB (218, 188, 175) in the original film, (181, 182, 174) with the recommended flat and (181, 181, 174) with the narrower fan. Most of the visible shortfall is in the red channel. The metric along the single ground-to-paint axis conceals some of this hue error.

The light prepared brush also benefited from the narrower footprint. Strong central sites rose from 830 to 1,301 and excess margin sites fell from 966 to 600. Smooth-panel results had the same direction. In the loaded prepared comparison, the fraction of active neighboring-pair time with overlapping projected tip disks rose from 78% to 82%. Halving both the pose travel step and the tip travel step during moving release gave 1,567 versus 1,077 visible margin sites for ordinary and narrower geometry, compared with 1,569 versus 1,081 at the original sampling. These disks approximate tip overlap. The model also transfers paint outside them through the withdrawing film. Across all 34 trials the largest final paint or tagged-pigment balance error was 0.00024 native units. The production kernel reproduced the tagged control’s pixels and both print ledgers. [Reproducible experiment](../../bench/flick_body.py)

## What the receiving surface changes

![The same flick on a smooth control and prepared cotton proxy, each with a light load, 86% load, fresh blue bed and set blue bed. Details show the registered crossing.](evidence/flick-body/Surfaces.png)

Eight counterfactual strokes use the recommended contact clock and the same gesture, red pigment and charge within each comparison. They use the artist study’s colors. Resting flow is disabled for this comparison so that the wet and set blue underlayers start within 0.000008 µm of each other at every sampled site on a given panel. The same flat continues onto two clean receivers without wiping. A separate dark/light backing replay verifies material equality and measures diffuse backing visibility. [Material fields, inventories and both clean prints](evidence/flick-body/support.json) · [Run the matched surface comparison](../../bench/flick_body_surface.py)

| Prepared proxy | Bare sites in patch | Backing contrast remaining | Final surface height span, µm | Paint on brush at lift |
| --- | ---: | ---: | ---: | ---: |
| Light load, tail | 26.0% | 98.6% | 56.7 | 350.39 |
| Loaded, tail | 0.28% | 96.7% | 56.7 | 1,584.39 |
| Loaded, body | 0% | 20.8% | 45.8 | 1,584.39 |
| Over fresh blue, crossing | 0% | 0.93% | 54.0 | 1,584.83 |
| Over set blue, crossing | 0% | 0.78% | 55.6 | 1,581.62 |

On the smooth control the loaded body had nearly identical backing visibility (20.9%) and a height span of just 2.0 µm. In the prepared wet crossing, the final surface still followed the ground at optically obscuring sites (height correlation 0.84). Despite similar visible coverage over fresh and set blue, the fresh prepared undercoat returned 0.770 units of blue to the brush and 0.483 and 0.190 to its subsequent prints. The set undercoat returned zero. These height spans are simulated 5th–95th percentile differences using an assumed depth scale. The effective primer, rigidity and zero uptake remain assumptions. [Surface provenance, journal settings and physical capture](Prepared-canvas.md)

**Next comparison.** Measure the changing width of the wetted tuft through the moving release, together with the deposit it uncovers. A side or through-glass view can resolve contact that the overhead film hides. Repeat the gesture on the documented prepared ground and smooth control and register the post-lift relief. In parallel, hold the existing deposit fixed and compare the central film’s hue and transmission across known-thickness light-paint drawdowns. The model can pull its faint boundaries inward and still leave the wrong color and thickness in the center.
